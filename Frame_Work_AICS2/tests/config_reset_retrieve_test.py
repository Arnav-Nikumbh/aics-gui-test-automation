"""GEN-053: Reset and Retrieve.

Setup: simulator for PRODUCT (OCT3-NS7700T) at 1 Hz; its stored settings are read directly before AICS connects
(helpers/device_link.py); AICS connects and opens Configuration; the Platform tab is selected (it reads).
Steps: type a new value into one number box (TARGET, GNSS speed threshold: the shown value + 0.5) without saving;
press "Reset"; type the new value again; press "Retrieve"; end AICS and read the simulator's stored settings again.
Expected (workbook GEN-053; SettingsTab.reset / retrieve):
  - before Reset the box shows the typed value, and it is the only input that differs from the device;
  - Reset shows "Back to the values read from the device", the old value is back in the box, every input shows the
    device's value and every setting has its tick "Read from the device" again;
  - Retrieve shows "Read <n> settings" (n = the tab's settings), every input shows the device's value and every
    setting has a tick;
  - nothing was written: every stored setting of the simulator is as before.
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
TAB = "Platform settings"
TARGET = "gnss.speedThreshold"  # one number box
STEP = 0.5  # added to the shown value


def tab_state(run, tab, target_key):
    """(the target box's text, value problems, mark summary) of the shown tab."""
    items = run.config.items()
    inputs, _ = cv.control_inputs(items, run.product, tab, run.software, target_key)
    problems, _ = cv.compare_values(items, run.product, tab, run.software, run.values)
    text = inputs[0].value if inputs else None
    return text, problems, cv.mark_summary(cv.marks(items))


def main():
    row = Row(
        "GEN-053",
        "Reset and Retrieve",
        "Reset shows \"Back to the values read from the device\" and the old value is back; Retrieve shows "
        "\"Read <n> settings\" with the device's value; nothing was written.",
    )
    run, log, fatal_error, checks = None, [], None, {}
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tab = next(tab for tab in cm.tabs(run.product, run.software) if tab.name == TAB)
        count = sum(prop.readable for prop in cm.settings_of(tab, run.product, run.software))
        read_text, seconds = run.config.select_tab(TAB)
        log.append(f"{TAB}: \"{read_text}\"" + (f" after {seconds:.2f} s." if seconds is not None else "."))
        prop = cm.property_by_key(run.product, TARGET)
        field = cm.shown_fields(prop)[0]
        old_text = cm.text_of(field, run.values[TARGET][field.name])
        new_text = cm.text_of(field, run.values[TARGET][field.name] + STEP)
        ticks = {("tick", cm.READ_MARK): count}

        inputs, _ = cv.control_inputs(run.config.items(), run.product, tab, run.software, TARGET)
        cv.set_text(inputs[0], new_text)
        typed, typed_problems, _ = tab_state(run, tab, TARGET)
        log.append(f"Typed \"{new_text}\" into {prop.name} (shown \"{old_text}\" before): the box shows \"{typed}\"; "
                   f"differences from the device: {typed_problems or 'none'}.")

        reset_text, reset_seconds = run.config.press_and_wait(cv.RESET_TOOLTIP)
        after_reset, reset_problems, reset_marks = tab_state(run, tab, TARGET)
        log.append(f"Reset: \"{reset_text}\"" + (f" after {reset_seconds:.2f} s" if reset_seconds is not None else "")
                   + f"; the box shows \"{after_reset}\"; marks {reset_marks}; differences: {reset_problems or 'none'}.")

        inputs, _ = cv.control_inputs(run.config.items(), run.product, tab, run.software, TARGET)
        cv.set_text(inputs[0], new_text)
        retyped, _, _ = tab_state(run, tab, TARGET)
        retrieve_text, retrieve_seconds = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
        after_retrieve, retrieve_problems, retrieve_marks = tab_state(run, tab, TARGET)
        log.append(f"Typed \"{new_text}\" again (box \"{retyped}\"); Retrieve: \"{retrieve_text}\""
                   + (f" after {retrieve_seconds:.2f} s" if retrieve_seconds is not None else "")
                   + f"; the box shows \"{after_retrieve}\"; marks {retrieve_marks}; differences: "
                   f"{retrieve_problems or 'none'}.")

        after = run.stored_now()
        changed = cv.unchanged(run.payloads, after)
        log.append(f"Stored settings after ending AICS: {len(after)} read; "
                   + (f"changed: {changed}." if changed else "all as before."))

        checks = {
            f"{TAB} reads with \"{cm.read_message(count)}\"": read_text == cm.read_message(count),
            f"before Reset the box shows the typed \"{new_text}\", the only input that differs from the device": (
                typed == new_text and len(typed_problems) == 1 and prop.name in typed_problems[0]),
            f"Reset shows \"{cm.RESET_DONE}\"": reset_text == cm.RESET_DONE and reset_seconds is not None,
            f"after Reset the box shows the old \"{old_text}\" and every input the device's value": (
                after_reset == old_text and not reset_problems),
            f"after Reset every setting has its tick \"{cm.READ_MARK}\"": reset_marks == ticks,
            f"Retrieve shows \"{cm.read_message(count)}\"": (
                retyped == new_text and retrieve_text == cm.read_message(count) and retrieve_seconds is not None),
            f"after Retrieve the box shows the device's \"{old_text}\" and every input the device's value": (
                after_retrieve == old_text and not retrieve_problems),
            f"after Retrieve every setting has a tick \"{cm.READ_MARK}\"": retrieve_marks == ticks,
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
