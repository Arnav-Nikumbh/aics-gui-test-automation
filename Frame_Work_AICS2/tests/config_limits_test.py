"""GEN-056: Number limits: inside accepted, outside refused.

Setup: simulator for PRODUCT (OCT3-NS7700T, the major product) at 1 Hz; AICS connects and opens Configuration.
Steps: for every tab with number boxes (text boxes with both limits, found by their tooltip "<label>: <min> to <max>
<unit>"; boxes with the same tooltip told apart by their order) and every box in it: type its minimum and Save, then
Retrieve; type its maximum and Save, then Retrieve; type one step below the minimum and Save, then Retrieve; type one
step above the maximum and Save, then Retrieve. One step is 1 for a whole-number box, else one unit of the shown
decimals (config_model.step_of). A hexadecimal box is typed in hexadecimal (AICS reads it so); below a minimum of 0
it cannot be typed, so that step is left out and logged.
Expected (workbook GEN-056; SettingText.parse, ValueCodec.validate, SettingsTab.save):
  - every number box the descriptor gives a tab is found by its tooltip;
  - the minimum and the maximum save: "Saved 1 of 1 settings" (with the restart / reconnect note the setting has) and
    one tick "Saved and confirmed by the device"; Retrieve then shows that value in the box;
  - one step outside is refused: the tab message "<label> must be between <min> and <max> <unit>. Nothing was saved."
    and one cross on the setting with the tooltip "<label> must be between <min> and <max> <unit>";
  - after a refused value, Retrieve shows "Read <n> settings" and the device's value unchanged (the maximum just
    saved).
Side effects: the simulator's stored settings change (each box ends at its maximum); the simulator is stopped.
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


def box_of(run, tooltip, number):
    found = cv.edits_with_tooltip(run.config.items(), tooltip)
    return found[number] if number < len(found) else None


def try_value(run, prop, item, tooltip, number, value, device, read_message):
    """Type ``value`` into the box, Save and Retrieve. Return (problems by check, new device value, log line)."""
    text = cm.box_text(item, value)
    box = box_of(run, tooltip, number)
    if box is None:
        return {"found": f"no box \"{tooltip}\" #{number + 1}"}, device, ""
    cv.set_text(box, text)
    saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
    marks = cv.mark_summary(run.config.marks())
    inside = item.min <= value <= item.max
    problems = {}
    if inside:
        stored = cm.stored_value(item, value)
        if stored == device:
            wanted, wanted_marks = cm.NOTHING_CHANGED, {}
        else:
            wanted, wanted_marks = cm.save_message([prop]), {("tick", cm.SAVED_MARK): 1}
        if saved != wanted or marks != wanted_marks or seconds is None:
            problems["save"] = f"\"{text}\": \"{saved}\", marks {marks}; expected \"{wanted}\", {wanted_marks}"
        device = stored
    else:
        refusal = cm.out_of_range_message(item)
        if saved != refusal + cm.NOT_SAVED or marks != {("cross", refusal): 1}:
            problems["refuse"] = (f"\"{text}\": \"{saved}\", marks {marks}; expected \"{refusal}{cm.NOT_SAVED}\" "
                                  f"and one cross")
    retrieved, retrieve_seconds = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
    box = box_of(run, tooltip, number)
    shown = box.value if box is not None else None
    wanted_text = cm.text_of(item, device)
    if retrieved != read_message or shown != wanted_text or retrieve_seconds is None:
        problems["inside read back" if inside else "outside read back"] = (
            f"after \"{text}\": Retrieve \"{retrieved}\", box \"{shown}\"; expected \"{read_message}\", "
            f"\"{wanted_text}\"")
    line = (f"    \"{text}\": Save \"{saved}\"" + (f" ({seconds:.2f} s)" if seconds is not None else "")
            + f", marks {marks or 'none'}; Retrieve \"{retrieved}\", box \"{shown}\".")
    return problems, device, line


def main():
    row = Row(
        "GEN-056",
        "Number limits: inside accepted, outside refused",
        "For every number box: its minimum and maximum save; one step below and above are refused with a cross "
        "\"<label> must be between <min> and <max> <unit>\" and \"<that text>. Nothing was saved.\"; Retrieve shows "
        "the device value unchanged.",
    )
    run, log, fatal_error, checks = None, [], None, {}
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        problems = {"found": [], "save": [], "inside read back": [], "refuse": [], "outside read back": []}
        boxes_tried, tabs_with_boxes, left_out = 0, [], []
        for tab in cm.tabs(run.product, run.software):
            boxes, unlimited = cm.number_boxes(run.product, tab, run.software)
            if unlimited:
                log.append(f"{tab.name}: number boxes without both limits (no tooltip, nothing to check here): "
                           + ", ".join(f"{prop.name} ({item.label})" for prop, item in unlimited) + ".")
            if not boxes:
                continue
            tabs_with_boxes.append(tab.name)
            read_text, _ = run.config.select_tab(tab.name)
            read_message = cm.read_message(sum(prop.readable for prop in cm.settings_of(tab, run.product,
                                                                                        run.software)))
            wanted = {}
            for _, _, _, tooltip, _ in boxes:
                wanted[tooltip] = wanted.get(tooltip, 0) + 1
            shown = {tooltip: len(cv.edits_with_tooltip(run.config.items(), tooltip)) for tooltip in wanted}
            log.append(f"{tab.name}: \"{read_text}\"; {len(boxes)} number boxes: "
                       + ", ".join(f"\"{tooltip}\" x{count}" for tooltip, count in shown.items()) + ".")
            for tooltip, count in wanted.items():
                if shown[tooltip] != count:
                    problems["found"].append(f"{tab.name}: {shown[tooltip]} boxes \"{tooltip}\", expected {count}")
            for prop, item, element, tooltip, number in boxes:
                if box_of(run, tooltip, number) is None:
                    continue
                boxes_tried += 1
                device = run.values[prop.key][item.name]
                device = device[element] if element is not None else device
                step = cm.step_of(item)
                log.append(f"  {prop.name}, \"{tooltip}\" #{number + 1}"
                           + (f" (element {element + 1})" if element is not None else "")
                           + f" (device {cm.text_of(item, device)}, step {cm.typed_text(step)}):")
                for value in (item.min, item.max, item.min - step, item.max + step):
                    if cm.box_text(item, value) is None:
                        left_out.append(f"{prop.name} {cm.typed_text(value)}")
                        log.append(f"    {cm.typed_text(value)}: cannot be typed in a hexadecimal box; left out.")
                        continue
                    found, device, line = try_value(run, prop, item, tooltip, number, value, device, read_message)
                    log.append(line)
                    for check, text in found.items():
                        problems[check].append(f"{prop.name} ({tooltip.strip()}) {text}")
        for check, items in problems.items():
            if items:
                log.append(f"Not as expected ({check}):\n  " + "\n  ".join(items))
        if left_out:
            log.append(f"Left out (below 0 in a hexadecimal box): {', '.join(left_out)}.")
        checks = {
            f"every number box the descriptor gives a tab is found by its tooltip ({boxes_tried} boxes on "
            f"{', '.join(tabs_with_boxes)})": boxes_tried > 0 and not problems["found"],
            "the minimum and the maximum save (\"Saved 1 of 1 settings\", one tick)": not problems["save"],
            "after saving the minimum or maximum, Retrieve shows it": not problems["inside read back"],
            "one step outside is refused with \"<label> must be between <min> and <max> <unit>. Nothing was saved.\" "
            "and one cross with that text": not problems["refuse"],
            "after a refused value, Retrieve shows \"Read <n> settings\" and the device's value unchanged": (
                not problems["outside read back"]),
        }
        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if not passed:
            row.remarks = "Failed: " + "; ".join(
                f"{check} ({len(items)})" for check, items in problems.items() if items)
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
