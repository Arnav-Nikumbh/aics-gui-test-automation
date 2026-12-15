"""OCT-023: Constellation choices.

Setup: simulator for OCT3-NS7700T at 1 Hz, its constellation at the factory value (the simulator starts every setting
at the descriptor's default; its stored mask is read directly before AICS connects); AICS connects and opens
Configuration; the Platform tab is selected (it reads). The constellations are the chips of gnss.constellation.
Steps: read the chips; turn every chip off and Save, Reset; only SBAS on and Save, Retrieve; only GPS on and Save,
Retrieve; end AICS and read the simulator's stored mask.
Expected (workbook OCT-023):
  - systems GPS, GLONASS, GALILEO, SBAS, BEIDOU, QZSS, NAVIC; the factory value has all but QZSS (mask 0x5F, D-14);
  - none: "Constellation: select at least 1. Nothing was saved." with one cross; Reset brings the chips back;
  - SBAS only: refused (user manual 11.4.5.16.4: SBAS alone is no fix source): a message ending ". Nothing was
    saved.", a cross, and Retrieve shows the chips as before. The workbook's open point 2 says the code counts SBAS
    (descriptor minSelected over every bit), so AICS likely saves it: the test keeps the manual's expectation until the
    team decides and fails on it;
  - GPS only saves ("Saved 1 of 1 settings"; the setting is "none-readback", so AICS waits about 2 s and reads back:
    the tick may say "Saved and confirmed by the device" or "Sent; the device gives no confirmation for this setting");
    Retrieve shows only GPS; the simulator stores mask 0x01.
Side effects: the simulator's constellation mask changes; the simulator is stopped.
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
SETTING = "gnss.constellation"
SYSTEMS = ["GPS", "GLONASS", "GALILEO", "SBAS", "BEIDOU", "QZSS", "NAVIC"]
FACTORY_MASK = 0x5F
TICKS = (cm.SAVED_MARK, cm.SENT_MARK)


def main():
    row = Row(
        "OCT-023",
        "Constellation choices",
        "Seven systems, factory value all but QZSS (0x5F); none selected: \"Constellation: select at least 1. Nothing "
        "was saved.\"; SBAS only refused (user manual); GPS only saves and reads back.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tab = next(tab for tab in cm.tabs(run.product, run.software) if tab.name == PLATFORM)
        prop = cm.property_by_key(run.product, SETTING)
        item = next(field for field in cm.shown_fields(prop) if field.has_bits)
        device_mask = int(run.values[SETTING][item.name])
        read_text, _ = run.config.select_tab(PLATFORM)
        before = cv.chip_states(run, tab, SETTING)
        log.append(f"{PLATFORM}: \"{read_text}\"; {prop.name}: device mask 0x{device_mask:02X}; chips {before}.")

        def try_only(names, label):
            missed = cv.set_chips(run, tab, SETTING, {name: name in names for name in before})
            saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
            marks = cv.mark_summary(run.config.marks())
            log.append(f"{label}: Save \"{saved}\"" + (f" after {seconds:.2f} s" if seconds is not None else "")
                       + f"; marks {marks}" + (f"; not set {missed}" if missed else "") + ".")
            return missed, saved, marks

        none_missed, none_saved, none_marks = try_only([], "Every chip off")
        reset, _ = run.config.press_and_wait(cv.RESET_TOOLTIP)
        after_reset = cv.chip_states(run, tab, SETTING)
        log.append(f"Reset: \"{reset}\"; chips {after_reset}.")

        sbas_missed, sbas_saved, sbas_marks = try_only(["SBAS"], "Only SBAS on")
        retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
        after_sbas = cv.chip_states(run, tab, SETTING)
        log.append(f"Retrieve: \"{retrieved}\"; chips {after_sbas}.")
        if sbas_saved == cm.save_message([prop]):
            log.append("Observation: AICS saved SBAS alone (workbook open point 2: the code's minSelected rule counts "
                       "every bit; the user manual says SBAS alone is refused).")

        gps_missed, gps_saved, gps_marks = try_only(["GPS"], "Only GPS on")
        retrieved_gps, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
        after_gps = cv.chip_states(run, tab, SETTING)
        log.append(f"Retrieve: \"{retrieved_gps}\"; chips {after_gps}.")
        stored = run.stored_now()
        mask = cm.shown_values(prop, stored[SETTING])[item.name] if stored.get(SETTING) else None
        log.append("Stored mask after ending AICS: " + (f"0x{int(mask):02X}" if mask is not None else "none") + ".")

        refusal = cm.select_at_least_message(prop, 1)
        factory_chips = {bit.label: bool(FACTORY_MASK >> bit.bit & 1) for bit in item.bits}
        one_tick = len(gps_marks) == 1 and sum(gps_marks.values()) == 1 and next(iter(gps_marks))[0] == "tick" \
            and next(iter(gps_marks))[1] in TICKS
        checks = {
            f"the chips are {', '.join(SYSTEMS)}": list(before) == SYSTEMS,
            f"the factory value is all but QZSS: device mask 0x{device_mask:02X} (0x{FACTORY_MASK:02X}) and the chips "
            "show it": device_mask == FACTORY_MASK and before == factory_chips,
            f"none selected: \"{refusal}{cm.NOT_SAVED}\" with one cross": (
                not none_missed and none_saved == refusal + cm.NOT_SAVED and none_marks == {("cross", refusal): 1}),
            "Reset brings the device's chips back": reset == cm.RESET_DONE and after_reset == before,
            "SBAS only is refused (user manual 11.4.5.16.4): \"... Nothing was saved.\", a cross, and Retrieve shows the "
            "chips as before": (
                not sbas_missed and (sbas_saved or "").endswith(cm.NOT_SAVED)
                and any(kind == "cross" for kind, _ in sbas_marks) and after_sbas == before),
            f"GPS only saves: \"{cm.save_message([prop])}\" with one tick": (
                not gps_missed and gps_saved == cm.save_message([prop]) and one_tick),
            "Retrieve shows only GPS on": after_gps == {name: name == "GPS" for name in before},
            "the simulator stores mask 0x01": mask is not None and int(mask) == 0x01,
        }
        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if not passed:
            failed = [name for name, ok in checks.items() if not ok]
            row.remarks = "Failed: " + "; ".join(failed)
            if len(failed) == 1 and failed[0].startswith("SBAS only"):
                row.remarks = ("Open point 2 (workbook): AICS saves SBAS alone, the user manual says it is refused. "
                               + row.remarks)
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
