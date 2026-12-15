"""GEN-015: Port already in use (virtual port).

Setup: the com0com pair COM10 <-> COM11 (SETUP_WINDOWS.md item 8); the test opens COM10 itself (pyserial) and holds
COM11 as a silent device (to see that AICS sends nothing); AICS v2 started, COM10 chosen in the port list.
Steps: press Connect and watch the status bar until the problem message; read the buttons and the windows of the
process; wait STAY_SECONDS and read the status bar again; close the test's COM10.
Expected (SerialTransport.open, ConnectionService.connect: PORT_ERROR ends the search at the first rate;
Session.finishConnect):
  - "Unable to open COM10 (in use by another program or not present)" with the link text "Disconnected" within
    PROBLEM_LIMIT of pressing Connect, and no "(2 of 6)" step;
  - it is a problem message: still shown STAY_SECONDS (6 s) later;
  - "Connect" shown and enabled, no "Cancel" / "Disconnect", the port list enabled, the search progress bar gone, no
    dialog;
  - AICS's diagnostic log records "Connect on COM10: PORT_ERROR - Unable to open COM10 (...)";
  - nothing reached COM11 (AICS never had the port).
Side effects: none.
"""

import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import serial

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import (
    DISCONNECTED, PORT_TOOLTIP, StatusBar, choose_port, describe_changes, press, search_steps,
)
from Frame_Work_AICS2.helpers.dialogs import dialogs
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.log_files import connect_record
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import find, snapshot
from Frame_Work_AICS2.helpers.virtual_device import APP_PORT, DEVICE_BAUD, DEVICE_PORT, VirtualDevice, port_free

IN_USE = f"Unable to open {APP_PORT} (in use by another program or not present)"
PROBLEM_LIMIT = 3.0  # s: opening fails at once; plus status bar reads
WATCH_TIME = 10  # s
STAY_SECONDS = 6  # s


def main():
    row = Row(
        "GEN-015",
        "Port already in use",
        f"With {APP_PORT} held by another program, Connect shows \"{IN_USE}\"; link text \"Disconnected\"; "
        "\"Connect\" enabled; no error dialog.",
    )
    running, device, holder, log, fatal_error = None, None, None, [], None
    try:
        for name in (APP_PORT, DEVICE_PORT):
            free, problem = port_free(name)
            if not free:
                row.fail(f"{name} is in use or missing (com0com pair, SETUP_WINDOWS.md item 8).", problem)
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
        holder = serial.Serial(APP_PORT, DEVICE_BAUD, timeout=0.1)
        log.append(f"Port list {entries}; {APP_PORT} chosen; the test holds {APP_PORT} open (pyserial) and a silent "
                   f"device on {DEVICE_PORT}.")
        bar = StatusBar(window)
        before = {item.element_info.runtime_id for item in dialogs(window, running.process_id)}
        started = datetime.now()
        press(window, "Connect")
        pressed = time.monotonic()
        seconds, changes = bar.watch(lambda texts: IN_USE in texts and DISCONNECTED in texts, WATCH_TIME)
        texts_after = bar.read()
        seen = snapshot(window)
        connects = find(seen, control_type="Button", name="Connect", shown_only=True)
        others = (find(seen, control_type="Button", name="Cancel", shown_only=True)
                  + find(seen, control_type="Button", name="Disconnect", shown_only=True))
        ports = find(seen, control_type="ComboBox", help=PORT_TOOLTIP)
        opened = [item for item in dialogs(window, running.process_id) if item.element_info.runtime_id not in before]
        steps = search_steps(changes)
        log.append("Status bar from pressing Connect:\n" + describe_changes(changes))
        log.append((f"\"{IN_USE}\" {seconds:.2f} s after pressing Connect." if seconds is not None
                    else f"\"{IN_USE}\" not seen within {WATCH_TIME} s.")
                   + f" Steps seen: {[(baud, f'{step} of {total}') for _, baud, step, total in steps]}.")
        log.append(f"Then: status bar {texts_after[0]}, search progress bar {'shown' if texts_after[1] else 'gone'}; "
                   f"buttons {[item.describe() for item in connects + others]}; port list enabled "
                   f"{[item.enabled for item in ports]}; windows opened: {len(opened)}.")
        time.sleep(max(0.0, STAY_SECONDS - (time.monotonic() - pressed - (seconds or 0))))
        later = bar.read()[0]
        record = connect_record(APP_PORT, started)
        received = sum(len(chunk) for _, chunk in device.sent)
        log.append(f"{STAY_SECONDS} s after the message: status bar {later}. Diagnostic log: {record}. Bytes that "
                   f"reached {DEVICE_PORT}: {received}.")

        checks = {
            f"\"{IN_USE}\" with \"{DISCONNECTED}\" within {PROBLEM_LIMIT:.0f} s, no second search step": (
                seconds is not None and seconds <= PROBLEM_LIMIT and all(step == 1 for _, _, step, _ in steps)),
            f"the message is still shown {STAY_SECONDS} s later": IN_USE in later,
            "\"Connect\" shown and enabled, no \"Cancel\" / \"Disconnect\", the port list enabled, the search progress "
            "bar gone, no dialog": (len(connects) == 1 and connects[0].enabled and not others and len(ports) == 1
                                   and ports[0].enabled and not texts_after[1] and not opened),
            f"the diagnostic log records \"Connect on {APP_PORT}: PORT_ERROR - {IN_USE}\"": record == ("PORT_ERROR", IN_USE),
            f"nothing reached {DEVICE_PORT}": received == 0,
        }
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
            for closer in (holder, device):
                if closer is not None:
                    try:
                        closer.close() if closer is holder else closer.stop()
                    except Exception:
                        pass
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
