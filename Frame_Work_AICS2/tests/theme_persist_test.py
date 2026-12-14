"""GEN-004: Theme switch is remembered after restart (no device needed).

Setup: the saved theme's registry value is read first (helpers/preferences.py; none stored means AICS starts light);
AICS v2 started in its saved theme.
Steps: read the theme button's tooltip and the window's most common colour; press the theme button (UIA Invoke); read
both again; exit (window close, OK on the exit question) and start AICS again; read both; press the theme button to
switch back to the starting theme; read both.
Expected (TopBar.updateThemeButton, AppSettings.saveTheme / loadTheme; workbook GEN-004):
  - in the light theme the tooltip is "Switch to the dark theme.", in the dark theme "Switch to the light theme.";
  - after the press the other theme is active, and after the restart it is still active;
  - switching back gives the starting theme again;
  - beyond the workbook: each time the window's most common colour is one of the active theme's large-area colours
    (theme-*.css: light #F3F5F8 / #FFFFFF, dark #0B1120 / #111827 / #0E1525), so the look changed, not only the
    tooltip; and the saved value after the restart's exit is the new theme (logged).
Left unchanged: at the end the theme's registry value is put back exactly as it was (deleted if it was not there).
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
    THEME_TOOLTIPS, dominant_colour, shown_theme, theme_button, theme_of_colour, wait_for_start_screen,
)
from Frame_Work_AICS2.helpers.preferences import THEME, java_value, read_raw, restore
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import bring_to_front, wait_until

SWITCH_TIMEOUT = 5  # s: from pressing the theme button to the tooltip and the colours of the other theme
OTHER = {"LIGHT": "DARK", "DARK": "LIGHT"}


def read_theme(window, label, log):
    """(theme by tooltip, theme by colour), read until both name the same theme or SWITCH_TIMEOUT passes; logged."""
    def read():
        theme, tooltip = shown_theme(window)
        colour = dominant_colour(window)
        return theme, theme_of_colour(colour), tooltip, colour
    agreed = wait_until(lambda: (lambda seen: seen if seen[0] is not None and seen[0] == seen[1] else None)(read()),
                        SWITCH_TIMEOUT)
    theme, by_colour, tooltip, colour = agreed or read()
    log.append(f"{label}: tooltip \"{tooltip}\" ({theme}); most common colour {colour} "
               f"({by_colour or 'not a theme colour'}).")
    return theme, by_colour


def press_theme_button(window):
    bring_to_front(window)
    theme_button(window).control.invoke()


def main():
    row = Row(
        "GEN-004",
        "Theme switch is remembered after restart",
        "The theme button's tooltip names the other theme (light: \"Switch to the dark theme.\", dark: \"Switch to "
        "the light theme.\"); after pressing it the other theme is active, also after an exit and a new start; "
        "switching back restores the starting theme.",
    )
    running, log, fatal_error = None, [], None
    saved = read_raw(THEME)
    log.append(f"Saved theme before the test: registry value {saved!r} ({java_value(saved) or 'none: light'}).")
    checks = {}
    try:
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
            return summarize({row.test_case_id: row})
        wait_for_start_screen(running.window, log)
        start, start_colour = read_theme(running.window, "At start", log)
        expected_start = java_value(saved) or "LIGHT"
        checks[f"At start the saved theme ({expected_start}) is active: tooltip \"{THEME_TOOLTIPS[expected_start]}\" "
               "and its colours"] = start == expected_start and start_colour == expected_start
        other = OTHER[expected_start]

        press_theme_button(running.window)
        after, after_colour = read_theme(running.window, "After pressing the theme button", log)
        checks[f"After pressing the theme button: tooltip \"{THEME_TOOLTIPS[other]}\" and the {other} colours"] = (
            after == other and after_colour == other)

        running = restart_app(running, log)
        log.append(f"Saved theme after the exit: {read_raw(THEME)!r} ({java_value(read_raw(THEME))}).")
        wait_for_start_screen(running.window, log)
        restarted, restarted_colour = read_theme(running.window, "After the restart", log)
        checks[f"After the restart the {other} theme is still active (tooltip and colours)"] = (
            restarted == other and restarted_colour == other)

        press_theme_button(running.window)
        back, back_colour = read_theme(running.window, "After switching back", log)
        checks[f"Switching back gives the starting {expected_start} theme (tooltip and colours)"] = (
            back == expected_start and back_colour == expected_start)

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
            restored = restore(THEME, saved)
            row.output += (f"\n\nRegistry theme value put back to {saved!r}: "
                           + ("done." if restored else f"FAILED, it is {read_raw(THEME)!r}."))
            if not restored:
                row.status, row.remarks = "FAIL", (row.remarks + "; " if row.remarks else "") + \
                    "The saved theme could not be put back."
        finally:
            write_rows({row.test_case_id: row}, fatal_error)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
