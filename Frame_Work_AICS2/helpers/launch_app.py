"""Start AICS v2 with run-app.ps1 and attach pywinauto to its window; close_app ends it again.

run-app.ps1 asks Maven for the class path and then starts java.exe, so the process to drive is found through its
window, not through the PowerShell process. The script's console output goes to
``AICS2 TEST REPORT/Logs/run-app_<time>.txt``; the end of it is put in the error when no window appears.
"""

import re
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pywinauto import Application, Desktop

from Frame_Work_AICS2.helpers.app_config import APP_NAME, get_aics2_root

APP_START_TIMEOUT = 120  # s: Maven class path, then JavaFX start; the first start after a build is the slowest
WINDOW_READY_TIMEOUT = 30  # s: from the window appearing to it accepting input
POLL_INTERVAL = 0.5  # s
OUTPUT_TAIL_LINES = 20  # lines of run-app.ps1 output put in an error
TITLE_PATTERN = rf"^{re.escape(APP_NAME)}( .*)?$"
LOG_DIR = Path(__file__).resolve().parents[2] / "AICS2 TEST REPORT" / "Logs"


@dataclass
class RunningApp:
    app: Application
    window: object  # UIA wrapper of the main window
    launcher: subprocess.Popen  # the PowerShell process running run-app.ps1
    output_path: Path  # run-app.ps1 console output
    start_seconds: float  # from launch to the main window being ready

    @property
    def process_id(self):
        return self.window.process_id()


def app_windows():
    """Visible top-level windows whose title starts with the application name, in any process."""
    return Desktop(backend="uia").windows(title_re=TITLE_PATTERN, visible_only=True)


def launch_app():
    """Start AICS v2 and return a RunningApp once its main window is ready.

    RuntimeError if AICS is already open (the test would drive the wrong window), if run-app.ps1 ends before a
    window appears, or if no window appears within APP_START_TIMEOUT.
    """
    if app_windows():
        raise RuntimeError(f"{APP_NAME} is already open: close it before running the tests.")
    root = get_aics2_root()
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    output_path = LOG_DIR / f"run-app_{datetime.now():%Y-%m-%d_%H-%M-%S}.txt"
    print(f"Launching {APP_NAME} with {root / 'run-app.ps1'}...", flush=True)

    started = time.monotonic()
    with open(output_path, "w", encoding="utf-8") as output:
        launcher = subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(root / "run-app.ps1")],
            cwd=root,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    deadline = started + APP_START_TIMEOUT
    try:
        while True:
            windows = app_windows()
            if windows:
                break
            if launcher.poll() is not None:
                raise RuntimeError(
                    f"run-app.ps1 ended (exit code {launcher.returncode}) before the window appeared:\n"
                    f"{_tail(output_path)}"
                )
            if time.monotonic() >= deadline:
                raise RuntimeError(f"No {APP_NAME} window within {APP_START_TIMEOUT} s:\n{_tail(output_path)}")
            time.sleep(POLL_INTERVAL)

        window = windows[0]
        app = Application(backend="uia").connect(process=window.process_id())
        app.window(handle=window.handle).wait("visible enabled ready", timeout=WINDOW_READY_TIMEOUT)
    except Exception as error:
        # The test gets no RunningApp to close, so end AICS here or it stays open for the next test.
        _kill_tree(launcher)
        if isinstance(error, RuntimeError):
            raise
        raise RuntimeError(f"The {APP_NAME} window appeared but could not be used (not ready within "
                           f"{WINDOW_READY_TIMEOUT} s, or pywinauto could not attach: {type(error).__name__}: "
                           f"{error}):\n{_tail(output_path)}") from error
    start_seconds = time.monotonic() - started
    print(f"Window ready after {start_seconds:.1f} s: \"{window.window_text()}\".", flush=True)
    return RunningApp(app, window, launcher, output_path, start_seconds)


def close_app(running):
    """End AICS v2 without the exit question (kills java.exe), then the PowerShell launcher. None is ignored."""
    if running is None:
        return
    try:
        running.app.kill()
    except Exception:
        pass
    _kill_tree(running.launcher)


def _kill_tree(process):
    """Kill a process and its children (java.exe started by run-app.ps1)."""
    if process.poll() is None:
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False)


def _tail(path):
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[-OUTPUT_TAIL_LINES:]) or "(run-app.ps1 printed nothing)"
