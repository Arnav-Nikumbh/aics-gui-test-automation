"""OCT-012: Configuration tabs and groups of OCT3-NS7700T (simulator).

Setup: simulator for OCT3-NS7700T at 1 Hz; AICS connects and opens Configuration.
Steps: read the tab bar (each tab button's visible text and tooltip "<full name>: <group names>"); show every tab and
read its content.
Expected (workbook OCT-012, the lists written out here, not taken from the descriptor):
  - 8 tabs, in order: Output, Magnetometer, Platform, Lever arm, Sensor, Ethernet, CAN, Maintenance;
  - each tab's groups (tooltip, in order): Output: Output type, Baud rate, RS422 CH1 termination, NMEA talker ID, NMEA
    data rate, Binary data rate, Heading output format; Magnetometer: Reference system heading, WMM calculator;
    Platform: Constellation, GNSS speed threshold, Dual antenna heading offset, Use last known heading/position, the
    five measure sequences (heading, horizontal speed, vertical speed, position, altitude), ZUPT; Lever arm: GNSS
    offset, Output offset; Sensor: Barometric pressure offset, Use pressure Vd for pure position, Odometer; Ethernet:
    IP settings, Ports; CAN: CAN output, CAN input; Maintenance: Restore factory settings;
  - every group is shown on its tab (a text of the tab's content starting with the group's name, case ignored);
    the Lever arm tab shows one LEVER ARM table with the columns X / Y / Z and a row per group, "GNSS" and "Output"
    (seen 2026-12-15), so there those row names count (SHOWN_AS);
  - no Platform type, levelling time, reboot or other setting this firmware does not handle (D-02 to D-09): none of
    FORBIDDEN in any tab's content.
Side effects: none (the simulator is stopped).
"""

import sys
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import is_glyph

PRODUCT = "OCT3-NS7700T"
TABS = {
    "Output": ["Output type", "Baud rate", "RS422 CH1 termination", "NMEA talker ID", "NMEA data rate",
               "Binary data rate", "Heading output format"],
    "Magnetometer": ["Reference system heading", "WMM calculator"],
    "Platform": ["Constellation", "GNSS speed threshold", "Dual antenna heading offset",
                 "Use last known heading/position", "Heading measure sequence", "Horizontal speed measure sequence",
                 "Vertical speed measure sequence", "Position measure sequence", "Altitude measure sequence", "ZUPT"],
    "Lever arm": ["GNSS offset", "Output offset"],
    "Sensor": ["Barometric pressure offset", "Use pressure Vd for pure position", "Odometer"],
    "Ethernet": ["IP settings", "Ports"],
    "CAN": ["CAN output", "CAN input"],
    "Maintenance": ["Restore factory settings"],
}
SHOWN_AS = {"GNSS offset": "GNSS", "Output offset": "Output"}  # rows of the Lever arm tab's LEVER ARM table
LEVER_ARM_TABLE = ["LEVER ARM", "X", "Y", "Z"]
FORBIDDEN = ("Platform", "Platform type", "Levelling time", "Leveling time", "Reboot", "INS operation mode",
             "Operation mode", "Barometric altitude enable", "Barometric Vd enable", "IO mode")


def main():
    row = Row(
        "OCT-012",
        "Configuration tabs and groups",
        "8 tabs Output, Magnetometer, Platform, Lever arm, Sensor, Ethernet, CAN, Maintenance with the workbook's "
        "groups; no Platform type, levelling time or reboot setting.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tabs = run.config.tabs()
        shown = [tab.shown for tab in tabs]
        groups = {tab.shown: [group.strip() for group in tab.help.split(": ", 1)[1].split(", ")] if ": " in tab.help
                  else [] for tab in tabs}
        log.append("Tab bar: " + "; ".join(f"\"{tab.shown}\" (name \"{tab.name}\", tooltip \"{tab.help}\")"
                                          for tab in tabs) + ".")
        not_shown, forbidden_seen = {}, {}
        for tab in tabs:
            message, _ = run.config.select_tab(tab.name)
            items = run.config.items()
            content = [item.name for item in cv.once(items[cv.content_start(items):])
                       if item.kind == "Text" and item.name and not is_glyph(item.name)]
            folded = [text.casefold() for text in content]
            if tab.shown == "Lever arm":
                missing = [group for group in TABS[tab.shown]
                           if content[:4] != LEVER_ARM_TABLE or SHOWN_AS[group] not in content]
            else:
                missing = [group for group in TABS.get(tab.shown, [])
                           if not any(text.startswith(group.casefold()) for text in folded)]
            seen = sorted({text for text in content for name in FORBIDDEN if text == name})
            if missing:
                not_shown[tab.shown] = missing
            if seen:
                forbidden_seen[tab.shown] = seen
            log.append(f"{tab.shown}: \"{message}\"; {len(content)} texts; groups not found in the content: "
                       f"{missing or 'none'}; texts {content}.")

        group_problems = {name: (groups.get(name), wanted) for name, wanted in TABS.items()
                          if groups.get(name) != wanted}
        for name, (seen, wanted) in group_problems.items():
            log.append(f"{name}: tooltip groups {seen}, workbook {wanted}.")
        checks = {
            "8 tabs: " + ", ".join(TABS): shown == list(TABS),
            "each tab's tooltip lists the workbook's groups, in order": not group_problems,
            "every group is shown on its tab (Lever arm: the rows GNSS and Output of its LEVER ARM table)": (
                not not_shown),
            "no Platform type, levelling time, reboot or other setting this firmware does not handle": (
                not forbidden_seen),
        }
        if forbidden_seen:
            log.append(f"Settings that must not be shown: {forbidden_seen}.")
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
            if run is not None:
                run.close()
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
