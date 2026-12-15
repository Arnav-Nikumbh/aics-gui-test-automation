"""OCT-011: Diagnostics items for OCT3-NS7700T (simulator).

Setup: simulator for OCT3-NS7700T at 1 Hz; AICS connects and opens Diagnostics.
Steps: select each tab and read its labels (each once; status_lights.tab_contents).
Expected (workbook OCT-011; the names written out here, not taken from the descriptor):
  - none of these appear (never set by this firmware): Mag saturation, COM port 2 Rx overrun, Mag temperature,
    Operation mode, Jamming, Spoofing, Diff corrections (case ignored, anywhere in a label);
  - these appear: the RESET card with "Power reset" and "Watchdog reset" (the workbook's reset flag); Fix type with a
    value of FIX_TYPES (NO FIX, GNSS FIX, DGNSS FIX, FIXED POSITION, RTK FIX, RTK FLOAT, SBAS FIX, MOVING BASE FIX,
    MOVING BASE FLOAT); "COM-port Rx overrun (RS232 / RS422 CH1 / RS422 CH2)"; Dual antenna fix; the ALIGNMENT card
    with its items and the ETHERNET card with its items.
GEN-040 compares every tab with the status model; this case checks the workbook's named items.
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
from Frame_Work_AICS2.helpers.status_lights import tab_contents
from Frame_Work_AICS2.helpers.ui_find import find, snapshot, wait_until

PRODUCT = "OCT3-NS7700T"
VIEW = "Diagnostics"
ABSENT = ("Mag saturation", "COM port 2 Rx overrun", "Mag temperature", "Operation mode", "Jamming", "Spoofing",
          "Diff corrections")
FIX_TYPES = ("NO FIX", "GNSS FIX", "DGNSS FIX", "FIXED POSITION", "RTK FIX", "RTK FLOAT", "SBAS FIX",
             "MOVING BASE FIX", "MOVING BASE FLOAT")
COM_OVERRUN = "COM-port Rx overrun (RS232 / RS422 CH1 / RS422 CH2)"
TAB_TIMEOUT = 3  # s: from selecting a tab to its labels being shown


def following(labels, title, stop_titles):
    """The labels after the card title ``title`` up to the next card title (upper case) or the end."""
    if title not in labels:
        return None
    found = []
    for label in labels[labels.index(title) + 1:]:
        if label.isupper() and label in stop_titles:
            break
        found.append(label)
    return found


def main():
    row = Row(
        "OCT-011",
        "Diagnostics items for OCT3-NS7700T",
        "No Mag saturation, COM port 2 Rx overrun, Mag temperature, Operation mode, Jamming, Spoofing, Diff "
        "corrections; Reset flag (Power reset / Watchdog reset), Fix type, COM-port Rx overrun (RS232 / RS422 CH1 / "
        "RS422 CH2), Dual antenna fix, Alignment and Ethernet items shown.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log, view=VIEW)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or the view did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tabs = find(snapshot(run.window), control_type="Tab", shown_only=True)
        if len(tabs) != 1:
            raise RuntimeError(f"{len(tabs)} tab panes shown in {VIEW}")
        tab_control = tabs[0].control
        headers = [item.name for item in find(snapshot(tab_control), control_type="TabItem")]
        labels = []
        for header in headers:
            find(snapshot(tab_control), control_type="TabItem", name=header)[0].control.iface_selection_item.Select()
            wait_until(lambda: tab_contents(tab_control), TAB_TIMEOUT)
            shown = [name for name, _ in tab_contents(tab_control)]
            labels += shown
            log.append(f"{header}: {shown}.")
        titles = {label for label in labels if label.isupper() and len(label) > 3 and label not in FIX_TYPES}
        reset = following(labels, "RESET", titles) or []
        alignment = following(labels, "ALIGNMENT", titles) or []
        ethernet = following(labels, "ETHERNET", titles) or []
        fix_type = labels[labels.index("Fix type") + 1] if "Fix type" in labels[:-1] else None
        present_absent = [name for name in ABSENT if any(name.casefold() in label.casefold() for label in labels)]
        log.append(f"Card titles {sorted(titles)}; RESET {reset}; Fix type \"{fix_type}\"; ALIGNMENT {alignment}; "
                   f"ETHERNET {ethernet}.")
        checks = {
            "none of " + ", ".join(ABSENT) + " appears": not present_absent,
            "the RESET card shows \"Power reset\" and \"Watchdog reset\"": (
                "Power reset" in reset and "Watchdog reset" in reset),
            "Fix type is shown with one of " + ", ".join(FIX_TYPES): fix_type in FIX_TYPES,
            f"\"{COM_OVERRUN}\" is shown": COM_OVERRUN in labels,
            "Dual antenna fix is shown": "Dual antenna fix" in labels,
            "the ALIGNMENT card and the ETHERNET card are shown with their items": bool(alignment) and bool(ethernet),
        }
        if present_absent:
            log.append(f"Shown although this firmware never sets it: {present_absent}.")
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
