"""GEN-072: Distance Calculator - an invalid start point does not start measuring (simulator).

Setup: simulator for PRODUCT (OCT3-NS7700T) at 1 Hz; AICS connects and opens Distance Calculator.
Steps: for each case type the start point and press Start: latitude empty, latitude "abc", latitude 90.0001,
longitude -180.0001 (with a valid latitude); then the limits themselves (latitude 90, longitude -180), Start, Stop.
Expected (workbook GEN-072; DistanceCalculatorView.readCoordinate; fixes v1 defect TC-122, which had no range check):
  - empty and "abc": "Latitude: enter a number"; 90.0001: "Latitude must be -90 to 90"; -180.0001: "Longitude must
    be -180 to 180";
  - each time measuring does not start: Start still enabled, Stop and Continue disabled, the inputs enabled, the
    plate still "-";
  - the limits are accepted: Start shows "Measuring" with a distance on the plate, then Stop.
Side effects: none; the simulator is stopped.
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
from Frame_Work_AICS2.helpers.ui_find import wait_until

PRODUCT = "OCT3-NS7700T"
VALID_LATITUDE, VALID_LONGITUDE = "18.5204", "73.8567"
CASES = [  # (latitude, longitude, message)
    ("", VALID_LONGITUDE, "Latitude: enter a number"),
    ("abc", VALID_LONGITUDE, "Latitude: enter a number"),
    ("90.0001", VALID_LONGITUDE, "Latitude must be -90 to 90"),
    (VALID_LATITUDE, "-180.0001", "Longitude must be -180 to 180"),
]
LIMITS = ("90", "-180")
PLATE_TIMEOUT = 3  # s: a distance on the plate after Start (the view refreshes every screen frame)
IDLE_BUTTONS = {dv.USE_POSITION: True, dv.START: True, dv.STOP: False, dv.CONTINUE: False}


def type_and_start(run, latitude, longitude):
    state = dv.read_state(run.window)
    edits = {edit.help: edit for edit in state.edits()}
    cv.set_text(edits[dv.LATITUDE_TOOLTIP], latitude)
    cv.set_text(edits[dv.LONGITUDE_TOOLTIP], longitude)
    state.button(dv.START).wrapper().invoke()
    time.sleep(cv.SETTLE)
    return dv.read_state(run.window)


def main():
    row = Row(
        "GEN-072",
        "Distance Calculator: invalid start point",
        "\"Latitude: enter a number\", \"Latitude must be -90 to 90\", \"Longitude must be -180 to 180\"; measuring "
        "does not start.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log, view=dv.VIEW)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or the view did not open.", "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        results = []
        for latitude, longitude, message in CASES:
            state = type_and_start(run, latitude, longitude)
            ok = (state.message == message and state.buttons == IDLE_BUTTONS and state.inputs_enabled
                  and state.plate == (dv.NO_DISTANCE, ""))
            results.append(ok)
            log.append(f"Latitude \"{latitude}\", longitude \"{longitude}\": message \"{state.message}\" (expected "
                       f"\"{message}\"), buttons {state.buttons}, inputs enabled {state.inputs_enabled}, plate "
                       f"{state.plate}{'' if ok else '  <-- differs'}.")
        limits = type_and_start(run, *LIMITS)
        shown = wait_until(lambda: [s for s in [dv.read_state(run.window)] if s.plate[0] not in (dv.NO_DISTANCE, "")],
                           PLATE_TIMEOUT)
        log.append(f"Latitude {LIMITS[0]}, longitude {LIMITS[1]}: message \"{limits.message}\", buttons "
                   f"{limits.buttons}, plate {shown[0].plate if shown else 'still -'}.")
        stopped = dv.read_state(run.window)
        stopped.button(dv.STOP).wrapper().invoke()

        checks = {}
        for (latitude, longitude, message), ok in zip(CASES, results):
            case = f"latitude \"{latitude}\"" if longitude == VALID_LONGITUDE else f"longitude \"{longitude}\""
            checks[f"{case}: \"{message}\"; Start still enabled, Stop and Continue disabled, plate \"-\""] = ok
        checks[f"the limits (latitude {LIMITS[0]}, longitude {LIMITS[1]}) are accepted: \"{dv.MEASURING}\" and a "
               "distance on the plate"] = limits.message == dv.MEASURING and bool(shown)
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
