"""GEN-044: Logging without a connection - the status bar log button opens Logging, and logging cannot start.

Steps: start AICS v2 (no device), click the status bar's log button with the mouse (a JavaFX click handler: UIA Invoke
does not reach it), wait for the Logging & CSV Export window, read it.
Expected (texts copied from StatusBar / LoggingView):
  - the status bar shows "Disconnected" and one log button (the record icon, the only icon on the status bar's row,
    which is found as the row of "Disconnected");
  - clicking it opens a view window titled "Logging & CSV Export" within SLOW_VIEW_OPEN_TIMEOUT (60 s: until the
    first Start Log every UIA read of this view takes seconds, up to 46 s seen on one PC, CLAUDE.md §13);
  - "Start Log" is shown and disabled, and "Connect a device first" is shown (workbook);
  - beyond the workbook (LoggingView.refresh): "Stop Log" is shown and disabled, and the state reads "Not recording".
The log button's tooltip ("Logging off. Click to open Logging.") is logged if UIA shows it, not checked.
Side effects: none (the view is left open; AICS is ended by killing java.exe, no exit question).
If AICS2_ROOT is not set, run-app.ps1 fails, or AICS is already open, the row fails with the reason.
"""

import sys
import time
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import bring_to_front, find, is_glyph, labels, snapshot, wait_until
from Frame_Work_AICS2.helpers.views import SLOW_VIEW_OPEN_TIMEOUT, view_window_titles

VIEW = "Logging & CSV Export"
LOG_TIP = "Logging off. Click to open Logging."
CONNECT_FIRST = "Connect a device first"
NOT_RECORDING = "Not recording"


def main():
    row = Row(
        "GEN-044",
        "Logging without a connection",
        f"With no device connected, clicking the status bar's log button opens \"{VIEW}\" within "
        f"{SLOW_VIEW_OPEN_TIMEOUT} s; \"Start Log\" and \"Stop Log\" are disabled, \"{CONNECT_FIRST}\" and "
        f"\"{NOT_RECORDING}\" are shown.",
    )
    running, log, fatal_error = None, [], None
    try:
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
        else:
            window = running.window
            log.append(f"Window \"{window.window_text()}\" ready {running.start_seconds:.1f} s after launch "
                       f"(run-app.ps1 output: {running.output_path.name}).")
            wait_for_start_screen(window, log)
            seen = snapshot(window)
            shown = labels(seen)
            states = [control.rectangle() for name, control in shown if name == "Disconnected"]
            # the status bar row: the row of "Disconnected" (sidebar labels scrolled away also lie low in the window)
            bar = [(name, control) for name, control in shown
                   if states and states[0].top <= control.rectangle().mid_point().y <= states[0].bottom]
            icons = [(name, control) for name, control in bar if is_glyph(name)]
            tips = [item.describe() for item in seen if item.help == LOG_TIP]
            bar_names = [name if not is_glyph(name) else "U+%04X" % ord(name[0]) for name, _ in bar]
            log.append(f"Status bar labels: {bar_names}; controls with the tooltip \"{LOG_TIP}\": "
                       f"{tips or 'none seen through UIA'}.")

            opened_in, seen, titles = None, [], []
            if len(icons) == 1:
                bring_to_front(window)
                start = time.monotonic()
                icons[0][1].click_input()
                if wait_until(lambda: VIEW in view_window_titles(window), SLOW_VIEW_OPEN_TIMEOUT):
                    opened_in = time.monotonic() - start
                seen = snapshot(window)
                titles = view_window_titles(window)
                log.append(f"View windows after the click: {titles or 'none'}"
                           + (f"; \"{VIEW}\" seen {opened_in:.1f} s after the click." if opened_in else "."))
            texts = [name for name, _ in labels(seen)]
            starts = find(seen, control_type="Button", name="Start Log", shown_only=True)
            stops = find(seen, control_type="Button", name="Stop Log", shown_only=True)
            details = [
                "\"Start Log\" buttons: " + (", ".join(item.describe() for item in starts) or "none") + "; "
                "\"Stop Log\" buttons: " + (", ".join(item.describe() for item in stops) or "none") + ".",
                f"Texts of the window: {texts}.",
            ]
            checks = {
                "The status bar shows \"Disconnected\" and one log button (the only icon in it)":
                    "Disconnected" in [name for name, _ in bar] and len(icons) == 1,
                f"Clicking the log button opens \"{VIEW}\" within {SLOW_VIEW_OPEN_TIMEOUT} s":
                    opened_in is not None and opened_in <= SLOW_VIEW_OPEN_TIMEOUT and titles == [VIEW],
                "\"Start Log\" is shown and disabled": len(starts) == 1 and not starts[0].enabled,
                f"\"{CONNECT_FIRST}\" is shown": CONNECT_FIRST in texts,
                "\"Stop Log\" is shown and disabled": len(stops) == 1 and not stops[0].enabled,
                f"The state reads \"{NOT_RECORDING}\"": NOT_RECORDING in texts,
            }
            passed, text = report_checks(checks, details)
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
