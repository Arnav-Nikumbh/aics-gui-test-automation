"""GEN-049: CSV angle unit follows deg / rad.

Setup: simulator for OCT3-NS7700T at RATE (5 Hz); AICS v2 started and connected; "deg" selected (pressed if the saved
unit was radians); Logging & CSV Export opened; a LOG_SECONDS log recorded, chosen and converted in degrees (GEN-048's
CSV, kept in memory).
Steps: press "rad" in the top bar; press "Convert" again (the same log; LogToCsv replaces the CSV); the saved angle
unit is put back at the end.
Expected (workbook GEN-049; CsvExportCard reads the unit when Convert is pressed, CsvRow: Math.toRadians of each
column with "angle", header "{angle}" -> "radians"):
  - only "rad" is selected after pressing it;
  - the degree CSV and the radian CSV each equal AICS's conversion rules line by line (logging_view.converted_checks);
  - the angle headers say "radians" where the degree CSV said "degree", the other headers are unchanged;
  - every angle value is the degree value in radians, to the shown digits: |rad - radians(deg)| at most half a unit
    of each column's last digit (both rounded);
  - every other column is unchanged, row for row.
Observation (logged, not failed): csv_export.json gives each column one format for both units, so in radians Roll /
Pitch / Heading, the Euler rates and the pure attitude keep "%.2f": 0.01 rad (0.57 degrees) steps.
Side effects: the log and its (radian) CSV stay in the logs folder.
"""

import math
import re
import sys
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.log_files import ANGLE_PLACEHOLDER, csv_columns, csv_of, logs_folder, read_csv
from Frame_Work_AICS2.helpers.logging_view import (
    LoggingView, choose_log, convert, converted_checks, describe, record,
)
from Frame_Work_AICS2.helpers.main_window import (
    angle_unit_buttons, press_angle_unit, selected_angle_units, wait_for_start_screen,
)
from Frame_Work_AICS2.helpers.preferences import ANGLE_UNIT, read_raw, restore
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator

PRODUCT = "OCT3-NS7700T"
RATE = 5  # Hz
LOG_SECONDS = 10  # s (GEN-042's log)
COARSE_IN_RADIANS = 2  # decimals at or below which a radian column is called coarse in the observation


def decimals(format_text):
    return int(re.fullmatch(r"%\.(\d+)f", format_text).group(1))


def compare_units(degree_lines, radian_lines):
    """(header problems, angle value problems, other column problems, angle column count) between the two CSVs."""
    columns = csv_columns(PRODUCT)
    header_problems, angle_problems, other_problems = [], [], []
    degree_header, radian_header = degree_lines[0].split(","), radian_lines[0].split(",")
    for index, (_, column) in enumerate(columns):
        if column.get("angle"):
            if (ANGLE_PLACEHOLDER not in column["header"] or "degree" not in degree_header[index]
                    or radian_header[index] != degree_header[index].replace("degree", "radians")):
                header_problems.append(f"\"{degree_header[index]}\" -> \"{radian_header[index]}\"")
        elif radian_header[index] != degree_header[index]:
            header_problems.append(f"\"{degree_header[index]}\" -> \"{radian_header[index]}\" (not an angle)")
    for number, (degree_line, radian_line) in enumerate(zip(degree_lines[1:], radian_lines[1:]), start=1):
        degree_cells, radian_cells = degree_line.split(","), radian_line.split(",")
        for index, (_, column) in enumerate(columns):
            if not column.get("angle"):
                if degree_cells[index] != radian_cells[index]:
                    other_problems.append(f"row {number} {degree_header[index]}: {degree_cells[index]} -> "
                                          f"{radian_cells[index]}")
                continue
            half_unit = 0.5 * 10 ** -decimals(column["format"])
            allowed = half_unit + math.radians(half_unit) + 1e-12
            difference = abs(float(radian_cells[index]) - math.radians(float(degree_cells[index])))
            if difference > allowed:
                angle_problems.append(f"row {number} {degree_header[index]}: {degree_cells[index]} -> "
                                      f"{radian_cells[index]} (off by {difference:.2e}, allowed {allowed:.2e})")
    return header_problems, angle_problems, other_problems, sum(1 for _, c in columns if c.get("angle"))


def main():
    row = Row(
        "GEN-049",
        "CSV angle unit follows deg / rad",
        "After selecting \"rad\" and converting the same log again, the angle headers say \"radians\" instead of "
        "\"degree\" and the angle values are the degree values in radians; the other columns are unchanged.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    saved_unit = read_raw(ANGLE_UNIT)
    try:
        try:
            simulator = start_simulator(PRODUCT, rate=RATE)
            running = launch_app()
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start.", "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        window = running.window
        wait_for_start_screen(window, log)
        buttons = angle_unit_buttons(window)  # found before Logging opens: every read is slow while it is open
        if selected_angle_units(buttons) != ["deg"]:
            log.append(f"Started with {selected_angle_units(buttons)} selected (saved {saved_unit!r}); pressed "
                       "\"deg\".")
            press_angle_unit(window, buttons, "deg")
        seconds, _ = connect(window, PRODUCT)
        if seconds is None:
            raise RuntimeError(f"\"{connected_text(PRODUCT)}\" not shown after pressing Connect")
        log.append(f"Simulator {PRODUCT} at {RATE} Hz; connected in {seconds:.2f} s.")
        view = LoggingView(window, log)
        name, _, _ = record(view, LOG_SECONDS, log)
        path = logs_folder() / name
        csv_path = csv_of(path)

        choose_log(view, running.process_id, path)
        in_degrees, _, _, _ = convert(view)
        degree_checks, text = converted_checks(path, PRODUCT, False, in_degrees, "Degrees: ")
        log.append(text)
        degree_lines, _ = read_csv(csv_path) if csv_path.exists() else ([], [])

        press_angle_unit(window, buttons, "rad")
        selected = selected_angle_units(buttons)
        in_radians, radians_in, _, _ = convert(view)
        log.append(f"Pressed \"rad\" (selected {selected}) and Convert again: "
                   f"{describe(in_radians, ('csv message', 'Progress'))}"
                   + (f" after {radians_in:.2f} s." if radians_in is not None else " (did not end)."))
        radian_checks, text = converted_checks(path, PRODUCT, True, in_radians, "Radians: ")
        log.append(text)
        radian_lines, _ = read_csv(csv_path) if csv_path.exists() else ([], [])

        compared = len(degree_lines) > 1 and len(degree_lines) == len(radian_lines)
        headers, angles, others, angle_count = (compare_units(degree_lines, radian_lines) if compared
                                                else (["not compared"],) * 3 + (0,))
        log.append(f"Degree CSV against radian CSV ({len(degree_lines) - 1} and {len(radian_lines) - 1} rows, "
                   f"{angle_count} angle columns): header problems {headers or 'none'}; angle value problems "
                   f"{angles[:5] or 'none'}; other column changes {others[:5] or 'none'}.")
        if radian_lines:
            log.append(f"First row in radians: {radian_lines[1] if len(radian_lines) > 1 else '(none)'}")
        coarse = [column["header"].replace(ANGLE_PLACEHOLDER, "radians") for _, column in csv_columns(PRODUCT)
                  if column.get("angle") and decimals(column["format"]) <= COARSE_IN_RADIANS]
        log.append(f"Observation: in radians {', '.join(coarse)} keep {COARSE_IN_RADIANS} decimals (0.01 rad = 0.57 "
                   "degrees), as csv_export.json gives one format for both units; not failed here.")

        checks = {
            "After pressing \"rad\" only \"rad\" is selected": selected == ["rad"],
            **degree_checks,
            **radian_checks,
            "The angle headers say \"radians\" where the degree CSV said \"degree\"; the other headers are unchanged": (
                compared and not headers),
            "Every angle value is the degree value in radians, to the shown digits": compared and not angles,
            "Every other column is unchanged, row for row": compared and not others,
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
            close_app(running)
            stop_simulator(simulator)
            if not restore(ANGLE_UNIT, saved_unit):
                print(f"The saved angle unit could not be put back to {saved_unit!r}.")
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
