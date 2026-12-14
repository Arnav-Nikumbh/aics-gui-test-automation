"""GEN-012: Disconnect closes the device views only.

Setup: simulator (OCT3-NS7700T, 10 Hz), AICS v2 connected; Velocity, Configuration, Health Byte Decoder and Logging &
CSV Export opened from the sidebar, in that order (Logging last: every UIA read of the window takes seconds while it is
open, CLAUDE.md §13).
Steps: press Disconnect; watch the status bar; read the top bar and the open view windows.
Expected (Session.disconnectWithMessage, StatusBar, WorkArea closing the views that need a device):
  - the message "Device disconnected." and the link text "Disconnected" within DISCONNECT_LIMIT s;
  - the port ("Simulator · <baud>") is no longer shown;
  - "Connect" is back and enabled, "Disconnect" not shown, the port list enabled;
  - Velocity and Configuration are closed; Logging & CSV Export and Health Byte Decoder stay open (the views that
    need no device, view_catalog.NO_DEVICE_VIEWS).
Side effects: none (simulator only). If the simulator or AICS does not start, or the connection fails, the row fails.
"""

import sys
import time
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connect_checks import PORT_AND_BAUD
from Frame_Work_AICS2.helpers.connection import (
    DISCONNECTED, PORT_TOOLTIP, StatusBar, connect, connected_text, describe_changes, press,
)
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.ui_find import find, snapshot, wait_until
from Frame_Work_AICS2.helpers.view_catalog import NO_DEVICE_VIEWS
from Frame_Work_AICS2.helpers.views import open_view, view_window_titles

PRODUCT = "OCT3-NS7700T"
VIEWS = ("Velocity", "Configuration", "Health Byte Decoder", "Logging & CSV Export")
MESSAGE = "Device disconnected."
DISCONNECT_LIMIT = 10  # s: with Logging & CSV Export open one status bar read can take seconds
VIEWS_CLOSE_LIMIT = 20  # s: from pressing Disconnect to the device views being gone (slow reads, as above)


def main():
    staying = tuple(view for view in VIEWS if view in NO_DEVICE_VIEWS)
    closing = tuple(view for view in VIEWS if view not in NO_DEVICE_VIEWS)
    row = Row(
        "GEN-012",
        "Disconnect closes the device views only",
        f"After Disconnect: \"{MESSAGE}\", link text \"Disconnected\", no port shown, \"Connect\" enabled, port list "
        f"enabled; {' and '.join(closing)} closed; {' and '.join(staying)} still open.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    try:
        try:
            simulator = start_simulator(PRODUCT)
            running = launch_app()
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start.", str(error))
        else:
            window = running.window
            wait_for_start_screen(window, log)
            bar = StatusBar(window)
            seconds, changes = connect(window, PRODUCT, bar=bar)
            if seconds is None:
                row.fail(f"Not \"{connected_text(PRODUCT)}\".", describe_changes(changes))
                return summarize({row.test_case_id: row})
            log.append(f"Connected to {PRODUCT} in {seconds:.2f} s.")
            for view in VIEWS:
                opened_in = open_view(window, view)
                log.append(f"{view}: " + (f"open after {opened_in:.1f} s." if opened_in is not None
                                          else "did not open."))
            titles_before = view_window_titles(window)
            log.append(f"View windows before Disconnect: {titles_before}.")

            press(window, "Disconnect")
            pressed = time.monotonic()
            disconnected_in, changes = bar.watch(lambda texts: DISCONNECTED in texts and MESSAGE in texts,
                                                 DISCONNECT_LIMIT)
            closed = wait_until(lambda: sorted(view_window_titles(window)) == sorted(staying), VIEWS_CLOSE_LIMIT)
            closed_in = time.monotonic() - pressed
            titles_after = view_window_titles(window)
            texts_after, _ = bar.read()
            seen = snapshot(window)
            connects = find(seen, control_type="Button", name="Connect", shown_only=True)
            disconnects = find(seen, control_type="Button", name="Disconnect", shown_only=True)
            ports = find(seen, control_type="ComboBox", help=PORT_TOOLTIP)
            log.extend([
                "Status bar from pressing Disconnect:\n" + describe_changes(changes),
                f"View windows after Disconnect ({closed_in:.1f} s after pressing it): {titles_after}.",
                f"Status bar texts at the end: {texts_after}; buttons: "
                f"{[item.describe() for item in connects + disconnects]}; port list: "
                f"{[item.describe() for item in ports]}.",
            ])
            checks = {
                f"All {len(VIEWS)} views were open before Disconnect": sorted(titles_before) == sorted(VIEWS),
                f"\"{MESSAGE}\" and \"Disconnected\" within {DISCONNECT_LIMIT} s": disconnected_in is not None,
                "The port is no longer shown": not any(PORT_AND_BAUD.match(text) for text in texts_after),
                "\"Connect\" is back and enabled, \"Disconnect\" is not shown":
                    len(connects) == 1 and connects[0].enabled and not disconnects,
                "The port list is enabled": len(ports) == 1 and ports[0].enabled,
                f"{' and '.join(closing)} are closed, {' and '.join(staying)} stay open":
                    bool(closed) and sorted(titles_after) == sorted(staying),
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
            stop_simulator(simulator)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
