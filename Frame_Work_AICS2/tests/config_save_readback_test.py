"""GEN-054: Save a changed setting and read it back (simulator part).

Setup: simulator for OCT3-NS7700T at 1 Hz (its stored settings are read directly before AICS connects); AICS connects
and opens Configuration.
Steps (workbook GEN-054, and its automation note "repeat for one setting of each editor type"), one setting at a time:
change it, Save, Retrieve:
  - text box: Platform, GNSS speed threshold (the workbook's example) to a new value within its range;
  - switch: Platform, ZUPT turned the other way;
  - list: Output, RS422 CH1 baud rate to another entry (a port-sheet list);
  - segmented buttons: Output, NMEA talker ID to the other choice;
then Disconnect, Connect, open Configuration again and read the four settings; end AICS and read the simulator's
stored settings.
Expected: each Save "Saved 1 of 1 settings" (the baud adds ". The port settings changed: disconnect and connect
again.") with one tick "Saved and confirmed by the device" on that setting only; Retrieve shows the new value; after
the reconnect Configuration shows the four new values; the simulator stores them.
Not checked: the progress message "Saving 1 setting..." (an echo Save ends in 0.5-1.3 s, too short to read every
time; press_and_wait waits it out). Not run here: the hardware run (log the value before) needs a device; the workbook
row stays "No" until it runs on hardware.
Side effects: the four settings change on the simulator; the simulator is stopped.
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
from Frame_Work_AICS2.helpers.connection import connect, disconnect
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.views import open_view

PRODUCT = "OCT3-NS7700T"
PLATFORM, OUTPUT = "Platform settings", "Output settings"
SETTINGS = [  # (editor type, tab, key)
    ("text box", PLATFORM, "gnss.speedThreshold"),
    ("switch", PLATFORM, "zupt.enable"),
    ("list", OUTPUT, "baud.rs422ch1"),
    ("segmented buttons", OUTPUT, "nmea.talkerId"),
]
LIST_PORT = "RS422CH1"
SPEED_STEP = 0.5  # m/s added to the GNSS speed threshold


def tab_named(run, name):
    return next(tab for tab in cm.tabs(run.product, run.software) if tab.name == name)


def shown(run, kind, tab, key):
    """What the setting's input shows: box text, switch state, list text, chosen segment."""
    if kind == "text box":
        boxes = cv.setting_edits(run, tab, key)
        return boxes[0].value if boxes else None
    if kind == "list":
        combo = cv.sheet_combo(run, tab, "Baud rate", LIST_PORT)
        return combo.value if combo else None
    states = cv.chip_states(run, tab, key)
    if kind == "switch":
        return next(iter(states.values())) if len(states) == 1 else None
    return next((name for name, on in states.items() if on), None)


def change(run, kind, tab, key, item, current):
    """Change the input; return the new shown value (or None if it could not be set)."""
    if kind == "text box":
        value = float(cm.stored_value(item, float(current) + SPEED_STEP))
        cv.set_text(cv.setting_edits(run, tab, key)[0], cm.box_text(item, value))
        return cm.text_of(item, value)
    if kind == "list":
        new = next(option.label for option in item.options if option.label != current)
        return new if cv.choose_in_sheet(run, tab, "Baud rate", LIST_PORT, new) else None
    found = cv.chip_inputs(run, tab, key)
    if kind == "switch":
        cv.toggle(next(iter(found.values())))
        return not current
    new = next(name for name in found if name != current)
    cv.toggle(found[new])
    return new


def main():
    row = Row(
        "GEN-054",
        "Save a changed setting and read it back (simulator part)",
        "A text box, a switch, a list and segmented buttons each save alone (\"Saved 1 of 1 settings\", one tick on "
        "that setting only) and read back after Retrieve and after a reconnect.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        log.append("Not run: the hardware part needs a device.")
        results = {}
        for kind, tab_name, key in SETTINGS:
            tab = tab_named(run, tab_name)
            prop = cm.property_by_key(run.product, key)
            item = cm.shown_fields(prop)[0]
            run.config.select_tab(tab_name)
            current = shown(run, kind, tab, key)
            new = change(run, kind, tab, key, item, current)
            saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
            marks = cv.mark_summary(run.config.marks())
            retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
            read_back = shown(run, kind, tab, key)
            results[key] = {"kind": kind, "prop": prop, "item": item, "new": new, "saved": saved, "marks": marks,
                            "read_back": read_back}
            log.append(f"{kind} ({tab_name}, {prop.name}): {current!r} -> {new!r}; Save \"{saved}\""
                       + (f" after {seconds:.2f} s" if seconds is not None else "") + f"; marks {marks}; Retrieve "
                       f"\"{retrieved}\" shows {read_back!r}.")

        disconnected, _ = disconnect(run.window)
        connected, _ = connect(run.window, PRODUCT)
        opened = open_view(run.window, cv.VIEW)
        run.config = cv.ConfigWindow(run.window)
        log.append(f"Disconnect {disconnected if disconnected is None else round(disconnected, 2)} s, Connect "
                   f"{connected if connected is None else round(connected, 2)} s, Configuration "
                   f"{'open' if opened is not None else 'not open'}.")
        after_reconnect = {}
        for kind, tab_name, key in SETTINGS:
            run.config.select_tab(tab_name)
            after_reconnect[key] = shown(run, kind, tab_named(run, tab_name), key)
        log.append(f"After the reconnect: {after_reconnect}.")
        stored = run.stored_now()
        wrong_stored = []
        for key, result in results.items():
            value = cm.shown_values(result["prop"], stored[key])[result["item"].name] if stored.get(key) else None
            if result["kind"] == "text box":
                ok = value is not None and cm.text_of(result["item"], value) == result["new"]
            elif result["kind"] == "switch":
                ok = (value == cm.switch_on_raw(result["item"])) == result["new"]
            else:
                ok = value is not None and cm.option_text(result["item"], value, unit="") == result["new"]
            if not ok:
                wrong_stored.append(f"{key} {value}")
        log.append(f"Stored after ending AICS: wrong {wrong_stored or 'none'}.")

        checks = {}
        for key, result in results.items():
            wanted = cm.save_message([result["prop"]])
            checks[f"{result['kind']} ({result['prop'].name}): \"{wanted}\" with one tick on that setting only"] = (
                result["new"] is not None and result["saved"] == wanted
                and result["marks"] == {("tick", cm.SAVED_MARK): 1})
            checks[f"{result['kind']} ({result['prop'].name}): Retrieve shows the new value"] = (
                result["read_back"] == result["new"])
        checks["after Disconnect, Connect and Configuration again, the four new values are shown"] = (
            opened is not None and all(after_reconnect[key] == result["new"] for key, result in results.items()))
        checks["the simulator stores the four new values"] = not wrong_stored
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
