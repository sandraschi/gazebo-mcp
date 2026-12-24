$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$RepoName = Split-Path -Leaf $Root
$Triple = "x86_64-pc-windows-msvc"
$ResourceDir = "$PSScriptRoot\resources"
$DevDir = "$PSScriptRoot\binaries"
New-Item -ItemType Directory -Force -Path $ResourceDir, $DevDir | Out-Null

Write-Host "=== ${RepoName} Tauri Release Build ===" -ForegroundColor Cyan

# Step 1: TypeScript lint gate + frontend build
$frontendDirs = @("web_sota", "webapp/frontend", "webapp")
foreach ($dir in $frontendDirs) {
    $frontend = Join-Path $Root $dir
    if (Test-Path "$frontend\package.json") {
        Write-Host "-> [1/4] Building frontend ($dir)..." -ForegroundColor Yellow
        Push-Location $frontend
        # Block form: under PS 5.1 with 'Stop', redirected native stderr ends the script (BUG-107).
        & { $ErrorActionPreference = 'Continue'; npm install --silent *> $null }
        if ($LASTEXITCODE -ne 0) { throw "npm install failed with exit code $LASTEXITCODE" }

        Write-Host "  tsc --noEmit..." -ForegroundColor Gray
        $tscOut = & { $ErrorActionPreference = 'Continue'; npx tsc --noEmit 2>&1 } | Out-String
        $tscExit = $LASTEXITCODE
        if ($tscExit -ne 0) {
            Write-Host "  TypeScript compilation FAILED - fix errors before building NSIS" -ForegroundColor Red
            Write-Host $tscOut
            throw "TypeScript compilation failed - fix all errors before building NSIS installer"
        }

        npm run build
        if ($LASTEXITCODE -ne 0) { throw "Frontend build failed" }
        Pop-Location
        break
    }
}

# Step 2: PyInstaller backend (onefile) with entry gate + smoke test
Write-Host "-> [2/4] PyInstaller backend..." -ForegroundColor Yellow

# Gate: verify entry point exists before PyInstaller
$entryFile = "$Root\run_server.py"
if (-not (Test-Path $entryFile)) {
    throw "run_server.py not found at $entryFile - the spec file references this as the entry point."
}

$specFile = "$Root\${RepoName}-backend.spec"
if (-not (Test-Path $specFile)) {
    throw "Backend spec file not found at $specFile - create ${RepoName}-backend.spec before building."
}

Push-Location $Root

# Patch fastmcp metadata fallback
$fm = "$Root\.venv\Lib\site-packages\fastmcp\__init__.py"
if (Test-Path $fm) {
    $c = Get-Content $fm -Raw
    if ($c -match 'except PackageNotFoundError:\s+    __version__ = _version\("fastmcp"\)') {
        $c = $c -replace 'except PackageNotFoundError:\s+    __version__ = _version\("fastmcp"\)', 'except PackageNotFoundError:
    try:
        __version__ = _version("fastmcp")
    except PackageNotFoundError:
        __version__ = "0.0.0"'
        Set-Content $fm -Value $c -Encoding utf8
        Write-Host "  Patched fastmcp metadata fallback" -ForegroundColor Yellow
    }
}

$pyiExe = "$Root\.venv\Scripts\pyinstaller.exe"
if (-not (Test-Path $pyiExe)) {
    Write-Host "  Installing pyinstaller in project venv..." -ForegroundColor Yellow
    uv add --dev pyinstaller
}

Remove-Item "$Root\dist\${RepoName}-backend.exe" -Force -ErrorAction SilentlyContinue
& $pyiExe "$specFile" --clean --noconfirm
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

# Smoke-test the frozen binary
$frozenExe = "$Root\dist\${RepoName}-backend.exe"
Write-Host "  Smoke-testing frozen binary..." -ForegroundColor Yellow
# A free port each time: another backend on a fixed port would answer for us.
$listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
$listener.Start(); $testPort = $listener.LocalEndpoint.Port; $listener.Stop()
$oldPort = $env:GAZEBO_MCP_PORT; $oldHost = $env:GAZEBO_MCP_HOST
$env:GAZEBO_MCP_PORT = "$testPort"; $env:GAZEBO_MCP_HOST = "127.0.0.1"
# Both streams redirected, as the Tauri shell pipes them. "Still alive after 5 s"
# proves nothing: the gate is a real /health 200 and a non-empty /api/tools.
$testProc = Start-Process -FilePath $frozenExe -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput "$Root\dist\pyi-out.log" -RedirectStandardError "$Root\dist\pyi-crash.log"
$env:GAZEBO_MCP_PORT = $oldPort; $env:GAZEBO_MCP_HOST = $oldHost
$healthy = $false
for ($try = 0; $try -lt 60 -and -not $testProc.HasExited; $try++) {
    try {
        $resp = Invoke-WebRequest "http://127.0.0.1:$testPort/health" -UseBasicParsing -TimeoutSec 3
        if ($resp.StatusCode -eq 200) { $healthy = $true; break }
    } catch { Start-Sleep -Seconds 1 }
}
$toolCount = 0; $skillCount = 0
if ($healthy) {
    try { $toolCount = @((Invoke-RestMethod "http://127.0.0.1:$testPort/api/tools" -TimeoutSec 10).tools).Count } catch { $toolCount = 0 }
    try { $skillCount = @((Invoke-RestMethod "http://127.0.0.1:$testPort/api/skills" -TimeoutSec 10).skills).Count } catch { $skillCount = 0 }
}
# Whole tree: Kill() ends only the onefile bootloader and leaves the server running.
& { $ErrorActionPreference = 'Continue'; taskkill.exe /F /T /PID $testProc.Id *> $null }
$testProc.Dispose()
if (-not $healthy -or $toolCount -lt 1 -or $skillCount -lt 1) {
    $crash = Get-Content "$Root\dist\pyi-crash.log" -Raw -ErrorAction SilentlyContinue
    throw "Frozen binary failed the smoke test (health=$healthy, tools=$toolCount, skills=$skillCount):`n$crash"
}
Remove-Item "$Root\dist\pyi-crash.log", "$Root\dist\pyi-out.log" -Force -ErrorAction SilentlyContinue
Write-Host "  Frozen binary smoke test PASSED (/health 200, $toolCount tools, $skillCount skill)" -ForegroundColor Green

# Same exe over stdio: MCP handshake, nothing but JSON-RPC on stdout
$env:GAZEBO_MCP_EXE = $frozenExe
$stdioOut = & { $ErrorActionPreference = 'Continue'; & "$Root\.venv\Scripts\python.exe" "$Root\scripts\smoke_stdio.py" 2>&1 } | Out-String
$stdioExit = $LASTEXITCODE
Remove-Item Env:\GAZEBO_MCP_EXE
if ($stdioExit -ne 0) { throw "Frozen binary failed the stdio handshake:`n$stdioOut" }
Write-Host "  $($stdioOut.Trim())" -ForegroundColor Green

Pop-Location

# Step 3: Embed in Tauri resources (+ dev fallback) with size gate
Write-Host "-> [3/4] Embedding backend..." -ForegroundColor Yellow
$src = "$Root\dist\${RepoName}-backend.exe"
if (-not (Test-Path $src)) { throw "Backend exe not found at $src - PyInstaller step failed" }

$sizeMB = (Get-Item $src).Length / 1MB
if ($sizeMB -lt 5) {
    throw "Backend exe is only $([math]::Round($sizeMB, 1)) MB at $src - PyInstaller produced an empty/broken binary."
}
Copy-Item $src "$ResourceDir\${RepoName}-backend.exe" -Force
Copy-Item $src "$DevDir\${RepoName}-backend-$Triple.exe" -Force
Write-Host "  Backend exe: $([math]::Round($sizeMB, 1)) MB" -ForegroundColor Green

# Bundle .env.example (NOT .env - dev .env has personal API keys)
$envExample = "$Root\.env.example"
if (Test-Path $envExample) {
    Copy-Item $envExample "$ResourceDir\.env.example" -Force
    Write-Host "  Bundled .env.example OK" -ForegroundColor Green
} else {
    Write-Host "  WARNING: .env.example not found at repo root" -ForegroundColor DarkYellow
}

# Step 4: Single NSIS installer
Write-Host "-> [4/4] Tauri NSIS bundle..." -ForegroundColor Yellow
Push-Location $PSScriptRoot
$env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"
npx @tauri-apps/cli build --bundles nsis
if ($LASTEXITCODE -ne 0) { throw "Tauri build failed with exit code $LASTEXITCODE" }
Pop-Location

# Stage to repo dist/
$distDir = Join-Path $Root "dist"
New-Item -ItemType Directory -Force -Path $distDir | Out-Null
$nsisDir = "$PSScriptRoot\target\release\bundle\nsis"
if (Test-Path $nsisDir) { Copy-Item "$nsisDir\*-setup.exe" "$distDir\" -Force }
$strayExe = "$PSScriptRoot\target\release\gazebo-mcp-backend.exe"
if (Test-Path $strayExe) { Remove-Item $strayExe -Force; Write-Host "  Cleaned stray: $strayExe" -ForegroundColor DarkGray }

Write-Host "=== Build complete ===" -ForegroundColor Green
Write-Host "Ship: $nsisDir\*.exe"

