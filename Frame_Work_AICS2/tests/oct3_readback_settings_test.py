"""OCT-017: Settings confirmed by reading back after 2 s (simulator).

Setup: simulator for OCT3-NS7700T at 1 Hz; AICS connects and opens Configuration.
Steps, one setting at a time (each found by the order of the marks, config_view.control_inputs):
  1. Platform tab: Constellation: flip the FLIP_CHIP chip; Save and time it; Retrieve.
  2. Output tab: GNSS RTK baud rate: choose another rate in its list; Save and time it; Retrieve.
  3. Output tab, for comparison: NMEA talker ID (an echo setting): choose the other choice; Save and time it.
  4. End AICS and read the simulator's stored Constellation and GNSS RTK baud rate.
Expected (workbook OCT-017; descriptor ack "none-readback", readbackDelayMs 2000 for both, Q-06: the device never
answers these writes, the simulator neither, so AICS waits 2 s and reads the value back, PropertyWriter):
  - each of the two Saves takes 2 s or more and at most READBACK_LIMIT, and ends with "Saved 1 of 1 settings" and one
    tick "Saved and confirmed by the device";
  - Retrieve shows the new value; the simulator stores it;
  - the echo setting confirms in under ECHO_LIMIT (so the 2 s come from the read-back).
Side effects: the simulator's Constellation, GNSS RTK baud rate and NMEA talker ID change; the simulator is stopped.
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
CONSTELLATION, RTK_BAUD, TALKER = "gnss.constellation", "baud.gnssRtk", "nmea.talkerId"
FLIP_CHIP = "GALILEO"  # GPS stays as it is, so at least one chip stays on and SBAS is never alone
READBACK_DELAY = 2.0  # s: the descriptor's readbackDelayMs
READBACK_LIMIT = 4.5  # s: the delay, the read-back and the redraw (first run 2.91 / 3.35 s)
ECHO_LIMIT = 1.8  # s: an echo Save (OCT-018 saw 0.4-0.9 s, the Output tab 1.16 s), still below the 2 s delay


def inputs_of(run, tab, key):
    inputs, _ = cv.control_inputs(run.config.items(), run.product, tab, run.software, key)
    return inputs or []


def chip_states(run, tab):
    return {item.name: item.toggled for item in inputs_of(run, tab, CONSTELLATION)
            if item.kind == "Button" and item.toggled is not None}


def combo_value(run, tab, key):
    combos = [item for item in inputs_of(run, tab, key) if item.kind == "ComboBox"]
    return (combos[0], combos[0].value) if len(combos) == 1 else (None, None)


def timed_save(run, log, what):
    saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
    marks = cv.mark_summary(run.config.marks())
    log.append(f"  {what}: Save \"{saved}\"" + (f" after {seconds:.2f} s" if seconds is not None else " (no end)")
               + f"; marks {marks or 'none'}.")
    return saved, seconds, marks


def main():
    row = Row(
        "OCT-017",
        "Settings confirmed by reading back after 2 s",
        "Saving Constellation and GNSS RTK baud rate takes about 2 s (AICS reads them back) and ends with \"Saved "
        "and confirmed by the device\"; Retrieve shows the new value.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tabs = {tab.name: tab for tab in cm.tabs(run.product, run.software)}
        tab_of = {prop.key: tab for tab in tabs.values() for prop in cm.settings_of(tab, run.product, run.software)}
        saved_one = cm.save_message([cm.property_by_key(run.product, CONSTELLATION)])
        tick = {("tick", cm.SAVED_MARK): 1}
        results = {}

        # 1. Constellation (Platform)
        platform = tab_of[CONSTELLATION]
        run.config.select_tab(platform.name)
        before = chip_states(run, platform)
        wanted = dict(before, **{FLIP_CHIP: not before.get(FLIP_CHIP)})
        log.append(f"Constellation ({platform.name}): chips {before}; {FLIP_CHIP} turned "
                   f"{'on' if wanted[FLIP_CHIP] else 'off'}.")
        chip = next((item for item in inputs_of(run, platform, CONSTELLATION) if item.name == FLIP_CHIP), None)
        if chip is None:
            raise RuntimeError(f"chip {FLIP_CHIP} not found")
        cv.toggle(chip)
        results["constellation save"] = timed_save(run, log, "Constellation")
        retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
        results["constellation shown"] = chip_states(run, platform)
        log.append(f"  Retrieve \"{retrieved}\"; chips {results['constellation shown']}.")

        # 2. GNSS RTK baud rate (Output, WHOLE DEVICE)
        output = tab_of[RTK_BAUD]
        run.config.select_tab(output.name)
        combo, rtk_before = combo_value(run, output, RTK_BAUD)
        if combo is None:
            raise RuntimeError("GNSS RTK baud rate list not found")
        rtk_new = "230400" if rtk_before != "230400" else "115200"
        chosen = cv.choose(run.window, combo, rtk_new)
        log.append(f"GNSS RTK baud rate ({output.name}): \"{rtk_before}\", \"{rtk_new}\" chosen ({chosen}).")
        results["rtk save"] = timed_save(run, log, "GNSS RTK baud rate")
        retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
        results["rtk shown"] = combo_value(run, output, RTK_BAUD)[1]
        log.append(f"  Retrieve \"{retrieved}\"; list \"{results['rtk shown']}\".")

        # 3. NMEA talker ID (echo), for comparison
        choices = [item for item in inputs_of(run, output, TALKER) if item.kind == "Button" and item.toggled is not None]
        other = next((item for item in choices if not item.toggled), None)
        if other is None:
            raise RuntimeError(f"NMEA talker ID choices not found: {[item.name for item in choices]}")
        log.append(f"NMEA talker ID (echo): {[(item.name, item.toggled) for item in choices]}; \"{other.name}\" "
                   "chosen.")
        cv.toggle(other)
        results["talker save"] = timed_save(run, log, "NMEA talker ID")

        # 4. Stored in the simulator
        stored = run.stored_now()
        mask_item = cm.shown_fields(cm.property_by_key(run.product, CONSTELLATION))[0]
        mask = cm.shown_values(cm.property_by_key(run.product, CONSTELLATION), stored[CONSTELLATION])[mask_item.name]
        stored_chips = {bit.label: bool(int(mask) >> bit.bit & 1) for bit in mask_item.bits}
        baud_item = cm.shown_fields(cm.property_by_key(run.product, RTK_BAUD))[0]
        stored_baud = cm.text_of(baud_item, cm.shown_values(cm.property_by_key(run.product, RTK_BAUD),
                                                            stored[RTK_BAUD])[baud_item.name])
        log.append(f"Stored in the simulator after AICS ended: Constellation 0x{int(mask):02X} {stored_chips}; GNSS RTK "
                   f"baud rate {stored_baud}.")

        def readback_ok(key):
            saved, seconds, marks = results[key]
            return (saved == saved_one and marks == tick and seconds is not None
                    and READBACK_DELAY <= seconds <= READBACK_LIMIT)

        talker_saved, talker_seconds, talker_marks = results["talker save"]
        checks = {
            f"Constellation: Save takes {READBACK_DELAY:.0f} to {READBACK_LIMIT:.0f} s and ends with \"{saved_one}\" "
            "and one tick \"Saved and confirmed by the device\"": readback_ok("constellation save"),
            f"Constellation: Retrieve shows {FLIP_CHIP} changed and the other chips as before; the simulator stores "
            "it": results["constellation shown"] == wanted and stored_chips == wanted,
            f"GNSS RTK baud rate: Save takes {READBACK_DELAY:.0f} to {READBACK_LIMIT:.0f} s and ends with "
            f"\"{saved_one}\" and one tick": readback_ok("rtk save"),
            f"GNSS RTK baud rate: Retrieve shows {rtk_new}; the simulator stores it": (
                results["rtk shown"] == rtk_new and stored_baud == rtk_new),
            f"an echo setting (NMEA talker ID) confirms in under {ECHO_LIMIT} s with one tick": (
                talker_saved == saved_one and talker_marks == tick and talker_seconds is not None
                and talker_seconds < ECHO_LIMIT),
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
