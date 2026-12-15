"""OCT-025: Settings that need a restart.

Setup: simulator for OCT3-NS7700T at 1 Hz (its stored settings are read directly before AICS connects); AICS connects
and opens Configuration.
Steps, each a Save of one setting on its own tab, then Retrieve:
  1. Platform: "Last known heading" (setting "Use last known heading / position") ON;
  2. Ethernet: Server port one higher;
  3. Lever arm: GNSS lever arm X changed;
  4. Output: RS232 baud 230400;
  5. Platform: "Last known position" ON.
Expected (workbook OCT-025; SettingsTab.saveSummary: a setting whose descriptor says afterWrite "restart" adds ". Restart
the device to use the new settings.", "reconnect" adds ". The port settings changed: disconnect and connect again."
instead, and that text wins when both are in one Save):
  - 1, 2 and 5 end with ". Restart the device to use the new settings." ("Saved 1 of 1 settings. Restart ...");
  - 3 is "Saved 1 of 1 settings" with no restart text;
  - 4 is "Saved 1 of 1 settings. The port settings changed: disconnect and connect again." with no restart text;
  - each with one tick, and Retrieve shows the saved value.
Not possible on OCT3-NS7700T: the workbook's "a baud change together with Use last known position" in one Save. Each
tab saves only its own settings, the baud rates are on the Output tab and "Use last known heading / position" on the
Platform tab, and no tab of this product has both a "reconnect" and a "restart" setting (the test checks that from the
descriptor and logs it), so steps 4 and 5 check the two texts separately.
Side effects: the simulator's last-known flags, server port, GNSS lever arm and RS232 baud change; it is stopped.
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
RESTART_TEXT = ". Restart the device to use the new settings."
RECONNECT_TEXT = ". The port settings changed: disconnect and connect again."
FLAGS = "lk.flags"
NEW_BAUD = "230400"


def tab_named(run, name):
    return next(tab for tab in cm.tabs(run.product, run.software) if tab.name == name)


def save_and_retrieve(run, log, label):
    saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
    marks = cv.mark_summary(run.config.marks())
    retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
    log.append(f"{label}: Save \"{saved}\"" + (f" after {seconds:.2f} s" if seconds is not None else "")
               + f"; marks {marks}; Retrieve \"{retrieved}\".")
    return saved, marks


def main():
    row = Row(
        "OCT-025",
        "Settings that need a restart",
        "Use last known heading / position and an Ethernet setting end with \". Restart the device to use the new "
        "settings.\"; a lever arm has no such text; a baud change shows the reconnect text instead.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        mixed = [tab.name for tab in cm.tabs(run.product, run.software)
                 if {"restart", "reconnect"} <= {prop.after_write
                                                for prop in cm.settings_of(tab, run.product, run.software)}]
        log.append(f"Tabs with both a \"restart\" and a \"reconnect\" setting: {mixed or 'none'} (so a baud change and "
                   "a restart setting cannot be in one Save on this product).")
        results, read_back = {}, {}

        platform = tab_named(run, "Platform settings")
        run.config.select_tab(platform.name)
        flags = cv.chip_states(run, platform, FLAGS)
        log.append(f"Platform: \"Use last known heading / position\" switches {flags}.")
        missed = cv.set_chips(run, platform, FLAGS, {"Last known heading": True})
        results["heading"] = save_and_retrieve(run, log, "1. Last known heading ON")
        read_back["heading"] = cv.chip_states(run, platform, FLAGS).get("Last known heading")

        ethernet = tab_named(run, "Ethernet settings")
        run.config.select_tab(ethernet.name)
        box = cv.setting_edits(run, ethernet, "eth.serverPort")[0]
        new_port = str(int(box.value) + 1)
        log.append(f"Ethernet: Server port {box.value} -> {new_port}.")
        cv.set_text(box, new_port)
        results["ethernet"] = save_and_retrieve(run, log, "2. Server port")
        read_back["ethernet"] = cv.setting_edits(run, ethernet, "eth.serverPort")[0].value == new_port

        lever = tab_named(run, "Lever arm settings")
        run.config.select_tab(lever.name)
        lever_item = cm.shown_fields(cm.property_by_key(run.product, "la.gnss"))[0]
        boxes = cv.setting_edits(run, lever, "la.gnss")
        x_value = 1.5 if boxes[0].value != cm.text_of(lever_item, 1.5) else 2.5
        new_x = cm.box_text(lever_item, x_value)
        log.append(f"Lever arm: GNSS lever arm boxes {[item.value for item in boxes]}; X -> {new_x}.")
        cv.set_text(boxes[0], new_x)
        results["lever"] = save_and_retrieve(run, log, "3. GNSS lever arm X")
        read_back["lever"] = cv.setting_edits(run, lever, "la.gnss")[0].value == cm.text_of(lever_item, x_value)

        output = tab_named(run, "Output settings")
        run.config.select_tab(output.name)
        baud = cv.sheet_combo(run, output, "Baud rate", "RS232")
        log.append(f"Output: RS232 baud {baud.value if baud else None} -> {NEW_BAUD}.")
        missed += [] if cv.choose_in_sheet(run, output, "Baud rate", "RS232", NEW_BAUD) else ["RS232 baud"]
        results["baud"] = save_and_retrieve(run, log, "4. RS232 baud")
        baud = cv.sheet_combo(run, output, "Baud rate", "RS232")
        read_back["baud"] = baud is not None and baud.value == NEW_BAUD

        run.config.select_tab(platform.name)
        missed += cv.set_chips(run, platform, FLAGS, {"Last known position": True})
        results["position"] = save_and_retrieve(run, log, "5. Last known position ON")
        read_back["position"] = cv.chip_states(run, platform, FLAGS).get("Last known position")
        log.append(f"Read back after each Retrieve: {read_back}.")

        one_tick = {("tick", cm.SAVED_MARK): 1}
        restart = "Saved 1 of 1 settings" + RESTART_TEXT
        checks = {
            "every value was set": not missed,
            f"1. Last known heading ON: \"{restart}\" with one tick": results["heading"] == (restart, one_tick),
            f"2. Server port: \"{restart}\" with one tick": results["ethernet"] == (restart, one_tick),
            "3. GNSS lever arm: \"Saved 1 of 1 settings\" with one tick and no restart text": (
                results["lever"] == ("Saved 1 of 1 settings", one_tick)),
            f"4. RS232 baud: \"Saved 1 of 1 settings{RECONNECT_TEXT}\" with one tick and no restart text": (
                results["baud"] == ("Saved 1 of 1 settings" + RECONNECT_TEXT, one_tick)),
            f"5. Last known position ON: \"{restart}\" with one tick": results["position"] == (restart, one_tick),
            "Retrieve shows each saved value": all(read_back.values()),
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
