"""OCT-018: Number limits of OCT3-NS7700T settings (simulator).

Setup: simulator for OCT3-NS7700T at 1 Hz; AICS connects and opens Configuration.
Steps: for each setting of WORKBOOK (found by the descriptor's number box and its tooltip "<label>: <min> to <max>
<unit>"): type its minimum and Save, Retrieve; its maximum, Save, Retrieve; one step below the minimum, Save, Retrieve;
one step above the maximum, Save, Retrieve (config_view.try_limit, as GEN-056). A hexadecimal box is typed in
hexadecimal ("FF" for 255, "1FFFFFFF" for 536870911); below a minimum of 0 it cannot be typed, so that step is left out
and logged.
Expected (workbook OCT-018; the limits written out here, not taken from the descriptor):
  - Reference system heading -180 to 360 deg; GNSS offset and Output offset X / Y / Z -100 to 100 m; Barometric
    pressure offset -1000 to 1000 Pa; Odometer scaling -50000 to 50000 m/pulse; Server port and INS TCP server port 1
    to 65535 (whole numbers); J1939 source address 0 to 255 (hexadecimal 00 to FF); Speed identifier and Gear
    identifier 0 to 536870911 (hexadecimal 0 to 1FFFFFFF);
  - each box's tooltip gives those limits and unit;
  - the minimum and the maximum save ("Saved 1 of 1 settings", one tick "Saved and confirmed by the device") and
    Retrieve shows them;
  - just outside is refused with "... must be between <min> and <max> <unit>. Nothing was saved." and Retrieve shows
    the device's value unchanged.
The name the messages give the setting is OCT-019's case: here only the limits and unit of the text are checked.
Side effects: the simulator's settings change (each box ends at its maximum); the simulator is stopped.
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
# (setting as the workbook names it, descriptor key, element of a list field or None, min, max, unit)
WORKBOOK = [
    ("Reference system heading", "mag.refHeading", None, -180, 360, "deg"),
    ("GNSS offset X", "la.gnss", 0, -100, 100, "m"),
    ("GNSS offset Y", "la.gnss", 1, -100, 100, "m"),
    ("GNSS offset Z", "la.gnss", 2, -100, 100, "m"),
    ("Output offset X", "la.output", 0, -100, 100, "m"),
    ("Output offset Y", "la.output", 1, -100, 100, "m"),
    ("Output offset Z", "la.output", 2, -100, 100, "m"),
    ("Barometric pressure offset", "baro.offset", None, -1000, 1000, "Pa"),
    ("Odometer scaling", "odo.scaling", None, -50000, 50000, "m/pulse"),
    ("Server port", "eth.serverPort", None, 1, 65535, ""),
    ("INS TCP server port", "eth.insPort", None, 1, 65535, ""),
    ("J1939 source address", "can.j1939Sa", None, 0, 255, ""),
    ("Speed identifier", "can.speedId", None, 0, 536870911, ""),
    ("Gear identifier", "can.gearId", None, 0, 536870911, ""),
]


def limits_text(low, high, unit):
    return f"{low} to {high}" + (f" {unit}" if unit else "")


def refusal_end(low, high, unit):
    return f"must be between {low} and {high}" + (f" {unit}" if unit else "") + cm.NOT_SAVED


def main():
    row = Row(
        "OCT-018",
        "Number limits of OCT3-NS7700T settings",
        "Limits accepted, just outside refused with \"... must be between <min> and <max> <unit>. Nothing was "
        "saved.\": Reference system heading -180..360 deg, lever arms -100..100 m, baro offset -1000..1000 Pa, odometer "
        "-50000..50000 m/pulse, ports 1..65535, J1939 SA 0..FF, CAN ids 0..1FFFFFFF.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        boxes = {}
        for tab in cm.tabs(run.product, run.software):
            for prop, item, element, tooltip, number in cm.number_boxes(run.product, tab, run.software)[0]:
                boxes[(prop.key, element)] = (tab, prop, item, tooltip, number)
        problems = {"found": [], "limits": [], "save": [], "inside read back": [], "refuse": [], "refusal text": [],
                    "outside read back": []}
        left_out, shown_tab = [], None
        for name, key, element, low, high, unit in WORKBOOK:
            if (key, element) not in boxes:
                problems["found"].append(f"{name}: no number box in the descriptor ({key})")
                continue
            tab, prop, item, tooltip, number = boxes[(key, element)]
            if shown_tab != tab.name:
                read_text, _ = run.config.select_tab(tab.name)
                read_message = cm.read_message(sum(p.readable for p in cm.settings_of(tab, run.product,
                                                                                      run.software)))
                shown_tab = tab.name
            box = cv.box_with_tooltip(run, tooltip, number)
            if box is None:
                problems["found"].append(f"{name}: no box with the tooltip \"{tooltip}\" #{number + 1}")
                continue
            if not tooltip.strip().endswith(limits_text(low, high, unit)):
                problems["limits"].append(f"{name}: tooltip \"{tooltip}\", workbook {limits_text(low, high, unit)}")
            device = run.values[prop.key][item.name]
            device = device[element] if element is not None else device
            step = cm.step_of(item)
            log.append(f"{name} ({tab.name}, tooltip \"{tooltip}\", device {cm.text_of(item, device)}, step "
                       f"{cm.typed_text(step)}):")
            for value in (low, high, low - step, high + step):
                if cm.box_text(item, value) is None:
                    left_out.append(f"{name} {cm.typed_text(value)}")
                    log.append(f"    {cm.typed_text(value)}: cannot be typed in a hexadecimal box; left out.")
                    continue
                found, device, line, (saved, _) = cv.try_limit(run, prop, item, tooltip, number, value, device,
                                                               read_message)
                log.append(line)
                for check, text in found.items():
                    problems[check].append(f"{name}: {text}")
                if not low <= value <= high and not (saved or "").endswith(refusal_end(low, high, unit)):
                    problems["refusal text"].append(f"{name} {cm.typed_text(value)}: \"{saved}\", expected the end "
                                                    f"\"{refusal_end(low, high, unit)}\"")
        for check, found in problems.items():
            if found:
                log.append(f"Not as expected ({check}):\n  " + "\n  ".join(found))
        if left_out:
            log.append(f"Left out (below 0 in a hexadecimal box): {', '.join(left_out)}.")
        checks = {
            f"every setting of the workbook has its number box ({len(WORKBOOK)})": not problems["found"],
            "each box's tooltip gives the workbook's limits and unit": not problems["limits"],
            "the minimum and the maximum save (\"Saved 1 of 1 settings\", one tick) and Retrieve shows them": (
                not problems["save"] and not problems["inside read back"]),
            "just outside is refused (\". Nothing was saved.\", one cross) and Retrieve shows the device's value "
            "unchanged": not problems["refuse"] and not problems["outside read back"],
            "the refusal says \"must be between <min> and <max> <unit>\" with the workbook's limits": (
                not problems["refusal text"]),
        }
        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if not passed:
            row.remarks = "Failed: " + "; ".join(f"{check} ({len(found)})" for check, found in problems.items()
                                                 if found)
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
