"""The AICS v2 device simulator: start it with run-simulator.ps1 and stop it again.

run-simulator.ps1 (v2 source folder) asks Maven for the class path and starts SimulatorMain for one product and
output rate on TCP 127.0.0.1:47001. It sends every binary message of the product at that rate, no NMEA, ignores baud
and output settings, always has a GNSS fix (CLAUDE.md §13). ``start_simulator`` waits until the port accepts a
connection; ``stop_simulator`` kills the PowerShell process and its java.exe child. The script's console output goes
to ``AICS2 TEST REPORT/Logs/run-simulator_<time>.txt``.

run-simulator.ps1 has no options for the serial number and software version SimulatorMain accepts (--serial, --sw).
With ``serial`` or ``software`` given, ``start_simulator`` runs SimulatorMain itself, the way the script does: java from
the machine's JAVA_HOME, class path = aics-sim/target/classes + the class path file the script writes
(%TEMP%\aics-sim.cp; run the script once first). Nothing in the v2 folder is changed.
"""

import os
import re
import socket
import subprocess
import tempfile
import time
import winreg
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from Frame_Work_AICS2.helpers.app_config import get_aics2_root
from Frame_Work_AICS2.helpers.launch_app import LOG_DIR

SIM_HOST, SIM_PORT = "127.0.0.1", 47001
SIMULATOR_ENTRY = f"Device simulator ({SIM_HOST}:{SIM_PORT})"  # the port list entry (engineering build)
SIM_START_TIMEOUT = 120  # s: Maven class path, then the java start; the first start after a build is the slowest
POLL_INTERVAL = 0.5  # s
DEFAULT_RATE = 10  # Hz: run-simulator.ps1's default; low enough to keep the PC cool
SIM_CLASS_PATH_FILE = Path(tempfile.gettempdir()) / "aics-sim.cp"
SIM_MAIN = "com.aeronsystems.aics.sim.SimulatorMain"


@dataclass
class RunningSimulator:
    process: subprocess.Popen  # PowerShell running run-simulator.ps1, or java running SimulatorMain
    product: str
    rate: int
    output_path: Path
    start_seconds: float
    port: int = SIM_PORT


def port_open(timeout=0.5, port=SIM_PORT):
    """True if something accepts TCP connections on the simulator's port (or ``port``)."""
    try:
        with socket.create_connection((SIM_HOST, port), timeout=timeout):
            return True
    except OSError:
        return False


def machine_java():
    """java.exe of the machine's JAVA_HOME (as run-simulator.ps1 uses)."""
    key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")
    try:
        java_home = winreg.QueryValueEx(key, "JAVA_HOME")[0].rstrip("\\")
    finally:
        winreg.CloseKey(key)
    return Path(java_home) / "bin" / "java.exe"


def direct_command(root, product, rate, serial, software, port=SIM_PORT):
    """The SimulatorMain command line with --serial / --sw / --port, and its CLASSPATH."""
    if not SIM_CLASS_PATH_FILE.exists():
        raise RuntimeError(f"{SIM_CLASS_PATH_FILE} not found: run run-simulator.ps1 once (it writes the class path).")
    classes = root / "aics-sim" / "target" / "classes"
    class_path = str(classes) + ";" + SIM_CLASS_PATH_FILE.read_text(encoding="utf-8").strip()
    command = [str(machine_java()), SIM_MAIN, "--product", product, "--rate", str(rate)]
    if serial:
        command += ["--serial", serial]
    if software:
        command += ["--sw", software]
    if port != SIM_PORT:
        command += ["--port", str(port)]
    return command, class_path


def start_simulator(product, rate=DEFAULT_RATE, serial=None, software=None, port=SIM_PORT):
    """Start the simulator for ``product`` and return a RunningSimulator once its port accepts connections.
    ``serial`` / ``software``: the identity the simulator reports (default: the product's first serial prefix +
    "000001", and the newest software version its descriptor mentions). ``port``: another TCP port to listen on (the
    recorder sits on SIM_PORT, OCT-006); AICS's port list only offers SIM_PORT.

    RuntimeError if the port is already in use (another simulator running), the script ends first, or the port does
    not open within SIM_START_TIMEOUT.
    """
    if port_open(port=port):
        raise RuntimeError(f"Something already listens on {SIM_HOST}:{port}: stop the other simulator first.")
    root = get_aics2_root()
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    output_path = LOG_DIR / f"run-simulator_{datetime.now():%Y-%m-%d_%H-%M-%S}.txt"
    identity = "".join(f" {option} {value}" for option, value in (("--serial", serial), ("--sw", software),
                                                                   ("--port", port if port != SIM_PORT else None))
                       if value)
    print(f"Starting the simulator for {product} at {rate} Hz{identity}...", flush=True)
    started = time.monotonic()
    environment = None
    if serial or software or port != SIM_PORT:
        command, class_path = direct_command(root, product, rate, serial, software, port)
        environment = dict(os.environ, CLASSPATH=class_path)
    else:
        command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(root / "run-simulator.ps1"),
                   "-Product", product, "-Rate", str(rate)]
    with open(output_path, "w", encoding="utf-8") as output:
        process = subprocess.Popen(command, cwd=root, env=environment, stdout=output, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
    while not port_open(port=port):
        if process.poll() is not None:
            raise RuntimeError(f"The simulator ended (exit code {process.returncode}) before the port opened:\n"
                               f"{_tail(output_path)}")
        if time.monotonic() - started >= SIM_START_TIMEOUT:
            _kill_tree(process)
            raise RuntimeError(f"The simulator port did not open within {SIM_START_TIMEOUT} s:\n{_tail(output_path)}")
        time.sleep(POLL_INTERVAL)
    start_seconds = time.monotonic() - started
    print(f"Simulator ready after {start_seconds:.1f} s.", flush=True)
    return RunningSimulator(process, product, rate, output_path, start_seconds, port)


def reported_identity(simulator, timeout=5):
    """(serial number, software version) the simulator reports, from its first output line ("Simulating <product>
    (serial <n>, software <x.y>) on ..."). RuntimeError if the line does not appear within ``timeout`` s."""
    deadline = time.monotonic() + timeout
    while True:
        text = Path(simulator.output_path).read_text(encoding="utf-8", errors="replace")
        found = re.search(r"Simulating \S+ \(serial (\S+), software (\S+)\)", text)
        if found:
            return found.group(1), found.group(2)
        if time.monotonic() >= deadline:
            raise RuntimeError(f"The simulator did not print its identity within {timeout} s:\n"
                               f"{_tail(simulator.output_path)}")
        time.sleep(POLL_INTERVAL)


def stop_simulator(simulator):
    """Kill the simulator (PowerShell and its java.exe). None is ignored. True once its port is closed."""
    if simulator is None:
        return True
    _kill_tree(simulator.process)
    deadline = time.monotonic() + 10
    while port_open(port=simulator.port) and time.monotonic() < deadline:
        time.sleep(POLL_INTERVAL)
    return not port_open(port=simulator.port)


def _kill_tree(process):
    if process.poll() is None:
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False)


def _tail(path, lines=20):
    text = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(text[-lines:]) or "(run-simulator.ps1 printed nothing)"
