"""GEN-071: Distance Calculator - Start, Stop, Continue against the WGS-84 distance (simulator).

Setup: simulator for PRODUCT (OCT3-NS7700T) at 1 Hz (it flies a circle of about 2 km radius at 60 m/s from Pune, so
the distance from the starting point grows for well over a minute); AICS connects and opens Distance Calculator.
Steps: read the idle view; "Use current position"; Start; read for MEASURE_TIME s; Stop; read for FROZEN_TIME s; type
other numbers into the start point; Continue; read for RESUME_TIME s; Stop.
Expected (workbook GEN-071; DistanceCalculatorView, DistanceText, GeodesicDistance):
  - idle: Start enabled, Stop and Continue disabled, the plate shows "-" and no unit, no message;
  - "Use current position" puts the CURRENT POSITION values (8 decimals) into the start point inputs;
  - Start: message "Measuring"; inputs, "Use current position" and Start disabled; Stop enabled, Continue disabled;
  - while measuring, every sample (a read whose plate and current position agree with the next read) shows the
    distance from the start point to the shown current position on the WGS-84 ellipsoid (Vincenty, written again in
    Python) as DistanceText does: cm below 1 m, m below 1 km, else km, 2 decimals (within TOLERANCE of the shown
    unit: the current position is shown with 8 decimals); the distance grows (last sample above the first);
  - Stop: message "Stopped"; the plate keeps its value for FROZEN_TIME s while the current position moves on; inputs,
    "Use current position" and Start enabled; Stop disabled; Continue enabled;
  - Continue: the start point inputs show the first start point again (8 decimals), message "Measuring", and the
    distance is again measured from that start point (same rule as above).
Side effects: none (the view changes nothing in the device); the simulator is stopped.
"""

import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers import distance_view as dv
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows

PRODUCT = "OCT3-NS7700T"
MEASURE_TIME = 10  # s of measuring before Stop (workbook)
FROZEN_TIME = 5  # s after Stop (workbook)
RESUME_TIME = 4  # s after Continue
TOLERANCE = 0.011  # in the plate's unit: 2 decimals, plus the 8-decimal rounding of the shown position
OTHER_TEXT = "0"  # typed into the start point after Stop; Continue must put the start point back


def press(run, name):
    state = dv.read_state(run.window)
    state.button(name).wrapper().invoke()
    time.sleep(cv.SETTLE)
    return dv.read_state(run.window)


def sample(run, start, seconds):
    """[(s, plate, current, expected plate, matches)] read for ``seconds`` while measuring from ``start``."""
    found, began = [], time.monotonic()
    while time.monotonic() - began < seconds:
        state = dv.stable_state(run.window)
        if len(state.current) == 2 and state.plate[0] not in (dv.NO_DISTANCE, ""):
            metres = dv.geodesic_metres(start[0], start[1], float(state.current[0]), float(state.current[1]))
            expected = dv.distance_text(metres)
            shown = dv.plate_metres(state.plate)
            matches = expected[1] == state.plate[1] and shown is not None and abs(
                float(state.plate[0]) - float(expected[0])) <= TOLERANCE
            if not found or found[-1][2] != state.current:
                found.append((round(time.monotonic() - began, 2), state.plate, state.current, expected, matches))
        time.sleep(0.2)
    return found


def describe(samples):
    return "\n".join(f"  {at:5.2f} s: plate {plate[0]} {plate[1]}, current {current}, expected {expected[0]} "
                     f"{expected[1]}{'' if ok else '  <-- differs'}" for at, plate, current, expected, ok in samples)


def main():
    row = Row(
        "GEN-071",
        "Distance Calculator: Start, Stop, Continue",
        "Idle: Start enabled, Stop and Continue disabled; measuring: \"Measuring\", DISTANCE grows and matches the "
        "WGS-84 distance from the start point to the current position (cm / m / km, 2 decimals); Stop shows "
        "\"Stopped\" and freezes it; Continue resumes from the same start point.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log, view=dv.VIEW)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or the view did not open.", "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        idle = dv.read_state(run.window)
        log.append(f"Idle: plate {idle.plate}, buttons {idle.buttons}, message \"{idle.message}\", start point "
                   f"tooltips {[edit.help for edit in idle.edits()]}.")

        # The card moves on once a second: read it right before and right after the click (one read each).
        state = dv.read_state(run.window)
        before = state.current
        state.button(dv.USE_POSITION).wrapper().invoke()
        used = dv.read_state(run.window)
        after = used.current
        log.append(f"Use current position: inputs {used.inputs}; current position right before {before}, right "
                   f"after {after}.")
        start = (float(used.inputs[0]), float(used.inputs[1]))

        measuring = press(run, dv.START)
        log.append(f"Start: message \"{measuring.message}\", buttons {measuring.buttons}, inputs enabled "
                   f"{measuring.inputs_enabled}.")
        measured = sample(run, start, MEASURE_TIME)
        log.append(f"Measuring for {MEASURE_TIME} s from {start}:\n{describe(measured)}")

        stopped = press(run, dv.STOP)
        frozen_reads, began = [], time.monotonic()
        while time.monotonic() - began < FROZEN_TIME:
            state = dv.stable_state(run.window)
            frozen_reads.append((state.plate, state.current))
            time.sleep(0.5)
        plates = {plate for plate, _ in frozen_reads}
        positions = {current for _, current in frozen_reads}
        log.append(f"Stop: message \"{stopped.message}\", buttons {stopped.buttons}, inputs enabled "
                   f"{stopped.inputs_enabled}; for {FROZEN_TIME} s the plate showed {sorted(plates)} while the "
                   f"current position took {len(positions)} values.")

        for edit in dv.read_state(run.window).edits():
            cv.set_text(edit, OTHER_TEXT)
        resumed = press(run, dv.CONTINUE)
        log.append(f"Typed \"{OTHER_TEXT}\" into the start point; Continue: inputs {resumed.inputs}, message "
                   f"\"{resumed.message}\", buttons {resumed.buttons}.")
        again = sample(run, start, RESUME_TIME)
        log.append(f"Measuring again for {RESUME_TIME} s:\n{describe(again)}")
        press(run, dv.STOP)

        metres = [dv.plate_metres(plate) for _, plate, _, _, _ in measured]
        checks = {
            "idle: Start enabled, Stop and Continue disabled, plate \"-\" without unit, no message": (
                idle.buttons == {dv.USE_POSITION: True, dv.START: True, dv.STOP: False, dv.CONTINUE: False}
                and idle.plate == (dv.NO_DISTANCE, "") and idle.message == ""),
            "the start point inputs have the tooltips \"<name> of the start point: -<limit> to <limit> degrees\"": (
                sorted(edit.help for edit in idle.edits()) == sorted([dv.LATITUDE_TOOLTIP, dv.LONGITUDE_TOOLTIP])),
            "\"Use current position\" puts the shown current position into the start point": (
                used.inputs in (before, after)),
            f"Start: \"{dv.MEASURING}\"; inputs, Use current position and Start disabled; Stop enabled; Continue "
            "disabled": (
                measuring.message == dv.MEASURING and not measuring.inputs_enabled and measuring.buttons == {
                    dv.USE_POSITION: False, dv.START: False, dv.STOP: True, dv.CONTINUE: False}),
            f"while measuring, at least {MEASURE_TIME // 2} positions read and every plate = the WGS-84 distance "
            "from the start point to the shown position (unit and 2 decimals)": (
                len(measured) >= MEASURE_TIME // 2 and all(ok for *_, ok in measured)),
            "the distance grows while measuring (the last sample above the first)": (
                len(metres) >= 2 and None not in metres and metres[-1] > metres[0]),
            f"Stop: \"{dv.STOPPED}\"; inputs, Use current position and Start enabled; Stop disabled; Continue "
            "enabled": (
                stopped.message == dv.STOPPED and stopped.inputs_enabled and stopped.buttons == {
                    dv.USE_POSITION: True, dv.START: True, dv.STOP: False, dv.CONTINUE: True}),
            f"after Stop the plate keeps one value for {FROZEN_TIME} s while the current position moves": (
                len(plates) == 1 and len(positions) >= 2),
            "Continue puts the first start point back into the inputs and shows \"Measuring\"": (
                resumed.inputs == used.inputs and resumed.message == dv.MEASURING
                and resumed.buttons.get(dv.STOP) is True and resumed.buttons.get(dv.CONTINUE) is False),
            "after Continue the plate is again the distance from the first start point": (
                len(again) >= 2 and all(ok for *_, ok in again)),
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
