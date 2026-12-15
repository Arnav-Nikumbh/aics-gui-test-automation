"""GEN-014: Device not detected (virtual port).

Setup: the com0com pair COM10 <-> COM11 (SETUP_WINDOWS.md item 8); the test holds COM11 as a silent device (reads
and keeps what AICS sends, answers nothing: with COM11 closed, com0com blocks AICS's writes and the search hangs,
virtual_device.py); AICS v2 started, COM10 chosen in the port list. The baud rate AICS remembers for COM10 (registry
lastBaud) is read first: AICS tries it first (ConnectionService.baudOrder).
Steps: press Connect and watch the status bar until "Device not detected." (at most WATCH_TIME); read the buttons and
the windows of the process; wait STAY_SECONDS and read the status bar again; open COM10 from the test.
Expected (ConnectionService.connect, Session.finishConnect):
  - "Searching for device at <baud> baud (<n> of 6)..." for n = 1 to 6, in order, with the bauds of baudOrder(the
    remembered baud);
  - then "Device not detected." with the link text "Disconnected", within SEARCH_LIMIT of pressing Connect (each rate:
    open, 200 ms settle, the identity read twice with 250 ms waits: about 0.7 s, so about 4.2 s in all; the total
    time is logged, as the workbook asks), and the search progress bar gone;
  - the message is a problem message: still shown STAY_SECONDS (6 s) later (an ordinary message hides after 5 s);
  - "Connect" shown and enabled, no "Cancel" / "Disconnect", the port list enabled, no dialog opened;
  - AICS's diagnostic log records "Connect on COM10: NOT_DETECTED - Device not detected.";
  - AICS sent the identity read (0x00A1 for DEV_INFO 0xA2A6) IDENTIFY_ATTEMPTS (2) times at each rate, 12 in all, and
    nothing else;
  - COM10 is closed: the test can open it.
Side effects: none (the remembered baud is not changed by a failed search).
"""

import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import (
    DISCONNECTED, PORT_TOOLTIP, StatusBar, baud_order, choose_port, describe_changes, press, search_steps,
)
from Frame_Work_AICS2.helpers.dialogs import dialogs
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.log_files import connect_record
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.preferences import last_baud
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import find, snapshot
from Frame_Work_AICS2.helpers.recorder import read_target
from Frame_Work_AICS2.helpers.virtual_device import APP_PORT, DEVICE_PORT, VirtualDevice, port_free
from Frame_Work_AICS2.helpers.binary_frames import DEV_INFO

NOT_DETECTED = "Device not detected."
IDENTIFY_ATTEMPTS = 2  # ConnectionService.IDENTIFY_ATTEMPTS: quick identity reads per baud rate
WATCH_TIME = 30  # s: from pressing Connect
SEARCH_LIMIT = 8.0  # s: six baud rates of about 0.7 s each, plus opening and closing the port
STAY_SECONDS = 6  # s
STEPS = 6


def main():
    row = Row(
        "GEN-014",
        "Device not detected",
        "With nothing answering on COM10, the search shows \"Searching for device at <baud> baud (1 of 6)...\" up to "
        "\"(6 of 6)\", then \"Device not detected.\", which stays; link text \"Disconnected\"; \"Connect\" enabled; "
        "the port is closed.",
    )
    running, device, log, fatal_error = None, None, [], None
    try:
        free, problem = port_free(DEVICE_PORT)
        if not free:
            row.fail(f"{DEVICE_PORT} is in use or missing (com0com pair, SETUP_WINDOWS.md item 8).", problem)
            return summarize({row.test_case_id: row})
        device = VirtualDevice(target_port=None).start()
        remembered = last_baud(APP_PORT)
        expected_order = baud_order(remembered)
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
            return summarize({row.test_case_id: row})
        window = running.window
        wait_for_start_screen(window, log)
        entries = choose_port(window, APP_PORT)
        log.append(f"Port list {entries}; {APP_PORT} chosen; nothing on {DEVICE_PORT}. Remembered baud for {APP_PORT}: "
                   f"{remembered or 'none'}, so the expected order is {expected_order}.")
        bar = StatusBar(window)
        before = {item.element_info.runtime_id for item in dialogs(window, running.process_id)}
        started = datetime.now()
        press(window, "Connect")
        pressed = time.monotonic()
        seconds, changes = bar.watch(lambda texts: NOT_DETECTED in texts and DISCONNECTED in texts, WATCH_TIME)
        steps = search_steps(changes)
        texts_after = bar.read()
        seen = snapshot(window)
        connects = find(seen, control_type="Button", name="Connect", shown_only=True)
        others = (find(seen, control_type="Button", name="Cancel", shown_only=True)
                  + find(seen, control_type="Button", name="Disconnect", shown_only=True))
        ports = find(seen, control_type="ComboBox", help=PORT_TOOLTIP)
        opened = [item for item in dialogs(window, running.process_id) if item.element_info.runtime_id not in before]
        log.append("Status bar from pressing Connect:\n" + describe_changes(changes))
        log.append(f"Search steps seen: {[(f'{at:.2f} s', baud, f'{step} of {total}') for at, baud, step, total in steps]}"
                   + (f"; \"{NOT_DETECTED}\" {seconds:.2f} s after pressing Connect." if seconds is not None
                      else f"; \"{NOT_DETECTED}\" not seen within {WATCH_TIME} s."))
        log.append(f"Then: status bar {texts_after[0]}, search progress bar {'shown' if texts_after[1] else 'gone'}; "
                   f"buttons {[item.describe() for item in connects + others]}; port list enabled "
                   f"{[item.enabled for item in ports]}; windows opened: {len(opened)}.")
        wait_more = STAY_SECONDS - (time.monotonic() - pressed - (seconds or 0))
        time.sleep(max(0.0, wait_more))
        later = bar.read()[0]
        record = connect_record(APP_PORT, started)
        free_after, problem_after = port_free(APP_PORT)
        sent = device.app_frames()
        reads = [moment - pressed for moment, frame in sent if read_target(frame) == DEV_INFO]
        log.append(f"{STAY_SECONDS} s after the message: status bar {later}. Diagnostic log: {record}. {APP_PORT} "
                   + ("opened by the test." if free_after else f"could not be opened: {problem_after}")
                   + f"\nAICS sent {len(sent)} frames, {len(reads)} identity reads, at "
                   + ", ".join(f"{at:.2f}" for at in reads) + " s after Connect.")

        checks = {
            f"\"Searching for device at <baud> baud (n of {STEPS})...\" for n = 1 to {STEPS} in order, bauds "
            f"{expected_order}": [(baud, step, total) for _, baud, step, total in steps] == [
                (baud, number, STEPS) for number, baud in enumerate(expected_order, 1)],
            f"\"{NOT_DETECTED}\" with \"{DISCONNECTED}\" within {SEARCH_LIMIT:.0f} s, search progress bar gone": (
                seconds is not None and seconds <= SEARCH_LIMIT and NOT_DETECTED in texts_after[0]
                and DISCONNECTED in texts_after[0] and not texts_after[1]),
            f"\"{NOT_DETECTED}\" is still shown {STAY_SECONDS} s later": NOT_DETECTED in later,
            "\"Connect\" shown and enabled, no \"Cancel\" / \"Disconnect\", the port list enabled, no dialog": (
                len(connects) == 1 and connects[0].enabled and not others and len(ports) == 1 and ports[0].enabled
                and not opened),
            f"the diagnostic log records \"Connect on {APP_PORT}: NOT_DETECTED - {NOT_DETECTED}\"": (
                record == ("NOT_DETECTED", NOT_DETECTED)),
            f"AICS sent the identity read {IDENTIFY_ATTEMPTS} times at each rate ({IDENTIFY_ATTEMPTS * STEPS}) and "
            "nothing else": len(reads) == IDENTIFY_ATTEMPTS * STEPS and len(sent) == len(reads),
            f"{APP_PORT} is closed: another program can open it": free_after,
        }
        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if passed:
            row.remarks = f"Passed; the search took {seconds:.2f} s."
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
