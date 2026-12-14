"""GEN-080: Exit confirmation: Cancel and OK (simulator).

Setup: run-simulator.ps1 for OCT3-NS7700T (10 Hz); AICS v2 started, not connected.
Steps:
  1. Disconnected: close the main window (WM_CLOSE posted to it, as its title bar X does; posted, not sent, because
     AICS asks inside the close request with showAndWait, which would block a synchronous call); read the question;
     press Cancel.
  2. Connect; close the window again; press Cancel.
  3. Close the window again; press OK.
Expected (AicsApplication.confirmExit, AppInfo.NAME; workbook GEN-080):
  - each close shows a dialog titled "Aeron INS Connect Suite" with "Do you want to close application?" and exactly the
    buttons OK and Cancel (besides its title bar's Close), a top-level window without an owner (logged);
  - Cancel closes the question and keeps AICS open: disconnected in step 1, still "Connected · OCT3-NS7700T" in step 2;
  - OK closes AICS: the java process ends within EXIT_TIMEOUT, and the port is free: a new TCP client of the simulator
    receives output frames (header 05 05 05 05) within FRAMES_TIMEOUT (the simulator serves one client at a time).
Side effects: none (simulator only). AICS is gone after step 3; the test still ends any java.exe left.
"""

import socket
import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.app_exit import (
    EXIT_QUESTION as QUESTION, EXIT_TIMEOUT, EXIT_TITLE as TITLE, press_in_dialog, process_ended, request_close,
    wait_for_exit_question,
)
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import DISCONNECTED, StatusBar, connect, connected_text
from Frame_Work_AICS2.helpers.dialogs import (
    DIALOG_CLOSE_TIMEOUT, DIALOG_OPEN_TIMEOUT, dialogs, find_dialog, in_title_bar, is_modal, owner_handle,
)
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import SIM_HOST, SIM_PORT, reported_identity, start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.ui_find import find, labels, snapshot, wait_until

PRODUCT = "OCT3-NS7700T"
BUTTONS = ["Cancel", "OK"]
FRAMES_TIMEOUT = 3  # s: from a new TCP client connecting to its first output frame (10 Hz)
FRAME_HEADER = b"\x05\x05\x05\x05"


def ask_to_close(window, process_id, label, log):
    """Post WM_CLOSE to the main window and read the question. Return (dialog or None, named checks)."""
    request_close(window)
    dialog = wait_for_exit_question(window, process_id)
    if dialog is None:
        log.append(f"{label}: no dialog titled \"{TITLE}\" within {DIALOG_OPEN_TIMEOUT} s; dialogs "
                   f"{[item.window_text() for item in dialogs(window, process_id)]}.")
        return None, {f"{label}: closing the window shows the question \"{QUESTION}\" with OK and Cancel": False}
    seen = snapshot(dialog)
    texts = [name for name, _ in labels(seen)]
    buttons = find(seen, control_type="Button")
    own = sorted(item.name for item in buttons if not in_title_bar(item.control))
    log.append(f"{label}: dialog \"{TITLE}\" (owner handle {owner_handle(dialog)}, modal flag {is_modal(dialog)}); "
               f"texts {texts}; buttons {own}; in its title bar "
               f"{[item.name for item in buttons if in_title_bar(item.control)]}.")
    return dialog, {f"{label}: closing the window shows the question \"{QUESTION}\" with OK and Cancel":
                    QUESTION in texts and own == BUTTONS}


def simulator_frames(timeout):
    """Connect a new TCP client to the simulator; return (seconds until its first frame header or None, bytes read)."""
    start = time.monotonic()
    received = b""
    with socket.create_connection((SIM_HOST, SIM_PORT), timeout=timeout) as client:
        while time.monotonic() - start < timeout:
            client.settimeout(max(0.05, timeout - (time.monotonic() - start)))
            try:
                chunk = client.recv(4096)
            except socket.timeout:
                break
            if not chunk:
                break
            received += chunk
            if FRAME_HEADER in received:
                return time.monotonic() - start, len(received)
    return None, len(received)


def main():
    row = Row(
        "GEN-080",
        "Exit confirmation: Cancel and OK",
        f"Closing the window asks \"{QUESTION}\" (dialog \"{TITLE}\", OK / Cancel); Cancel keeps AICS open, "
        "disconnected or connected; OK closes it, the java process ends and the simulator accepts a new client.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    checks = {}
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

        for label, connect_first, link_text in (("Disconnected", False, DISCONNECTED),
                                               ("Connected", True, connected_text(PRODUCT))):
            if connect_first:
                seconds, _ = connect(window, PRODUCT, bar=bar)
                checks[f"\"{link_text}\" before closing"] = seconds is not None
            dialog, found = ask_to_close(window, process_id, label, log)
            checks.update(found)
            if dialog is None:
                continue
            press_in_dialog(dialog, "Cancel")
            gone = wait_until(lambda: find_dialog(window, process_id, TITLE) is None, DIALOG_CLOSE_TIMEOUT)
            texts, _ = bar.read()
            alive = process_ended(process_id, 0) is None
            log.append(f"{label}: after Cancel the question is " + ("gone" if gone else "still open")
                       + f"; AICS {'running' if alive else 'ended'}; status bar {texts}.")
            checks[f"{label}: Cancel closes the question; AICS stays open showing \"{link_text}\""] = (
                bool(gone) and alive and window.is_visible() and link_text in texts)

        dialog, found = ask_to_close(window, process_id, "Exit", log)
        checks.update(found)
        if dialog is not None:
            press_in_dialog(dialog, "OK")
            ended_in = process_ended(process_id, EXIT_TIMEOUT)
            log.append("After OK the java process " + (f"ended in {ended_in:.1f} s." if ended_in is not None
                                                         else f"still runs after {EXIT_TIMEOUT} s."))
            checks[f"OK closes AICS: the java process ends within {EXIT_TIMEOUT} s"] = ended_in is not None
            frames_in, read = simulator_frames(FRAMES_TIMEOUT)
            log.append(f"New TCP client of the simulator: {read} bytes read, "
                       + (f"first frame header after {frames_in:.2f} s." if frames_in is not None
                          else f"no frame header within {FRAMES_TIMEOUT} s."))
            checks[f"The port is free: a new simulator client receives output frames within {FRAMES_TIMEOUT} s"] = (
                frames_in is not None)

        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if not passed:
            row.remarks = "Failed: " + "; ".join(name for name, ok in checks.items() if not ok)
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
