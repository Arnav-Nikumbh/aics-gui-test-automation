"""GEN-019: Repeated connect and disconnect (20 times, simulator).

Setup: run-simulator.ps1 for OCT3-NS7700T (10 Hz); AICS v2 started once.
Steps, 20 times: press Connect and wait for "Connected · OCT3-NS7700T"; open Raw Data from the sidebar; read its
counter line ("Frames <n>   NMEA <n>   Lost bytes <n>   Lines not shown <n>", RawDataView.updateCounters) until the
frame count rises; press Disconnect and wait for "Disconnected"; look for dialogs.
Expected (workbook GEN-019):
  - every cycle connects within 10 s and disconnects to "Disconnected" within 10 s;
  - data flows every time: Raw Data's frame count rises within FLOW_TIMEOUT of the window showing its counters;
  - no dialog opens in any cycle, and after the last cycle the main window still takes input.
Logged per cycle: connect and disconnect times, the frame counts read, the java process working set (workbook: optional
memory record; logged, not checked).
Side effects: none (simulator only).
"""

import ctypes
import sys
import time
import traceback
from ctypes import wintypes
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import DISCONNECTED, StatusBar, connect, connected_text, disconnect
from Frame_Work_AICS2.helpers.dialogs import dialogs, takes_input
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.raw_data import FLOW_TIMEOUT, RAW_DATA, frames_rising
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import reported_identity, start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.views import close_all_views, open_view

PRODUCT = "OCT3-NS7700T"
CYCLES = 20
CONNECT_LIMIT = 10  # s (workbook)
DISCONNECT_LIMIT = 10  # s (workbook)


class MemoryCounters(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
        (name, ctypes.c_size_t) for name in (
            "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
            "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]


def working_set_mb(process_id):
    """The process's working set in MB, or None if it cannot be read."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle = kernel32.OpenProcess(0x1000, False, process_id)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        counters = MemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        if not kernel32.K32GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            return None
        return counters.WorkingSetSize / 1e6
    finally:
        kernel32.CloseHandle(handle)


def main():
    row = Row(
        "GEN-019",
        "Repeated connect and disconnect (20 times)",
        f"All {CYCLES} cycles connect within {CONNECT_LIMIT} s and disconnect to \"{DISCONNECTED}\"; Raw Data's frame "
        "count rises every time; no error dialog; the app stays responsive.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    try:
        try:
            simulator = start_simulator(PRODUCT)
            serial, software = reported_identity(simulator)
        except RuntimeError as error:
            row.fail("The simulator did not start.", str(error))
            return summarize({row.test_case_id: row})
        log.append(f"Simulator {PRODUCT} ready (serial {serial}, software {software}).")
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
            return summarize({row.test_case_id: row})
        window = running.window
        process_id = running.process_id
        wait_for_start_screen(window, log)
        bar = StatusBar(window)
        slow_connects, no_flow, slow_disconnects, dialog_cycles, cycles = [], [], [], [], []
        memory = [working_set_mb(process_id)]
        for cycle in range(1, CYCLES + 1):
            connected_in, _ = connect(window, PRODUCT, bar=bar)
            if connected_in is None or connected_in > CONNECT_LIMIT:
                slow_connects.append(cycle)
            first = last = None
            if connected_in is not None and open_view(window, RAW_DATA) is not None:
                first, last = frames_rising(window)
            if last is None:
                no_flow.append(cycle)
            disconnected_in, _ = disconnect(window, bar=bar)
            if disconnected_in is None or disconnected_in > DISCONNECT_LIMIT:
                slow_disconnects.append(cycle)
            close_all_views(window)
            opened = dialogs(window, process_id)
            if opened:
                dialog_cycles.append(f"{cycle}: {[item.window_text() for item in opened]}")
            memory.append(working_set_mb(process_id))
            cycles.append(f"{cycle}: connect " + (f"{connected_in:.2f} s" if connected_in is not None else "none")
                          + f", frames {first} -> {last}, disconnect "
                          + (f"{disconnected_in:.2f} s" if disconnected_in is not None else "none")
                          + (f", working set {memory[-1]:.0f} MB" if memory[-1] is not None else ""))
        log.append("Cycles:\n" + "\n".join(cycles))
        known = [value for value in memory if value is not None]
        if known:
            log.append(f"java working set: {known[0]:.0f} MB before the first cycle, {known[-1]:.0f} MB after the "
                       f"last, {max(known):.0f} MB at most (logged, not checked).")
        checks = {
            f"All {CYCLES} cycles show \"{connected_text(PRODUCT)}\" within {CONNECT_LIMIT} s": not slow_connects,
            f"Raw Data's frame count rises in every cycle (within {FLOW_TIMEOUT} s)": not no_flow,
            f"All {CYCLES} cycles return to \"{DISCONNECTED}\" within {DISCONNECT_LIMIT} s": not slow_disconnects,
            "No dialog opens in any cycle": not dialog_cycles,
            "After the last cycle the main window takes input": takes_input(window),
        }
        details = []
        for name, cycles_failed in (("not connected in time", slow_connects), ("no data flow", no_flow),
                                    ("not disconnected in time", slow_disconnects), ("dialogs", dialog_cycles)):
            if cycles_failed:
                details.append(f"Cycles {name}: {cycles_failed}")
        log.extend(details)
        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if details:
            row.remarks = "; ".join(details)
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        row.fail("Test did not complete.", "\n\n".join(log + [fatal_error, traceback.format_exc()]))
    finally:
        try:
            write_rows({row.test_case_id: row}, fatal_error)
        finally:
            close_app(running)
            stop_simulator(simulator)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
