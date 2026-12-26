"""Sim tools against a scripted gz CLI: what gz really prints, no Gazebo needed.

gz exits 0 on timeouts, rejected requests and unknown types, and prints a
Boolean reply of false as an empty string. Outputs below are copied from
gz 10.1.0.
"""

import subprocess
from types import SimpleNamespace

import pytest

import gazebo_mcp.server as srv

WORLD = '<sdf version="1.9"><world name="lab"></world></sdf>'
TIMED_OUT = ("", "Service call timed out\n")


class FakeGz:
    """Records gz calls and answers each with the first matching reply."""

    def __init__(self):
        self.calls: list[list[str]] = []
        self.replies: list[tuple[str, tuple[str, str]]] = []

    def on(self, fragment: str, stdout: str = "", stderr: str = ""):
        self.replies.append((fragment, (stdout, stderr)))

    def __call__(self, args, timeout):
        self.calls.append(args)
        line = " ".join(args)
        for fragment, (out, err) in self.replies:
            if fragment in line:
                return subprocess.CompletedProcess(args, 0, out, err)
        return subprocess.CompletedProcess(args, 0, "", "")


class FakeProc:
    pid = 4242

    def __init__(self, returncode=None):
        self.returncode = returncode

    def poll(self):
        return self.returncode

    def terminate(self):
        self.returncode = 1

    kill = terminate

    def wait(self, timeout=None):
        return self.returncode


@pytest.fixture
def gz(tmp_path, monkeypatch):
    monkeypatch.setattr(srv, "WORLD_DIR", tmp_path / "worlds")
    monkeypatch.setattr(srv, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(srv, "DEPOT_FILE", tmp_path / "worlds" / "registry.json")
    monkeypatch.setattr(srv, "_jobs", {})
    monkeypatch.setattr(srv, "_find_gz", lambda: ["gz"])
    monkeypatch.setattr(srv, "GZ_MODE", "native")
    monkeypatch.setattr(srv, "START_TIMEOUT", 0.2)
    srv.WORLD_DIR.mkdir()
    srv.JOBS_DIR.mkdir()
    fake = FakeGz()
    monkeypatch.setattr(srv, "_run_gz", fake)
    return fake


@pytest.fixture
def model(tmp_path):
    path = tmp_path / "model.sdf"
    path.write_text("<sdf/>")
    return str(path)


def make_job(job_id="abc12345", proc=None):
    (srv.JOBS_DIR / job_id).mkdir()
    if proc:
        srv._jobs[job_id] = {
            "process": proc,
            "world_name": "lab",
            "gz_world": "lab",
            "started_at": 0.0,
        }
    return job_id


class TestServiceCall:
    def call(self, request="pause: false"):
        return srv.service_call(
            "/world/lab/control", "gz.msgs.WorldControl", "gz.msgs.Boolean", request
        )

    def test_names_the_service_with_the_flag(self, gz):
        gz.on("service", stdout="data: true\n")
        assert self.call()["success"] is True
        args = gz.calls[-1]
        assert args[args.index("-s") + 1] == "/world/lab/control"

    def test_outer_braces_are_removed(self, gz):
        gz.on("service", stdout="data: true\n")
        self.call("{pause: false}")
        assert gz.calls[-1][-1] == "pause: false"

    @pytest.mark.parametrize(
        ("stdout", "stderr"),
        [
            TIMED_OUT,
            ("", "Unable to create request of type[gz.msgs.Nope]\n"),
            ("", ""),  # Boolean reply: false
        ],
    )
    def test_exit_code_zero_is_not_success(self, gz, stdout, stderr):
        gz.on("service", stdout=stdout, stderr=stderr)
        result = self.call()
        assert result["success"] is False
        assert result["error"]

    def test_empty_reply_of_other_types_is_success(self, gz):
        result = srv.service_call("/x", "gz.msgs.Empty", "gz.msgs.Empty", "")
        assert result["success"] is True


class TestSpawnModel:
    def test_spawned(self, gz, model):
        gz.on("/create/blocking", stdout="data: true\n")
        assert srv.spawn_model(model, "box", "lab")["success"] is True
        request = gz.calls[-1][-1]
        assert request.startswith("sdf_filename:")
        assert "name: 'box'" in request

    def test_sim_refuses_model(self, gz, model):
        gz.on("/create/blocking")  # false
        assert srv.spawn_model(model, "box", "lab")["success"] is False

    def test_missing_file_is_reported_before_calling_gz(self, gz):
        result = srv.spawn_model("C:/nope/none.sdf", "box", "lab")
        assert result["success"] is False
        assert gz.calls == []

    def test_wrong_world_names_the_running_one(self, gz, model):
        gz.on("service", *TIMED_OUT)
        make_job(proc=FakeProc())
        result = srv.spawn_model(model, "box", "default")
        assert result["success"] is False
        assert "lab" in result["error"]

    def test_gazebo_without_blocking_service(self, gz, model):
        gz.on("/create/blocking", *TIMED_OUT)
        gz.on("/create", stdout="data: true\n")
        result = srv.spawn_model(model, "box", "lab")
        assert result["success"] is True
        assert result["confirmed"] is False

    def test_second_url_spawn_uses_the_downloaded_file(self, gz, monkeypatch):
        gz.on("/create/blocking", stdout="data: true\n")
        reply = SimpleNamespace(content=b"<sdf/>", raise_for_status=lambda: None)
        monkeypatch.setattr(srv.httpx, "get", lambda *a, **k: reply)
        for _ in range(2):
            srv.spawn_model("https://example.com/m.sdf", "box", "lab")
        assert "https://" not in gz.calls[-1][-1]


class TestApplyControl:
    def test_published(self, gz):
        gz.on("-i", stdout="Subscribers [Address, Message Type]:\n  tcp://x\n")
        assert srv.apply_control(make_job(), "/cmd_vel", "linear: {x: 1}")["success"]

    def test_nobody_listening_is_a_failure(self, gz):
        gz.on("-i", stdout="No subscribers on topic [/nobody]\n")
        result = srv.apply_control(make_job(), "/nobody", "linear: {x: 1}")
        assert result["success"] is False
        assert "/nobody" in result["error"]

    def test_rejected_payload_is_a_failure(self, gz):
        gz.on("-p", stderr="Unable to create message of type[gz.msgs.Twist]\n")
        assert srv.apply_control(make_job(), "/t", "garbage {")["success"] is False


class TestStartSim:
    @pytest.fixture
    def popen(self, gz, monkeypatch):
        """start_sim launches this; `log` is what the sim writes at startup."""
        state = SimpleNamespace(cmd=None, log="", proc=FakeProc())

        def fake_popen(cmd, stdin, stdout, stderr, creationflags):
            state.cmd = cmd
            assert creationflags == srv._NO_WINDOW
            stdout.write(state.log)
            gz.on("topic -l", stdout=state.topics)
            return state.proc

        state.topics = "/world/lab/stats\n"
        monkeypatch.setattr(srv.subprocess, "Popen", fake_popen)
        return state

    def add_world(self, text=WORLD):
        (srv.WORLD_DIR / "w.sdf").write_text(text)
        srv._save_depot({"w": {"path": str(srv.WORLD_DIR / "w.sdf")}})

    def test_runs_unpaused_by_default(self, popen):
        self.add_world()
        result = srv.start_sim("w")
        assert result["success"] is True
        assert result["ready"] is True
        assert result["gz_world"] == "lab"
        assert "-r" in popen.cmd

    def test_paused_on_request(self, popen):
        self.add_world()
        srv.start_sim("w", paused=True)
        assert "-r" not in popen.cmd

    @pytest.mark.parametrize("text", ["not sdf", "<sdf><model name='m'/></sdf>"])
    def test_unusable_file_is_not_started(self, popen, text):
        self.add_world(text)
        assert srv.start_sim("w")["success"] is False
        assert popen.cmd is None

    def test_sim_that_exits_is_a_failure(self, popen):
        self.add_world()
        popen.proc = FakeProc(returncode=255)
        popen.topics = ""
        assert srv.start_sim("w")["success"] is False

    def test_sim_that_only_logs_errors_is_stopped(self, popen):
        self.add_world()
        popen.topics = ""
        popen.log = "(t) [error] [ServerPrivate.cc:794] Unable to read file\n"
        result = srv.start_sim("w")
        assert result["success"] is False
        assert "Unable to read file" in result["error"]
        assert popen.proc.poll() is not None

    def test_loading_sim_is_reported_as_not_ready(self, popen):
        self.add_world()
        popen.topics = ""
        result = srv.start_sim("w")
        assert result["success"] is True
        assert result["ready"] is False

    def test_same_world_already_running(self, gz, popen):
        self.add_world()
        gz.on("topic -l", stdout="/world/lab/stats\n")
        assert srv.start_sim("w")["success"] is False
        assert popen.cmd is None


class TestStopSim:
    def test_stops_own_job(self, gz):
        proc = FakeProc()
        assert srv.stop_sim(make_job(proc=proc))["stopped"] is True
        assert proc.poll() is not None

    def test_job_of_an_earlier_server_is_not_claimed_stopped(self, gz):
        result = srv.stop_sim(make_job())
        assert result["success"] is False
        assert result["stopped"] is False


class TestNames:
    @pytest.mark.parametrize("name", ["../../x", "..\\x", "C:x", "", "a/b", ".hid"])
    def test_names_cannot_leave_the_depot(self, gz, model, name):
        assert srv.load_world(model, name)["success"] is False
        assert (
            srv.spawn_model("https://example.com/m.sdf", name, "lab")["success"]
            is False
        )
        assert not list(srv.WORLD_DIR.parent.parent.glob("x.sdf"))

    def test_ordinary_names_still_work(self, gz, model):
        assert srv.load_world(model, "Open Robotics_Gas-Station 1.2")["success"]

    @pytest.mark.parametrize("job_id", ["", "..", "../worlds", "..\\worlds"])
    def test_job_ids_cannot_leave_the_jobs_dir(self, gz, job_id):
        assert srv.stop_sim(job_id)["success"] is False
        assert srv.get_state(job_id)["success"] is False
        assert not list(srv.JOBS_DIR.parent.rglob("stop.signal"))


class TestAiHonesty:
    @staticmethod
    def ctx(text):
        async def sample(_prompt):
            return SimpleNamespace(text=text)

        return SimpleNamespace(sample=sample)

    async def test_workflow_says_nothing_was_executed(self, gz):
        result = await srv.agentic_sim_workflow("start", self.ctx("I would..."))
        assert result["executed"] is False
        assert "completed" not in result["message"].lower()

    async def test_nl_control_parses_nested_braces(self, gz):
        reply = '{"topic": "/cmd_vel", "command": "linear: {x: 0.5}"}'
        result = await srv.natural_language_control("go", make_job(), self.ctx(reply))
        assert result["success"] is True
        assert result["command"] == "linear: {x: 0.5}"

    async def test_nl_control_reports_failed_publish(self, gz):
        gz.on("-i", stdout="No subscribers on topic [/cmd_vel]\n")
        reply = '{"topic": "/cmd_vel", "command": "linear: {x: 0.5}"}'
        result = await srv.natural_language_control("go", make_job(), self.ctx(reply))
        assert result["success"] is False

    async def test_logs_of_unknown_job(self, gz):
        assert (await srv.analyze_sim_logs("deadbeef"))["success"] is False


def test_gz_never_opens_a_terminal_window(monkeypatch):
    """The packaged backend has no console, so Windows would open one per call."""
    seen = []

    def fake_run(cmd, **kwargs):
        seen.append(kwargs.get("creationflags"))
        return subprocess.CompletedProcess(cmd, 0, "/usr/bin/gz", "")

    monkeypatch.setattr(srv, "_NO_WINDOW", 0x08000000)
    monkeypatch.setattr(srv.shutil, "which", lambda n: n if n == "wsl" else None)
    monkeypatch.setattr(srv.subprocess, "run", fake_run)
    srv._detect_gz_version()
    srv._run_gz(["topic", "-l"], 5)
    srv.topic_list()
    assert len(seen) == 6, "three wsl lookups and three gz calls"
    assert set(seen) == {0x08000000}
