"""GEN-013: Cancel a search in progress (virtual port).

Setup: the com0com pair COM10 <-> COM11 (SETUP_WINDOWS.md item 8); the test holds COM11 as a silent device (reads and
keeps what AICS sends, answers nothing; virtual_device.py); AICS v2 started, COM10 chosen in the port list.
Steps: press Connect; as soon as the status bar shows "Searching for device at <baud> baud (2 of 6)...", press the
button that now reads "Cancel" (found by its tooltip, UIA Invoke); watch the status bar until "Connection cancelled.";
read the buttons and windows; open COM10 from the test.
Expected (ConnectionService.connect checks the cancel request before each baud rate, so it ends with the rate being
tried; Session.finishConnect):
  - while searching, the Connect button reads "Cancel" (tooltip "Close the connection, or stop a search in
    progress.");
  - "Connection cancelled." with the link text "Disconnected" within CANCEL_LIMIT of pressing Cancel (the rest of one
    baud step, about 0.7 s, plus a status bar read; workbook: up to about 1 s), and no "(3 of 6)" or later step shown;
  - "Connect" shown and enabled, no "Cancel" / "Disconnect", the port list enabled, the search progress bar gone, no
    dialog;
  - AICS's diagnostic log records "Connect on COM10: CANCELLED - Connection cancelled.";
  - AICS sent at most the identity reads of two rates (4);
  - COM10 is closed: the test can open it.
Side effects: none.
"""

import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.binary_frames import DEV_INFO
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import (
    DISCONNECT_TOOLTIP, DISCONNECTED, PORT_TOOLTIP, StatusBar, choose_port, describe_changes, press, search_steps,
)
from Frame_Work_AICS2.helpers.dialogs import dialogs
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.log_files import connect_record
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.recorder import read_target
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import button_with_tooltip, find, snapshot
from Frame_Work_AICS2.helpers.virtual_device import APP_PORT, DEVICE_PORT, VirtualDevice, port_free

CANCELLED = "Connection cancelled."
CANCEL_AT_STEP = 2
STEP_TIMEOUT = 10  # s: from Connect to "(2 of 6)"
CANCEL_LIMIT = 1.25  # s: the rest of one baud step (about 0.7 s) plus a status bar read; workbook "about 1 s"
WATCH_TIME = 10  # s: after pressing Cancel


def main():
    row = Row(
        "GEN-013",
        "Cancel a search in progress",
        "While \"Searching for device at ... (2 of 6)...\" shows, \"Cancel\" ends the search with \"Connection "
        "cancelled.\" before the next baud rate; link text \"Disconnected\"; \"Connect\" enabled; the port is closed.",
    )
    running, device, log, fatal_error = None, None, [], None
    try:
        free, problem = port_free(DEVICE_PORT)
        if not free:
            row.fail(f"{DEVICE_PORT} is in use or missing (com0com pair, SETUP_WINDOWS.md item 8).", problem)
            return summarize({row.test_case_id: row})
        device = VirtualDevice(target_port=None).start()
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
            return summarize({row.test_case_id: row})
        window = running.window
        wait_for_start_screen(window, log)
        entries = choose_port(window, APP_PORT)
        log.append(f"Port list {entries}; {APP_PORT} chosen; a silent device on {DEVICE_PORT}.")
        bar = StatusBar(window)
        before = {item.element_info.runtime_id for item in dialogs(window, running.process_id)}
        started = datetime.now()
        press(window, "Connect")
        connect_pressed = time.monotonic()
        step_seconds, first_changes = bar.watch(
            lambda texts: any(step == CANCEL_AT_STEP for _, _, step, _ in search_steps([(0, texts, False)])),
            STEP_TIMEOUT)
        if step_seconds is None:
            raise RuntimeError(f"\"({CANCEL_AT_STEP} of 6)\" not shown within {STEP_TIMEOUT} s:\n"
                               + describe_changes(first_changes))
        cancel = button_with_tooltip(window, DISCONNECT_TOOLTIP)
        cancel_name = cancel.element_info.name
        cancel.invoke()
        cancel_pressed = time.monotonic()
        cancelled_in, changes = bar.watch(lambda texts: CANCELLED in texts and DISCONNECTED in texts, WATCH_TIME)
        texts_after = bar.read()
        seen = snapshot(window)
        connects = find(seen, control_type="Button", name="Connect", shown_only=True)
        others = (find(seen, control_type="Button", name="Cancel", shown_only=True)
                  + find(seen, control_type="Button", name="Disconnect", shown_only=True))
        ports = find(seen, control_type="ComboBox", help=PORT_TOOLTIP)
        opened = [item for item in dialogs(window, running.process_id) if item.element_info.runtime_id not in before]
        record = connect_record(APP_PORT, started)
        free_after, problem_after = port_free(APP_PORT)
        sent = device.app_frames()
        reads = [moment - connect_pressed for moment, frame in sent if read_target(frame) == DEV_INFO]
        steps = search_steps(first_changes + changes)
        log.append("Status bar from pressing Connect:\n" + describe_changes(first_changes))
        log.append(f"\"({CANCEL_AT_STEP} of 6)\" seen {step_seconds:.2f} s after Connect; the button by its tooltip "
                   f"reads \"{cancel_name}\"; pressed {cancel_pressed - connect_pressed:.2f} s after Connect. Status "
                   "bar from pressing it:\n" + describe_changes(changes))
        log.append((f"\"{CANCELLED}\" {cancelled_in:.2f} s after pressing Cancel." if cancelled_in is not None
                    else f"\"{CANCELLED}\" not seen within {WATCH_TIME} s.")
                   + f" Steps seen: {[(baud, f'{step} of {total}') for _, baud, step, total in steps]}.")
        log.append(f"Then: status bar {texts_after[0]}, search progress bar {'shown' if texts_after[1] else 'gone'}; "
                   f"buttons {[item.describe() for item in connects + others]}; port list enabled "
                   f"{[item.enabled for item in ports]}; windows opened: {len(opened)}. Diagnostic log: {record}. "
                   + (f"{APP_PORT} opened by the test." if free_after else f"{APP_PORT} could not be opened: "
                                                                            f"{problem_after}")
                   + f" AICS sent {len(sent)} frames, {len(reads)} identity reads, at "
                   + ", ".join(f"{at:.2f}" for at in reads) + " s after Connect.")

        checks = {
            f"while searching the button reads \"Cancel\" (tooltip \"{DISCONNECT_TOOLTIP}\")": cancel_name == "Cancel",
            f"\"{CANCELLED}\" with \"{DISCONNECTED}\" within {CANCEL_LIMIT} s of pressing Cancel": (
                cancelled_in is not None and cancelled_in <= CANCEL_LIMIT),
            f"no step after \"({CANCEL_AT_STEP} of 6)\" is shown": max(step for _, _, step, _ in steps) == CANCEL_AT_STEP,
            "\"Connect\" shown and enabled, no \"Cancel\" / \"Disconnect\", the port list enabled, the search progress "
            "bar gone, no dialog": (len(connects) == 1 and connects[0].enabled and not others and len(ports) == 1
                                   and ports[0].enabled and not texts_after[1] and not opened),
            f"the diagnostic log records \"Connect on {APP_PORT}: CANCELLED - {CANCELLED}\"": (
                record == ("CANCELLED", CANCELLED)),
            f"AICS sent at most the identity reads of {CANCEL_AT_STEP} rates ({2 * CANCEL_AT_STEP})": (
                len(reads) <= 2 * CANCEL_AT_STEP and len(sent) == len(reads)),
            f"{APP_PORT} is closed: another program can open it": free_after,
        }
        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if passed:
            row.remarks = f"Passed; cancelled {cancelled_in:.2f} s after pressing Cancel."
        else:
            row.remarks = "Failed: " + "; ".join(name for name, ok in checks.items() if not ok)
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        row.fail("Test did not complete.", "\n\n".join(log + [fatal_error, traceback.format_exc()]))
    finally:
        try:
            write_rows({row.test_case_id: row}, fatal_error)
        finally:
            close_app(running)
            if device is not None:
                device.stop()
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
