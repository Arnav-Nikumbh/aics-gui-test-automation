"""GEN-006: Sidebar collapse is remembered after restart (no device needed).

Setup: the sidebar state's registry value is read first (helpers/preferences.py); AICS v2 started and, if it starts
collapsed (remembered from an earlier run), expanded by `wait_for_start_screen`, which logs it.
Steps: read the sidebar (section headings, the 22 view buttons found by name, their title Texts and widths); press
the sidebar toggle (tooltip "Show or hide the names in the sidebar.", UIA Invoke); read it; exit (window close, OK on
the exit question) and start AICS again, without expanding it; read it; press the toggle again; read it.
Expected (Sidebar.toggle / applyCollapsed, AppSettings.saveSidebarCollapsed / loadSidebarCollapsed; workbook GEN-006):
  - expanded: all six section headings shown, every view button has its title Text beside its icon (a title the
    button cuts off with "..." counts as shown and is listed in the output: "External Aiding Simul..." on a
    1920x1080 screen, a possible GUI defect noted in CLAUDE.md);
  - collapsed: no section heading, every view button still found by its name (the view title) but showing only its
    icon (no title Text), and every button narrower than half an expanded one;
  - after the restart the sidebar is still collapsed, and the saved value read after the exit is "true" (logged);
  - pressing the toggle again expands it.
Left unchanged: at the end the sidebar's registry value is put back exactly as it was (deleted if it was not there).
"""

import sys
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.app_exit import restart_app
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import (
    SIDEBAR_TOGGLE_TOOLTIP, START_SCREEN_TIMEOUT, connect_button_shown, press_sidebar_toggle, sidebar_state,
    wait_for_start_screen,
)
from Frame_Work_AICS2.helpers.preferences import SIDEBAR_COLLAPSED, read_raw, restore
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import wait_until
from Frame_Work_AICS2.helpers.view_catalog import SECTIONS, VIEW_TITLES

TOGGLE_TIMEOUT = 5  # s: from pressing the toggle (or the window being ready) to the sidebar in its new state


def looks(state, collapsed):
    """True if the sidebar state is the expected collapsed / expanded one (widths are compared separately)."""
    if state["buttons"] != len(VIEW_TITLES):
        return False
    if collapsed:
        return not state["headings"] and not state["titled"]
    return state["headings"] == sorted(SECTIONS) and len(state["titled"]) == len(VIEW_TITLES)


def read_sidebar(window, collapsed, label, log):
    """The sidebar state once it looks ``collapsed`` (or expanded) with the same widths in two reads in a row (the
    width is animated for 160 ms), or the last one read after TOGGLE_TIMEOUT; logged."""
    previous = []

    def settled():
        seen = sidebar_state(window)
        ready = looks(seen, collapsed) and previous and previous[-1]["widths"] == seen["widths"]
        previous.append(seen)
        return seen if ready else None

    state = wait_until(settled, TOGGLE_TIMEOUT) or sidebar_state(window)
    narrowest, widest = state["widths"]
    cut_off = "".join(f"; {view} shown cut off as \"{text}\"" for view, text in state["cut_off"].items())
    log.append(f"{label}: headings {state['headings']}; {state['buttons']} view buttons found by name, "
               f"{len(state['titled'])} with their title Text{cut_off}; button widths {narrowest}..{widest} px.")
    return state


def main():
    row = Row(
        "GEN-006",
        "Sidebar collapse is remembered after restart",
        "Collapsed, the section headings are hidden and the view buttons show icons only (still found by their "
        "names); the collapsed state is kept after an exit and a new start; the toggle expands it again.",
    )
    running, log, fatal_error = None, [], None
    saved = read_raw(SIDEBAR_COLLAPSED)
    log.append(f"Saved sidebar state before the test: registry value {saved!r} (none: expanded).")
    checks = {}
    try:
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
            return summarize({row.test_case_id: row})
        wait_for_start_screen(running.window, log)
        expanded = read_sidebar(running.window, False, "Expanded at start", log)
        checks["Expanded: all six section headings shown and every view button shows its title (in full or cut "
               "off)"] = looks(expanded, False)

        press_sidebar_toggle(running.window)
        collapsed = read_sidebar(running.window, True, f"After pressing \"{SIDEBAR_TOGGLE_TOOLTIP}\"", log)
        checks["Collapsed: no section heading, every view button still found by its name, icon only"] = looks(
            collapsed, True)
        checks["Collapsed: every view button is narrower than half an expanded one"] = (
            0 < collapsed["widths"][1] < expanded["widths"][0] / 2)

        running = restart_app(running, log)
        after_exit = read_raw(SIDEBAR_COLLAPSED)
        log.append(f"Saved sidebar state after the exit: {after_exit!r}.")
        if not wait_until(lambda: connect_button_shown(running.window), START_SCREEN_TIMEOUT):
            log.append(f"No \"Connect\" button shown {START_SCREEN_TIMEOUT} s after the new window was ready.")
        restarted = read_sidebar(running.window, True, "After the restart", log)
        checks["After the restart the sidebar is still collapsed (no heading, icon-only buttons found by name)"] = (
            looks(restarted, True) and 0 < restarted["widths"][1] < expanded["widths"][0] / 2)
        checks["The collapsed state was saved (registry value \"true\" after the exit)"] = after_exit == "true"

        press_sidebar_toggle(running.window)
        again = read_sidebar(running.window, False, "After pressing the toggle again", log)
        checks["Pressing the toggle again expands it: headings and titles shown, the expanded width"] = (
            looks(again, False) and again["widths"][0] == expanded["widths"][0])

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
            close_app(running)
            restored = restore(SIDEBAR_COLLAPSED, saved)
            row.output += (f"\n\nRegistry sidebar value put back to {saved!r}: "
                           + ("done." if restored else f"FAILED, it is {read_raw(SIDEBAR_COLLAPSED)!r}."))
            if not restored:
                row.status, row.remarks = "FAIL", (row.remarks + "; " if row.remarks else "") + \
                    "The saved sidebar state could not be put back."
        finally:
            write_rows({row.test_case_id: row}, fatal_error)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
