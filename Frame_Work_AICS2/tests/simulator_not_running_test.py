"""GEN-016: Simulator selected but not running - Connect reports a problem and AICS stays disconnected.

Setup: nothing listens on 127.0.0.1:47001 (checked first), AICS v2 started, the port list on "Device simulator
(127.0.0.1:47001)".
Steps: press Connect, watch the status bar for up to 10 s, then read the top bar and the windows of the process.
Expected (Session.connect / ConnectionService.connect: a port that cannot be opened ends the search with the Java
error text as the message, state DISCONNECTED):
  - a message other than the progress messages ("Opening ...", "Searching for device ...") is shown within
    PROBLEM_LIMIT s of pressing Connect (workbook: "within about 2 s"; Windows retries a refused local connection for
    about 2 s); its text comes from Java and is only logged (workbook automation note);
  - the link text returns to "Disconnected" within the same limit and never reads "Connected";
  - "Connect" is shown and enabled, "Disconnect" is not shown, the port list is enabled;
  - no dialog opened (no window under the main window, no other window of the process, beyond those already there
    before Connect, which are logged), and the main window still takes input.
Side effects: none. If the simulator port is in use, the row fails ("stop the simulator first").
"""

import re
import sys
import time
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import (
    CONNECTED, DISCONNECTED, PORT_TOOLTIP, StatusBar, describe_changes, is_link_text, press,
)
from Frame_Work_AICS2.helpers.dialogs import dialogs, takes_input
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import SIM_HOST, SIM_PORT, SIMULATOR_ENTRY, port_open
from Frame_Work_AICS2.helpers.ui_find import find, snapshot, value_of

PROBLEM_LIMIT = 3.0  # s: "about 2 s" in the workbook, plus one status bar read
WATCH_TIME = 10  # s: how long the status bar is watched after pressing Connect
PROGRESS = re.compile(r"^(Opening .*\.\.\.|Searching for device at \d+ baud \(\d of \d\)\.\.\.)$")


def describe_window(item):
    """Name, control type, class and size of a window (to tell a tooltip popup from a dialog in the log)."""
    rect = item.rectangle()
    return (f"\"{item.window_text()}\" {item.element_info.control_type} {item.element_info.class_name} "
            f"{rect.width()}x{rect.height()}")


def main():
    row = Row(
        "GEN-016",
        "Simulator selected but not running",
        f"With nothing on {SIM_HOST}:{SIM_PORT}, Connect shows a problem message within {PROBLEM_LIMIT:.0f} s, the "
        "link text returns to \"Disconnected\", \"Connect\" is enabled, the port list is enabled, no dialog opens.",
    )
    running, log, fatal_error = None, [], None
    try:
        if port_open():
            row.fail(f"Something listens on {SIM_HOST}:{SIM_PORT}: stop the simulator first.")
            return summarize({row.test_case_id: row})
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
        else:
            window = running.window
            log.append(f"Window \"{window.window_text()}\" ready {running.start_seconds:.1f} s after launch.")
            wait_for_start_screen(window, log)
            selected = value_of(find(snapshot(window), control_type="ComboBox", help=PORT_TOOLTIP)[0].control)
            bar = StatusBar(window)
            # A window already there before Connect (seen 2026-12-15 in a full run: one nameless window of the
            # process, most likely a JavaFX tooltip popup under the resting mouse) is not one that Connect opened
            before = dialogs(window, running.process_id)
            before_ids = {item.element_info.runtime_id for item in before}
            dialogs_before = [describe_window(item) for item in before]
            press(window, "Connect")
            pressed = time.monotonic()
            problem_at = {}

            def problem_shown(texts):
                messages = [text for text in texts if not is_link_text(text) and not PROGRESS.match(text)]
                if messages and DISCONNECTED in texts and "at" not in problem_at:
                    problem_at["at"] = time.monotonic() - pressed
                    problem_at["text"] = messages[0]
                return "at" in problem_at

            _, changes = bar.watch(problem_shown, WATCH_TIME)
            seen = snapshot(window)
            connects = find(seen, control_type="Button", name="Connect", shown_only=True)
            disconnects = find(seen, control_type="Button", name="Disconnect", shown_only=True)
            ports = find(seen, control_type="ComboBox", help=PORT_TOOLTIP)
            opened = [item for item in dialogs(window, running.process_id)
                      if item.element_info.runtime_id not in before_ids]
            log.extend([
                f"Port list before Connect: \"{selected}\".",
                "Status bar from pressing Connect:\n" + describe_changes(changes),
                (f"Problem message \"{problem_at['text']}\" with \"Disconnected\" {problem_at['at']:.2f} s after "
                 "pressing Connect." if problem_at else f"No problem message within {WATCH_TIME} s."),
                f"Buttons: {[item.describe() for item in connects + disconnects]}; port list: "
                f"{[item.describe() for item in ports]}; windows of the process before Connect: "
                f"{dialogs_before or 'none'}; opened after: {[describe_window(item) for item in opened] or 'none'}.",
            ])
            checks = {
                f"The port list shows \"{SIMULATOR_ENTRY}\"": selected == SIMULATOR_ENTRY,
                f"A problem message is shown within {PROBLEM_LIMIT:.0f} s, with \"Disconnected\"":
                    bool(problem_at) and problem_at["at"] <= PROBLEM_LIMIT,
                "The link text never reads \"Connected\"":
                    not any(text.startswith(CONNECTED) for _, texts, _ in changes for text in texts),
                "\"Connect\" is shown and enabled, \"Disconnect\" is not shown":
                    len(connects) == 1 and connects[0].enabled and not disconnects,
                "The port list is enabled": len(ports) == 1 and ports[0].enabled,
                "No dialog opened and the main window takes input": not opened and takes_input(window),
            }
            passed, text = report_checks(checks, [])
            log.append(text)
            row.finish(passed, "\n\n".join(log))
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        row.fail("Test did not complete.", "\n\n".join(log + [fatal_error]))
    finally:
        try:
            write_rows({row.test_case_id: row}, fatal_error)
        finally:
            close_app(running)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
