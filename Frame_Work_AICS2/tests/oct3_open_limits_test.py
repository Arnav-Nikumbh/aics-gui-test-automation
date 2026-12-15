"""OCT-020: Settings with one limit or none (simulator).

Setup: simulator for OCT3-NS7700T at 1 Hz; AICS connects and opens Configuration.
Steps (each box found by the order of the marks, config_view.setting_edits: these boxes have no tooltip, which needs
both limits): type the value, Save, read the message and marks, Retrieve and read the box:
  - GNSS speed threshold and ZUPT disable speed (Platform; minimum 0, no maximum): -0.01, then 1000;
  - Dual antenna heading offset (Platform), Speed offset and Speed scaling (CAN; no limits): -1000, then 1000.
Expected (workbook OCT-020):
  - negative speeds are refused: "... must be between 0 and ... m/s. Nothing was saved." and one cross; Retrieve shows
    the device's value unchanged;
  - 1000 is accepted (no maximum in the descriptor): "Saved 1 of 1 settings" (with the setting's restart note, if
    any) and one tick; Retrieve shows 1000 at the box's decimals;
  - the three settings without limits accept -1000 and 1000 the same way.
The refusal text prints "-" for the missing maximum ("between 0 and - m/s"); the workbook asks whether a maximum
should exist (a 1000 m/s ZUPT speed is meaningless): logged as an observation, not checked.
Side effects: the simulator's settings change (each ends at 1000); the simulator is stopped.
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
SPEEDS = [("GNSS speed threshold", "gnss.speedThreshold"), ("ZUPT disable speed", "zupt.disableSpeed")]
OPEN = [("Dual antenna heading offset", "dualAnt.headingOffset"), ("Speed offset", "can.speedOffset"),
        ("Speed scaling", "can.speedScaling")]
NEGATIVE_SPEED, BIG, NEGATIVE = "-0.01", "1000", "-1000"


def attempt(run, tab, key, text, device, read_message, log, name):
    """Type, Save, Retrieve; return (refused?, saved as expected?, read back text, device value after)."""
    prop = cm.property_by_key(run.product, key)
    item = cm.shown_fields(prop)[0]
    run.config.select_tab(tab.name)
    edits = cv.setting_edits(run, tab, key)
    if not edits:
        log.append(f"  {name}: box not found.")
        return None, False, None, device
    cv.set_text(edits[0], text)
    saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
    marks = cv.mark_summary(run.config.marks())
    value = float(text)
    inside = (item.min is None or value >= item.min) and (item.max is None or value <= item.max)
    if inside:
        stored = cm.stored_value(item, value)
        wanted = cm.NOTHING_CHANGED if stored == device else cm.save_message([prop])
        wanted_marks = {} if stored == device else {("tick", cm.SAVED_MARK): 1}
        ok = saved == wanted and marks == wanted_marks and seconds is not None
        device = stored
    else:
        refusal = cm.out_of_range_message(item)
        wanted, wanted_marks = refusal + cm.NOT_SAVED, {("cross", refusal): 1}
        ok = saved == wanted and marks == wanted_marks
    retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
    edits = cv.setting_edits(run, tab, key)
    shown = edits[0].value if edits else None
    read_ok = retrieved == read_message and shown == cm.text_of(item, device)
    log.append(f"  {name} (label \"{item.label}\", limits {cm.limit_text(item.min)} / {cm.limit_text(item.max)} "
               f"{item.unit}): \"{text}\": Save \"{saved}\", marks {marks or 'none'} (expected \"{wanted}\", "
               f"{wanted_marks or 'none'}); Retrieve \"{retrieved}\", box \"{shown}\" (expected "
               f"\"{cm.text_of(item, device)}\")" + ("" if ok and read_ok else "  <-- differs") + ".")
    return not inside, ok and read_ok, saved, device


def main():
    row = Row(
        "OCT-020",
        "Settings with one limit or none",
        "Negative speeds refused (minimum 0); 1000 accepted (no maximum); Dual antenna heading offset, CAN Speed offset "
        "and Speed scaling accept -1000 and 1000.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tabs = {}
        for tab in cm.tabs(run.product, run.software):
            for prop in cm.settings_of(tab, run.product, run.software):
                tabs[prop.key] = tab
        read_messages = {name: cm.read_message(sum(p.readable for p in cm.settings_of(tab, run.product,
                                                                                       run.software)))
                         for name, tab in {tab.name: tab for tab in tabs.values()}.items()}
        results, refusal_texts = {}, []
        for name, key in SPEEDS + OPEN:
            tab = tabs[key]
            item = cm.shown_fields(cm.property_by_key(run.product, key))[0]
            device = run.values[key][item.name]
            log.append(f"{name} ({tab.name}, device {cm.text_of(item, device)}):")
            texts = (NEGATIVE_SPEED, BIG) if (name, key) in SPEEDS else (NEGATIVE, BIG)
            for text in texts:
                refused, ok, saved, device = attempt(run, tab, key, text, device, read_messages[tab.name], log, name)
                results[(name, text)] = (refused, ok)
                if refused:
                    refusal_texts.append(saved)
        if any(" and - " in (text or "") for text in refusal_texts):
            log.append("Observation (workbook OCT-020 question): the refusal prints \"-\" for the missing maximum: "
                       + "; ".join(f"\"{text}\"" for text in refusal_texts) + ".")
        checks = {
            f"{name}: {NEGATIVE_SPEED} refused (minimum 0) with \"... must be between 0 and ...\", one cross, the "
            "device's value unchanged": results.get((name, NEGATIVE_SPEED)) == (True, True) for name, _ in SPEEDS}
        checks.update({
            f"{name}: {BIG} accepted (no maximum), Retrieve shows it": results.get((name, BIG)) == (False, True)
            for name, _ in SPEEDS})
        checks.update({
            f"{name}: {NEGATIVE} and {BIG} accepted (no limits), Retrieve shows each": (
                results.get((name, NEGATIVE)) == (False, True) and results.get((name, BIG)) == (False, True))
            for name, _ in OPEN})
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
