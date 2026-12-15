"""GEN-048: CSV export: columns and values (simulator at 5 Hz, angles in degrees).

Setup: simulator for OCT3-NS7700T at RATE (5 Hz); AICS v2 started and connected; "deg" selected in the top bar
(pressed if the saved unit was radians; the saved value is put back at the end); Logging & CSV Export opened; a log
of LOG_SECONDS (10 s) recorded with Start Log / Stop Log (the workbook takes GEN-042's; this test records its own).
Steps: in CONVERT LOG TO CSV click "Choose..." (mouse: the native "Choose a log file" dialog blocks a UIA Invoke),
type the log's path, Open; click "Convert"; read the card until the conversion ends.
Expected (workbook GEN-048; texts from CsvExportCard, rules from LogToCsv / CsvRow / csv_export.json):
  - after choosing: Log file = the log's name, Product "OCT3-NS7700T (from the file name)", no product list, Convert
    enabled, Cancel disabled;
  - during the conversion only "Converting..." and a rising "N %" (a 10 s log converts in about 0.1 s, so they are
    usually too short to read: logged, GEN-051's large log shows them), then "Saved <name>.csv (<n> rows)." with
    Progress "100 %", Convert enabled again, Cancel disabled;
  - the CSV is <name>.csv next to the log, no .csv.part left, UTF-8 without BOM, comma separated, LF line ends;
  - its header is the product's layout in csv_export.json (OCT3-NS7700T: 60 columns), angle columns "(degree)";
  - one row per frame of the most frequent message (at one rate for all, the first in the trigger list: NAV_PARA1),
    n = that count;
  - every value equals the Python copy of AICS's conversion (log_files.expected_csv): the latest decoded value of
    each quantity at the column's decimals (lat / lon 8, quaternion / ECEF 4, most 2), status words "0x%08X", date
    and time from the frame's UTC stamp without leading zeros, 0 for a quantity never received.
Observation (logged, not failed; raise with the testing lead): OCT3-NS7700T's GPS_PARA carries no gnss.fix /
gnss.fixType / gnss.sats quantity, so Fix, Fix Type and Number Of Satellite are 0 in every row, while the GNSS view
shows the fix and satellites from GPS_PARA's GNSS status word.
Side effects: the log and its CSV stay in the logs folder.
"""

import struct
import sys
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.binary_frames import decode, message_definitions
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.log_files import csv_columns, csv_of, logs_folder, read_csv, split_frames
from Frame_Work_AICS2.helpers.logging_view import (
    CONVERTING, FROM_FILE_NAME, PERCENT, SAVED, LoggingView, choose_log, convert, converted_checks, describe, record,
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
COLUMNS = 60  # csv_export.json layout of OCT3-NS7700T (workbook)
GPS_PARA = 0xA2A4
GNSS_FIX_BIT = 10  # GPS_PARA's GNSS status word: fix (GEN-028, the GNSS view's "Fix")
CARD = ("Log file", "Product", "Progress", "csv message")


def conversion_seen(changes, before):
    """True if, before the end, only the earlier message, "Converting..." and a rising "N %" were read."""
    percents = []
    for _, message, progress in changes[:-1]:
        if message.startswith("(Cancel"):
            return False
        if message not in (before, CONVERTING):
            return False
        if PERCENT.match(progress):
            percents.append(int(PERCENT.match(progress).group(1)))
    return percents == sorted(percents)


def fix_observation(log_path, csv_path):
    """Log text: the Fix / Fix Type / Number Of Satellite cells of the CSV against GPS_PARA's GNSS status word."""
    lines, _ = read_csv(csv_path)
    keys = [key for key, _ in csv_columns(PRODUCT)]
    rows = [line.split(",") for line in lines[1:]]
    cells = {key: sorted({row[keys.index(key)] for row in rows}) for key in ("fix", "fixType", "sats")}
    definition = message_definitions(PRODUCT)[GPS_PARA]
    frames, _, _ = split_frames(log_path.read_bytes())
    words = [int(decode(frame, definition).get("status.gps", 0)) for frame in frames
             if struct.unpack(">H", frame[6:8])[0] == GPS_PARA]
    with_fix = sum(1 for word in words if word >> GNSS_FIX_BIT & 1)
    return (f"Observation: CSV Fix {cells['fix']}, Fix Type {cells['fixType']}, Number Of Satellite {cells['sats']} "
            f"in all {len(rows)} rows, while {with_fix} of {len(words)} GPS_PARA frames have the fix bit ({GNSS_FIX_BIT}) "
            "set in their GNSS status word" + (f" (e.g. 0x{words[0]:08X})" if words else "") + ": OCT3-NS7700T's "
            "GPS_PARA has no gnss.fix / gnss.fixType / gnss.sats quantity, so the CSV has nothing to write there. "
            "Possible AICS defect, not failed here.")


def main():
    row = Row(
        "GEN-048",
        "CSV export: columns and values",
        "Product \"OCT3-NS7700T (from the file name)\"; \"Converting...\" / \"N %\" while converting; \"Saved "
        "<name>.csv (<n> rows).\"; the CSV next to the log, UTF-8, comma separated, 60 columns of csv_export.json "
        "with angles \"(degree)\", one row per NAV_PARA1 frame, values equal to the decoded frames at the CSV's "
        "decimals.",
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
        buttons = angle_unit_buttons(window)
        if selected_angle_units(buttons) != ["deg"]:
            log.append(f"Started with {selected_angle_units(buttons)} selected (saved {saved_unit!r}); pressed "
                       "\"deg\".")
            press_angle_unit(window, buttons, "deg")
        seconds, _ = connect(window, PRODUCT)
        if seconds is None:
            raise RuntimeError(f"\"{connected_text(PRODUCT)}\" not shown after pressing Connect")
        log.append(f"Simulator {PRODUCT} at {RATE} Hz; connected in {seconds:.2f} s; angle unit "
                   f"{selected_angle_units(buttons)}.")
        view = LoggingView(window, log)
        name, _, _ = record(view, LOG_SECONDS, log)
        path = logs_folder() / name
        before = view.read()
        log.append(f"CONVERT LOG TO CSV before choosing: {describe(before, CARD)}.")

        chosen, chosen_in = choose_log(view, running.process_id, path)
        enabled_chosen = view.enabled()
        log.append(f"Chose {path} in the \"Choose a log file\" dialog: " + describe(chosen, CARD)
                   + (f" ({chosen_in:.1f} s after Open)" if chosen_in is not None else " (the name never showed)")
                   + f"; buttons enabled {enabled_chosen}.")

        done, done_in, changes, _ = convert(view)
        enabled_done = view.enabled()
        log.append("Convert pressed; the card read (s after Convert: message, progress):\n" + "\n".join(
            f"  {at:5.2f} s: \"{message}\", \"{progress}\"" for at, message, progress in changes)
            + f"\nEnded " + (f"after {done_in:.2f} s" if done_in is not None else "never") + f"; buttons enabled "
            f"{enabled_done}. \"{CONVERTING}\" or a percent below 100 "
            + ("was read." if any(m == CONVERTING or (PERCENT.match(p) and p != "100 %") for _, m, p in changes)
               else "was not read (the conversion was too short)."))

        csv_checks, text = converted_checks(path, PRODUCT, False, done)
        log.append(text)
        csv_path = csv_of(path)
        lines, _ = read_csv(csv_path) if csv_path.exists() else ([], [])
        header = lines[0].split(",") if lines else []
        angle_headers = [header[index] for index, (_, column) in enumerate(csv_columns(PRODUCT))
                         if column.get("angle") and index < len(header)]
        log.append("Angle columns: " + ", ".join(angle_headers) + ".")
        if lines:
            log.append(fix_observation(path, csv_path))
            log.append(f"First row: {lines[1] if len(lines) > 1 else '(none)'}")

        checks = {
            f"After choosing: Log file = the log's name, Product \"{PRODUCT}{FROM_FILE_NAME}\", Convert enabled, "
            "Cancel disabled": (chosen_in is not None and chosen["Product"] == PRODUCT + FROM_FILE_NAME
                                and enabled_chosen["Convert"] and not enabled_chosen["Cancel"]),
            "While converting only \"Converting...\" and a rising \"N %\" were read before the end; after it Convert "
            "is enabled and Cancel disabled": (
                done_in is not None and conversion_seen(changes, before["csv message"]) and enabled_done["Convert"]
                and not enabled_done["Cancel"]),
            **csv_checks,
            f"The header has {COLUMNS} columns and every angle column says \"(degree)\"": (
                len(header) == COLUMNS and bool(angle_headers)
                and all("(degree" in text and "radians" not in text for text in angle_headers)),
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
