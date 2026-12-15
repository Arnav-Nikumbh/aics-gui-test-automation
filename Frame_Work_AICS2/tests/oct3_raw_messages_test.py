"""OCT-007: Raw Data - the OCT3-NS7700T output messages and their sizes (simulator at 5 Hz).

Setup: simulator for OCT3-NS7700T at RATE (5 Hz); AICS connects and opens Raw Data.
Steps: press "Clear", wait WATCH s, press "Pause", read every line and the counter line, release "Pause".
Expected (workbook OCT-007; the ids and sizes written out here, not taken from the descriptor):
  - frames 0xAAA1 NAV_PARA1, 0xA2A2 NAV_PARA2, 0xA2A3 SENS_PARA, 0xA2A4 GPS_PARA and 0xA2A7 PURE_INS appear, about
    RATE x WATCH of each; no other frame (no 0xA2A8 EXTD_GPS_PARA: this firmware has none);
  - full frame sizes including the check byte: NAV_PARA1 73, NAV_PARA2 81, SENS_PARA 81, GPS_PARA 57, PURE_INS 61
    bytes, every frame whole (length field and check byte right);
  - Lost bytes 0 (and NMEA 0).
The workbook also lists 0xA2A6 (DEV_INFO): the simulator sends it only as the reply to AICS's identity read while
connecting, not in the stream (Read me open point 5, as GEN-037), so the log says whether it appeared and the check
does not need it.
Side effects: none (the simulator is stopped).
"""

import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.binary_frames import DEV_INFO, frame_problems, message_id, parse_line
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.raw_data import RAW_DATA, CounterLine, clear_lines, list_element, list_lines
from Frame_Work_AICS2.helpers.raw_data import pause_button, set_paused
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows

PRODUCT = "OCT3-NS7700T"
RATE = 5  # Hz (workbook)
WATCH = 10  # s (workbook)
SIZES = {0xAAA1: ("NAV_PARA1", 73), 0xA2A2: ("NAV_PARA2", 81), 0xA2A3: ("SENS_PARA", 81), 0xA2A4: ("GPS_PARA", 57),
         0xA2A7: ("PURE_INS", 61)}
EXTD_GPS_PARA = 0xA2A8
COUNT_TOLERANCE = 3  # frames per message more or less than RATE x WATCH (Clear and Pause cut a period)


def main():
    row = Row(
        "OCT-007",
        "Raw Data: the OCT3-NS7700T messages and their sizes",
        "NAV_PARA1, NAV_PARA2, SENS_PARA, GPS_PARA and PURE_INS appear and nothing else (no 0xA2A8); sizes 73, 81, 81, "
        "57, 61 bytes; Lost bytes 0.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log, rate=RATE, view=RAW_DATA)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Raw Data did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        element, counters, pause = list_element(run.window), CounterLine(run.window), pause_button(run.window)
        clear_lines(run.window)
        start = time.monotonic()
        time.sleep(WATCH)
        paused = set_paused(pause, True)
        watched = time.monotonic() - start
        lines = list_lines(element)
        counter = counters.read()
        released = not set_paused(pause, False)
        log.append(f"Raw Data cleared, paused after {watched:.1f} s ({paused}): {len(lines)} lines; counter line "
                   f"{counter}; released ({released}).")

        per_message, sizes, broken, others = {}, {}, [], {}
        for line in lines:
            frame = parse_line(line)
            if frame is None or len(frame) <= 8:
                broken.append(line[:60])
                continue
            key = message_id(frame)
            per_message[key] = per_message.get(key, 0) + 1
            sizes.setdefault(key, set()).add(len(frame))
            if frame_problems(frame):
                broken.append(f"{line[:40]}...: {frame_problems(frame)}")
            if key not in SIZES:
                others[f"0x{key:04X}"] = others.get(f"0x{key:04X}", 0) + 1
        log.append("Frames per message: " + ", ".join(
            f"0x{key:04X} {SIZES.get(key, ('?',))[0]} {count} (sizes {sorted(sizes[key])} bytes)"
            for key, count in sorted(per_message.items())) + f". DEV_INFO 0x{DEV_INFO:04X} (listed in the workbook): "
            f"{'listed' if DEV_INFO in per_message else 'not listed'} (open point 5).")
        if broken:
            log.append(f"{len(broken)} line(s) not a whole frame, e.g. {broken[:3]}")
        expected_count = RATE * WATCH
        wrong_size = {name: sorted(sizes.get(key, set())) for key, (name, size) in SIZES.items()
                      if sizes.get(key) != {size}}
        checks = {
            "NAV_PARA1, NAV_PARA2, SENS_PARA, GPS_PARA and PURE_INS appear, about "
            f"{expected_count} each (+/- {COUNT_TOLERANCE})": all(
                abs(per_message.get(key, 0) - expected_count) <= COUNT_TOLERANCE for key in SIZES),
            "no other frame (no 0xA2A8 EXTD_GPS_PARA)": not others and EXTD_GPS_PARA not in per_message,
            "sizes with the check byte: " + ", ".join(f"{name} {size}" for name, size in SIZES.values())
            + " bytes": not wrong_size,
            "every frame is whole (length field and check byte right)": bool(lines) and not broken,
            "Lost bytes 0, NMEA 0": counter is not None and counter["lost"] == 0 and counter["nmea"] == 0,
        }
        if wrong_size:
            log.append(f"Sizes not as the workbook: {wrong_size}.")
        if others:
            log.append(f"Other frames: {others}.")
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
