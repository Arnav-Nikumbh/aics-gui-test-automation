"""GEN-059: At least one GNSS constellation.

Setup: for each product in PRODUCTS a simulator at 1 Hz, its stored settings read directly before AICS connects
(helpers/device_link.py), AICS started, connected, Configuration open, Platform tab selected (it reads). The
constellations are the chips of the setting gnss.constellation (ToggleButtons named by the descriptor's bit labels).
Steps per product: turn every chip off and Save; then Reset. On FULL_PRODUCT (OCT3-NS7700T) also: turn every chip off,
turn ONE_CHIP on and Save; Retrieve; end AICS and read the simulator's stored mask.
Expected (workbook GEN-059; SelectionRules, descriptor constraint minSelected, BitsEditor):
  - with no chip on: "<setting name>: select at least 1. Nothing was saved." and one cross with
    "<setting name>: select at least 1"; the name is "Select constellation" on OCT2-NS7300D-01A and "Constellation" on
    the other products;
  - Reset brings the device's chips back;
  - one constellation saves: "Saved 1 of 1 settings" and one tick "Saved and confirmed by the device"; Retrieve shows
    only that chip on; the simulator stores only its bit.
OCT2-NS7300D-01A is only checked for the refusal: a Save that passes the rules there also writes its five
measurement sequences again (likely AICS defect, GEN-055), which is not this case's subject.
Side effects: the OCT3-NS7700T simulator's constellation mask changes; the simulators are stopped.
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

PRODUCTS = ["OCT3-NS7700T", "OCT2-NS7300D-01A"]
FULL_PRODUCT = "OCT3-NS7700T"
WORKBOOK_NAMES = {"OCT2-NS7300D-01A": "Select constellation"}  # "Constellation" elsewhere
PLATFORM = "Platform settings"
SETTING = "gnss.constellation"
ONE_CHIP = "GPS"


def chips(run, tab):
    """{chip name: toggle item} of the constellation setting (read when every setting has a mark)."""
    inputs, _ = cv.control_inputs(run.config.items(), run.product, tab, run.software, SETTING)
    return {item.name: item for item in inputs or [] if item.kind == "Button" and item.toggled is not None}


def chip_states(run, tab):
    return {name: item.toggled for name, item in chips(run, tab).items()}


def set_chips(run, tab, wanted):
    """Toggle the chips to ``wanted`` ({name: on}); return the chips that do not show the wanted state."""
    for name, item in chips(run, tab).items():
        if name in wanted and item.toggled != wanted[name]:
            cv.toggle(item)
    shown = chip_states(run, tab)
    return [name for name, on in wanted.items() if shown.get(name) != on]


def check_product(product_name, log):
    """Run the steps on one product; return its named checks."""
    run = cv.start_run(product_name, log)
    try:
        tab = next(tab for tab in cm.tabs(run.product, run.software) if tab.name == PLATFORM)
        prop = cm.property_by_key(run.product, SETTING)
        item = next(field for field in cm.shown_fields(prop) if field.has_bits)
        minimum = dict(cm.min_selected_rules(run.product)).get(SETTING)
        names = [bit.label for bit in item.bits]
        read_text, _ = run.config.select_tab(PLATFORM)
        before = chip_states(run, tab)
        log.append(f"  {PLATFORM}: \"{read_text}\"; {prop.name}: device mask "
                   f"0x{int(run.values[SETTING][item.name]):02X}, chips {before}; minSelected {minimum}.")

        missed = set_chips(run, tab, {name: False for name in names})
        refused, _ = run.config.press_and_wait(cv.SAVE_TOOLTIP)
        refused_marks = cv.mark_summary(run.config.marks())
        refusal = cm.select_at_least_message(prop, minimum or 1)
        log.append(f"  Every chip off: Save \"{refused}\"; marks {refused_marks}.")
        reset, _ = run.config.press_and_wait(cv.RESET_TOOLTIP)
        after_reset = chip_states(run, tab)
        log.append(f"  Reset: \"{reset}\"; chips {after_reset}.")
        name = WORKBOOK_NAMES.get(product_name, "Constellation")
        checks = {
            f"{product_name}: the setting is named \"{name}\" and needs at least 1": (
                prop.name == name and minimum == 1),
            f"{product_name}: with no chip on, \"{name}: select at least 1{cm.NOT_SAVED}\"": (
                not missed and refused == refusal + cm.NOT_SAVED),
            f"{product_name}: one cross \"{name}: select at least 1\"": refused_marks == {("cross", refusal): 1},
            f"{product_name}: Reset brings the device's chips back": reset == cm.RESET_DONE and after_reset == before,
        }
        if product_name != FULL_PRODUCT:
            return checks

        wanted = {chip: chip == ONE_CHIP for chip in names}
        missed = set_chips(run, tab, wanted)
        saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
        saved_marks = cv.mark_summary(run.config.marks())
        log.append(f"  Only {ONE_CHIP} on: Save \"{saved}\"" + (f" after {seconds:.2f} s" if seconds else "")
                   + f"; marks {saved_marks}.")
        retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
        read_back = chip_states(run, tab)
        log.append(f"  Retrieve: \"{retrieved}\"; chips {read_back}.")
        stored = run.stored_now()
        mask = cm.shown_values(prop, stored[SETTING])[item.name] if stored.get(SETTING) else None
        bit = next(bit.bit for bit in item.bits if bit.label == ONE_CHIP)
        log.append(f"  Stored mask after ending AICS: " + (f"0x{int(mask):02X}" if mask is not None else "none")
                   + f" (expected 0x{1 << bit:02X}, bit {bit}).")
        checks.update({
            f"{product_name}: one constellation saves (\"{cm.save_message([prop])}\", one tick)": (
                not missed and saved == cm.save_message([prop]) and saved_marks == {("tick", cm.SAVED_MARK): 1}),
            f"{product_name}: Retrieve shows only {ONE_CHIP} on": read_back == wanted,
            f"{product_name}: the simulator stores only the {ONE_CHIP} bit": mask is not None and int(mask) == 1 << bit,
        })
        return checks
    finally:
        run.close()


def main():
    row = Row(
        "GEN-059",
        "At least one GNSS constellation",
        "With every constellation off: \"<setting name>: select at least 1. Nothing was saved.\" (\"Select "
        "constellation\" on OCT2-NS7300D-01A, \"Constellation\" elsewhere); one constellation saves.",
    )
    log, fatal_error, checks = [], None, {}
    try:
        for product_name in PRODUCTS:
            log.append(f"{product_name}:")
            checks.update(check_product(product_name, log))
        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if not passed:
            row.remarks = "Failed: " + "; ".join(name for name, ok in checks.items() if not ok)
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        row.fail("Test did not complete.", "\n\n".join(log + [fatal_error, traceback.format_exc()]))
    finally:
        write_rows({row.test_case_id: row}, fatal_error)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
