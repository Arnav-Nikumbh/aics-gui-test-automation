"""OCT-026: CAN settings save (simulator part).

Setup: simulator for OCT3-NS7700T at 1 Hz (its stored settings are read directly before AICS connects); AICS connects
and opens Configuration; the CAN tab is selected (it reads).
Steps (workbook OCT-026, simulator part): CAN output ON, CAN termination ON, J1939 source address 0x51, Speed
identifier 0x18FEF100 (the two numbers are hexadecimal boxes: typed as "0x51" / "0x18FEF100"); Save; Retrieve; end
AICS and read the simulator's stored CAN settings.
Expected: "Saved <n> of <n> settings" for the settings that differ from the device, one tick "Saved and confirmed by the
device" each; Retrieve shows the four values; the simulator stores them (switches at their ON value, 0x51, 0x18FEF100).
Not run here: the hardware part (power the unit off and on, connect, Retrieve: CAN output reads OFF again on firmware
1.1, Q-12, a firmware issue) needs a PLX/OCT unit; the workbook row stays "No" until it runs on hardware.
Side effects: the simulator's CAN settings change; the simulator is stopped.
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
CAN = "CAN settings"
SWITCHES = ["can.enable", "can.termination"]  # set ON
NUMBERS = {"can.j1939Sa": 0x51, "can.speedId": 0x18FEF100}


def switch_state(run, tab, key):
    """The switch's toggle state (a switch is one ToggleButton named by its label), or None if not found."""
    found = list(cv.chip_inputs(run, tab, key).values())
    return found[0].toggled if len(found) == 1 else None


def main():
    row = Row(
        "OCT-026",
        "CAN settings save (simulator part)",
        "CAN output ON, CAN termination ON, J1939 source address 0x51 and Speed identifier 0x18FEF100 save with ticks "
        "and read back.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tab = next(tab for tab in cm.tabs(run.product, run.software) if tab.name == CAN)
        props = {key: cm.property_by_key(run.product, key) for key in SWITCHES + list(NUMBERS)}
        items = {key: cm.shown_fields(prop)[0] for key, prop in props.items()}
        read_text, _ = run.config.select_tab(CAN)
        before = {key: switch_state(run, tab, key) for key in SWITCHES}
        before.update({key: cv.setting_edits(run, tab, key)[0].value for key in NUMBERS})
        log.append(f"{CAN}: \"{read_text}\"; shown {before}; device {[run.values[key] for key in props]}.")
        log.append("Not run: the hardware part (power cycle, Q-12) needs a device.")

        missed = []
        for key in SWITCHES:
            found = list(cv.chip_inputs(run, tab, key).values())
            if len(found) != 1:
                missed.append(key)
            elif not found[0].toggled:
                cv.toggle(found[0])
        for key, value in NUMBERS.items():
            cv.set_text(cv.setting_edits(run, tab, key)[0], cm.box_text(items[key], value))
        wanted = {key: cm.switch_on_raw(items[key]) for key in SWITCHES}
        wanted.update(NUMBERS)
        changed = [props[key] for key in props if run.values[key][items[key].name] != wanted[key]]
        saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
        marks = cv.mark_summary(run.config.marks())
        log.append(f"Typed {[cm.box_text(items[key], value) for key, value in NUMBERS.items()]}, switches ON: Save "
                   f"\"{saved}\"" + (f" after {seconds:.2f} s" if seconds is not None else "") + f"; marks {marks}; "
                   f"settings differing from the device {[prop.key for prop in changed]}.")
        retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
        after = {key: switch_state(run, tab, key) for key in SWITCHES}
        after.update({key: cv.setting_edits(run, tab, key)[0].value for key in NUMBERS})
        log.append(f"Retrieve: \"{retrieved}\"; shown {after}.")
        stored = run.stored_now()
        stored_values = {key: cm.shown_values(props[key], stored[key])[items[key].name] if stored.get(key) else None
                         for key in props}
        log.append(f"Stored after ending AICS: {stored_values} (expected {wanted}).")

        checks = {
            "both switches were found and turned ON": not missed,
            f"the Save shows \"{cm.save_message(changed)}\" with one tick per changed setting": (
                bool(changed) and saved == cm.save_message(changed)
                and marks == {("tick", cm.SAVED_MARK): len(changed)}),
            "Retrieve shows CAN output ON, CAN termination ON, "
            + ", ".join(f"\"{cm.text_of(items[key], value)}\"" for key, value in NUMBERS.items()): (
                after == {**{key: True for key in SWITCHES},
                          **{key: cm.text_of(items[key], value) for key, value in NUMBERS.items()}}),
            "the simulator stores the switches ON, 0x51 and 0x18FEF100": stored_values == wanted,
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
