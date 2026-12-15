"""GEN-057: Empty, non-numeric and fractional input.

Setup: simulator for PRODUCT (OCT3-NS7700T) at 1 Hz; its stored settings are read directly before AICS connects
(helpers/device_link.py); AICS connects and opens Configuration.
Steps: Platform tab, number box TEXT_SETTING (GNSS speed threshold; it has no limits in the descriptor, so no
tooltip: found by its place among the tab's settings): empty it and Save, then Reset; type LETTERS and Save, then
Reset. The OCT3-NS7700T Platform tab has no whole-number box, so the fraction goes into the first whole-number box of
the product, WHOLE_SETTING (Ethernet tab, Server port, found by its tooltip "port: 1 to 65535 "): type its value plus
0.5 and Save, then Reset. End AICS and read the simulator's stored settings again.
Expected (workbook GEN-057; SettingText.parse, ValueCodec.validate, SettingsTab.save):
  - empty box: "<label>: enter a value. Nothing was saved." and one cross "<label>: enter a value";
  - letters: "<label>: enter a number. Nothing was saved." and one cross "<label>: enter a number";
  - fraction in a whole-number box: "<label> must be a whole number. Nothing was saved." and one cross with that text;
  - each Reset shows "Back to the values read from the device" with the device's value back in the box;
  - nothing was written: every stored setting of the simulator is as before.
<label> is the descriptor's field label, as AICS shows it (on OCT3-NS7700T internal names such as "minSog", workbook
OCT-019).
Side effects: none (nothing is saved; the simulator is stopped).
"""

import sys
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_model as cm
from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows

PRODUCT = "OCT3-NS7700T"
PLATFORM = "Platform settings"
TEXT_SETTING = "gnss.speedThreshold"
LETTERS = "abc"
WHOLE_TAB = "Ethernet settings"
WHOLE_SETTING = "eth.serverPort"
FRACTION = 0.5  # added to the device value


def setting_box(run, tab, key):
    """The setting's first input box, found by the order of the marks (all settings have a mark after a read)."""
    inputs, _ = cv.control_inputs(run.config.items(), run.product, tab, run.software, key)
    edits = [item for item in inputs or [] if item.kind == "Edit"]
    return edits[0] if edits else None


def attempt(run, tab, key, text, wanted, log):
    """Type ``text``, Save, read message and marks, Reset; return (message ok, marks ok, reset ok)."""
    prop = cm.property_by_key(run.product, key)
    item = cm.shown_fields(prop)[0]
    device_text = cm.text_of(item, run.values[key][item.name])
    box = setting_box(run, tab, key)
    if box is None:
        log.append(f"  {prop.name}: box not found.")
        return False, False, False
    cv.set_text(box, text)
    saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
    marks = cv.mark_summary(run.config.marks())
    reset, _ = run.config.press_and_wait(cv.RESET_TOOLTIP)
    box = setting_box(run, tab, key)
    shown = box.value if box is not None else None
    log.append(f"  {prop.name} (label \"{item.label}\"): typed \"{text}\"; Save \"{saved}\""
               + (f" after {seconds:.2f} s" if seconds is not None else "") + f"; marks {marks or 'none'}; "
               f"Reset \"{reset}\", box \"{shown}\" (device \"{device_text}\"); expected \"{wanted}{cm.NOT_SAVED}\".")
    return (saved == wanted + cm.NOT_SAVED and seconds is not None, marks == {("cross", wanted): 1},
            reset == cm.RESET_DONE and shown == device_text)


def main():
    row = Row(
        "GEN-057",
        "Empty, non-numeric and fractional input",
        "\"<label>: enter a value\", \"<label>: enter a number\" and \"<label> must be a whole number\", each followed "
        "by \". Nothing was saved.\" and shown as a cross on the box; nothing written.",
    )
    run, log, fatal_error, checks = None, [], None, {}
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tabs = {tab.name: tab for tab in cm.tabs(run.product, run.software)}
        text_item = cm.shown_fields(cm.property_by_key(run.product, TEXT_SETTING))[0]
        whole_prop = cm.property_by_key(run.product, WHOLE_SETTING)
        whole_item = cm.shown_fields(whole_prop)[0]

        read_text, _ = run.config.select_tab(PLATFORM)
        log.append(f"{PLATFORM}: \"{read_text}\".")
        empty = attempt(run, tabs[PLATFORM], TEXT_SETTING, "", cm.empty_message(text_item), log)
        letters = attempt(run, tabs[PLATFORM], TEXT_SETTING, LETTERS, cm.not_a_number_message(text_item), log)

        read_text, _ = run.config.select_tab(WHOLE_TAB)
        log.append(f"{WHOLE_TAB}: \"{read_text}\"; {whole_prop.name} is a whole-number box "
                   f"({whole_item.type}, scale {cm.typed_text(whole_item.scale)}).")
        fraction_text = cm.typed_text(run.values[WHOLE_SETTING][whole_item.name] + FRACTION)
        fraction = attempt(run, tabs[WHOLE_TAB], WHOLE_SETTING, fraction_text,
                           cm.whole_number_message(whole_item), log)

        after = run.stored_now()
        changed = cv.unchanged(run.payloads, after)
        log.append(f"Stored settings after ending AICS: {len(after)} read; "
                   + (f"changed: {changed}." if changed else "all as before."))
        checks = {
            f"empty box: \"{cm.empty_message(text_item)}{cm.NOT_SAVED}\"": empty[0],
            f"empty box: one cross \"{cm.empty_message(text_item)}\"": empty[1],
            f"letters: \"{cm.not_a_number_message(text_item)}{cm.NOT_SAVED}\"": letters[0],
            f"letters: one cross \"{cm.not_a_number_message(text_item)}\"": letters[1],
            f"fraction in a whole-number box: \"{cm.whole_number_message(whole_item)}{cm.NOT_SAVED}\"": fraction[0],
            f"fraction: one cross \"{cm.whole_number_message(whole_item)}\"": fraction[1],
            f"each Reset shows \"{cm.RESET_DONE}\" with the device's value back": all(
                result[2] for result in (empty, letters, fraction)),
            "nothing was written: every stored setting of the simulator is as before": (
                not changed and len(after) == len(run.payloads)),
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
            if run is not None:
                run.close()
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
