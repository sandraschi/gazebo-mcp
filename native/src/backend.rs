use std::fs::{self, OpenOptions};
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpStream, ToSocketAddrs};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::Duration;

use tauri::path::BaseDirectory;
use tauri::{AppHandle, Emitter, Manager};

pub struct BackendProcess(pub Mutex<Option<Child>>);

// -- PER-REPO: Customize these constants --
const BACKEND_NAME: &str = "gazebo-mcp-backend.exe";
const BACKEND_PORT: u16 = 11282;
const BACKEND_TAG: &str = "gazebo-mcp-backend-x86_64-pc-windows-msvc.exe";
const ENV_PORT: &str = "GAZEBO_MCP_PORT";
const ENV_HOST: &str = "GAZEBO_MCP_HOST";

/// This app has no console: without the flag each helper opens a terminal window.
#[cfg(windows)]
fn hidden_command(program: &str) -> Command {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    let mut command = Command::new(program);
    command.creation_flags(CREATE_NO_WINDOW);
    command
}
const ENV_TAURI: &str = "GAZEBO_MCP_TAURI";
const HEALTH_PATH: &str = "/health";

fn dev_backend_path() -> Option<PathBuf> {
    if !cfg!(debug_assertions) {
        return None;
    }
    let path = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("binaries")
        .join(BACKEND_TAG);
    path.exists().then_some(path)
}

fn log_line(app: &AppHandle, message: &str) {
    eprintln!("[backend] {message}");
    if let Ok(dir) = app.path().app_log_dir() {
        let _ = fs::create_dir_all(&dir);
        let log_path = dir.join("backend-spawn.log");
        if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(log_path) {
            let _ = writeln!(file, "{message}");
        }
    }
}

fn resolve_bundled_backend(app: &AppHandle) -> Result<PathBuf, String> {
    let mut tried = Vec::new();

    // resources/ only, never a flat copy beside the exe: a stale flat copy
    // would shadow the real backend (TAURI_PRODUCTION_PITFALLS F, 16 #19).
    let resources_path = format!("resources/{BACKEND_NAME}");
    if let Ok(path) = app.path().resolve(&resources_path, BaseDirectory::Resource) {
        tried.push(path.display().to_string());
        if path.exists() {
            return Ok(path);
        }
    }

    if let Ok(dir) = app.path().executable_dir() {
        let path = dir.join("resources").join(BACKEND_NAME);
        tried.push(path.display().to_string());
        if path.exists() {
            return Ok(path);
        }
    }

    Err(format!("bundled backend missing from resources (tried: {})", tried.join("; ")))
}

fn install_dir_from_backend(path: &PathBuf) -> PathBuf {
    if let Some(parent) = path.parent() {
        if parent
            .file_name()
            .is_some_and(|name| name.eq_ignore_ascii_case("resources"))
        {
            if let Some(install_dir) = parent.parent() {
                return install_dir.to_path_buf();
            }
        }
        return parent.to_path_buf();
    }
    PathBuf::from(".")
}

pub fn materialize_backend(app: &AppHandle) -> Result<PathBuf, String> {
    if let Some(dev_path) = dev_backend_path() {
        log_line(app, &format!("using dev backend: {}", dev_path.display()));
        return Ok(dev_path);
    }

    let bundled = resolve_bundled_backend(app)?;
    log_line(app, &format!("using bundled backend: {}", bundled.display()));
    // Strip Windows extended-length prefix
    let s = bundled.to_string_lossy().to_string();
    let clean = s.strip_prefix("\\\\?\\").map(PathBuf::from).unwrap_or(bundled.clone());
    Ok(clean)
}

/// True if the backend at 127.0.0.1:port answers HEALTH_PATH with HTTP 200.
/// spawn_backend attaches to such a holder instead of killing it
/// (TAURI_PRODUCTION_PITFALLS 15).
fn port_holder_is_responsive(port: u16) -> bool {
    let addr = match ("127.0.0.1", port).to_socket_addrs() {
        Ok(mut addrs) => match addrs.next() {
            Some(addr) => addr,
            None => return false,
        },
        Err(_) => return false,
    };
    let mut stream = match TcpStream::connect_timeout(&addr, Duration::from_millis(500)) {
        Ok(s) => s,
        Err(_) => return false,
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(1500)));
    let _ = stream.set_write_timeout(Some(Duration::from_millis(500)));
    let request = format!("GET {HEALTH_PATH} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n");
    if stream.write_all(request.as_bytes()).is_err() {
        return false;
    }
    let mut buf = [0u8; 64];
    let n = match stream.read(&mut buf) {
        Ok(n) if n > 0 => n,
        _ => return false,
    };
    String::from_utf8_lossy(&buf[..n]).split_whitespace().nth(1) == Some("200")
}

/// Kills only this app's own images, never the unidentified owner of the port
/// (TAURI_PRODUCTION_PITFALLS 15), and never this process itself: free_port runs
/// inside gazebo-mcp-native, so a kill by that image name without the own-PID
/// exclusion ends the app at every start (TAURI_PRODUCTION_PITFALLS 16 #8).
fn free_port(port: u16) -> bool {
    #[cfg(windows)]
    {
        let self_pid = std::process::id();
        let img_kill = format!(
            "Stop-Process -Name 'gazebo-mcp-backend' -Force -ErrorAction SilentlyContinue; \
             Get-Process -Name 'gazebo-mcp-native' -ErrorAction SilentlyContinue \
             | Where-Object {{ $_.Id -ne {self_pid} }} | Stop-Process -Force -ErrorAction SilentlyContinue; \
             taskkill /F /IM gazebo-mcp-backend.exe /T 2>$null"
        );
        let _ = hidden_command("powershell.exe")
            .args(["-NoProfile", "-Command", &img_kill])
            .stdout(Stdio::null()).stderr(Stdio::null())
            .status();

        let poll_script = format!(
            "if (Get-NetTCPConnection -LocalPort {port} -ErrorAction SilentlyContinue) {{ 1 }} else {{ 0 }}"
        );
        for i in 0..240 {
            let output = hidden_command("powershell.exe")
                .args(["-NoProfile", "-Command", &poll_script])
                .stdout(Stdio::piped()).stderr(Stdio::null())
                .output();
            let occupied = output.ok().and_then(|o| {
                String::from_utf8(o.stdout).ok().and_then(|s| s.trim().parse::<u32>().ok())
            }).unwrap_or(1);
            if occupied == 0 { return true; }

            if i == 5 {
                let _ = hidden_command("powershell.exe")
                    .args(["-NoProfile", "-Command", &img_kill])
                    .status();
            }
            if i == 15 {
                let elevated = format!(
                    "Start-Process powershell -Verb RunAs -WindowStyle Hidden -ArgumentList \
                     '-NoProfile -Command \"Stop-Process -Name gazebo-mcp-backend -Force -ErrorAction SilentlyContinue; \
                     taskkill /F /IM gazebo-mcp-backend.exe /T 2>$null\"'"
                );
                let _ = hidden_command("powershell.exe")
                    .args(["-NoProfile", "-Command", &elevated])
                    .status();
            }
            thread::sleep(Duration::from_secs(1));
        }
        return false;
    }
    #[cfg(not(windows))]
    { true }
}

/// A PyInstaller onefile backend is two processes: child.kill() ends only the
/// bootloader and leaves the server running, so end the whole tree.
pub fn stop_managed_child(state: &BackendProcess) {
    if let Some(mut child) = state.0.lock().unwrap().take() {
        #[cfg(windows)]
        {
            let _ = hidden_command("taskkill.exe")
                .args(["/F", "/T", "/PID", &child.id().to_string()])
                .stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null())
                .status();
        }
        let _ = child.kill();
        let _ = child.wait();
    }
}

pub fn spawn_backend(app: AppHandle, state: &BackendProcess) -> Result<String, String> {
    stop_managed_child(state);

    // A healthy holder is attached to, not killed. state.0 stays None, so the
    // exit handler does not kill a backend this instance never spawned.
    if port_holder_is_responsive(BACKEND_PORT) {
        log_line(
            &app,
            &format!("port {BACKEND_PORT} already serving and responsive - attaching instead of spawning a second backend"),
        );
        let _ = app.emit("backend-status", "ready");
        return Ok(format!("Attached to existing backend on port {BACKEND_PORT}"));
    }

    if !free_port(BACKEND_PORT) {
        let msg = format!("Could not free port {BACKEND_PORT} after 240s");
        log_line(&app, &msg);
        return Err(msg);
    }

    let backend_path = materialize_backend(&app)?;
    let workdir = app
        .path()
        .executable_dir()
        .ok()
        .unwrap_or_else(|| install_dir_from_backend(&backend_path));

    log_line(
        &app,
        &format!("spawning {} (cwd {}) on port {}",
            backend_path.display(), workdir.display(), BACKEND_PORT),
    );

    let mut command = Command::new(&backend_path);
    command
        .current_dir(&workdir)
        .env(ENV_PORT, BACKEND_PORT.to_string())
        .env(ENV_HOST, "127.0.0.1")
        .env(ENV_TAURI, "1")
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());

    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }

    let mut child = command
        .spawn()
        .map_err(|e| format!("Failed to spawn {}: {e}", backend_path.display()))?;

    let stdout = child.stdout.take();
    let stderr = child.stderr.take();
    state.0.lock().unwrap().replace(child);

    if let Some(out) = stdout {
        let app_handle = app.clone();
        thread::spawn(move || watch_backend_stream(out, app_handle));
    }
    if let Some(err) = stderr {
        let app_handle = app.clone();
        thread::spawn(move || watch_backend_stream(err, app_handle));
    }

    Ok(format!("Backend starting on port {BACKEND_PORT}"))
}

fn watch_backend_stream<R: std::io::Read + Send + 'static>(stream: R, app: AppHandle) {
    let reader = BufReader::new(stream);
    let mut ready = false;
    for line in reader.lines().map_while(Result::ok) {
        log_line(&app, &line);
        if !ready
            && (line.contains("Uvicorn running") || line.contains("Application startup complete"))
        {
            ready = true;
            let _ = app.emit("backend-status", "ready");
        }
    }
}

