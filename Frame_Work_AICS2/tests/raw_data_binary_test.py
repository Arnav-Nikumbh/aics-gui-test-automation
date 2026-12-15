"""GEN-037: Raw Data lists every binary frame (simulator at 5 Hz).

Setup: simulator for OCT3-NS7700T at RATE (5 Hz); AICS v2 started and connected; Raw Data opened alone.
Steps: press Raw Data's "Clear", so the list holds only frames received from then on (fewer than its 1000 lines); for
WATCH s read the counter line ("Frames <n>   NMEA <n>   Lost bytes <n>   Lines not shown <n>") about every READ_INTERVAL
s and the list's size; then press "Pause", read every line of the list (UIA lists all of them, oldest first; a read
while lines are added can return a line out of place, so the list is read paused) and release "Pause".
Expected (workbook GEN-037):
  - every line starts "05 05 05 05" and is upper-case hexadecimal bytes separated by single spaces;
  - every line is a whole frame: its length field and check byte are right (binary_frames.frame_problems);
  - every output message of the product appears. The simulator streams every binary message of the descriptor except
    DEV_INFO 0xA2A6, which is the reply to AICS's identity read while connecting (OutputMessageEncoder): for
    OCT3-NS7700T 0xA2A2, 0xA2A3, 0xA2A4, 0xA2A7 and 0xAAA1. The workbook also lists 0xA2A6: the log says whether it
    appeared, and the check does not need it (open point for the review);
  - after Clear no frame of another kind is listed (no command replies: nothing is asked of the device);
  - no frame is missing: the simulator sends all output messages of one period together, stamped with the same time
    (the PC clock, SimulatedMotion), so the lines are grouped by time stamp: every group except the first and the last
    (which Clear or Pause may cut) holds exactly one line of each output message, and consecutive groups are 1 / RATE s
    apart (within STAMP_TOLERANCE of a period);
  - the counter line: Frames rises by (output messages x RATE) a second, within RATE_TOLERANCE, over the watch; NMEA,
    Lost bytes and Lines not shown read 0 every time.
Side effects: none (simulator only).
"""

import re
import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.binary_frames import DEV_INFO, frame_problems, line_time, message_id, parse_line
from Frame_Work_AICS2.helpers.binary_frames import streamed_messages
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.raw_data import RAW_DATA, CounterLine, clear_lines, list_element, list_lines
from Frame_Work_AICS2.helpers.raw_data import pause_button, set_paused
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import reported_identity, start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.views import open_view

PRODUCT = "OCT3-NS7700T"
RATE = 5  # Hz (workbook)
WATCH = 10  # s (workbook)
READ_INTERVAL = 1.0  # s between counter reads
RATE_TOLERANCE = 0.10  # share of the expected frames a second
STAMP_TOLERANCE = 0.5  # share of a period: consecutive time stamps (1 +/- this) / RATE s apart
LINE_FORMAT = re.compile(r"^05 05 05 05( [0-9A-F]{2})+$")


def group_by_stamp(lines, definitions):
    """[(time stamp, [message ids])] of the lines in list order, consecutive lines with one stamp in one group;
    lines without a stamp are left out."""
    groups = []
    for line in lines:
        stamp = line_time(line, definitions)
        if stamp is None:
            continue
        if groups and groups[-1][0] == stamp:
            groups[-1][1].append(message_id(parse_line(line)))
        else:
            groups.append((stamp, [message_id(parse_line(line))]))
    return groups


def main():
    streamed = streamed_messages(PRODUCT)
    names = {key: definition["name"] for key, definition in streamed.items()}
    expected_rate = len(streamed) * RATE
    row = Row(
        "GEN-037",
        "Raw Data lists every binary frame",
        f"At {RATE} Hz every Raw Data line is a whole binary frame starting \"05 05 05 05\" in upper-case hexadecimal; "
        f"all output messages of {PRODUCT} appear, each in every output period, nothing else; Frames rises by about "
        f"{expected_rate} a second; NMEA, Lost bytes and Lines not shown stay 0.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    try:
        try:
            simulator = start_simulator(PRODUCT, rate=RATE)
            serial, software = reported_identity(simulator)
            running = launch_app()
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start.", "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        log.append(f"Simulator {PRODUCT} at {RATE} Hz (serial {serial}, software {software}); output messages it "
                   f"streams (descriptor without DEV_INFO 0x{DEV_INFO:04X}): "
                   + ", ".join(f"0x{key:04X} {name}" for key, name in sorted(names.items())) + ".")
        window = running.window
        wait_for_start_screen(window, log)
        seconds, _ = connect(window, PRODUCT)
        if seconds is None:
            raise RuntimeError(f"\"{connected_text(PRODUCT)}\" not shown after pressing Connect")
        log.append(f"Connected in {seconds:.2f} s.")
        if open_view(window, RAW_DATA) is None:
            raise RuntimeError(f"{RAW_DATA} did not open")
        element = list_element(window)
        counters = CounterLine(window)
        pause = pause_button(window)

        clear_lines(window)
        counter_reads, sizes = [], []
        start = time.monotonic()
        while True:
            now = time.monotonic()
            counter_reads.append((now - start, counters.read()))
            sizes.append(len(list_lines(element)))
            if now - start >= WATCH:
                break
            time.sleep(max(0.0, READ_INTERVAL - (time.monotonic() - now)))
        paused = set_paused(pause, True)
        lines = list_lines(element)
        released = not set_paused(pause, False)
        log.append(f"Raw Data cleared, then read for {counter_reads[-1][0]:.1f} s; list size per read: {sizes}. "
                   f"Paused ({paused}), {len(lines)} lines read, released ({released}).")
        log.append("Counter line: " + "; ".join(f"{at:.1f} s {value}" for at, value in counter_reads))

        bad_format = [line for line in lines if not LINE_FORMAT.match(line)]
        frames = [parse_line(line) for line in lines]
        broken = [(line[:60], problems) for line, frame in zip(lines, frames)
                  for problems in [frame_problems(frame) if frame and len(frame) > 8 else ["shorter than a header"]]
                  if problems]
        seen = {}
        for frame in frames:
            if frame and len(frame) > 8:
                seen[message_id(frame)] = seen.get(message_id(frame), 0) + 1
        missing = [names[key] for key in streamed if key not in seen]
        others = {f"0x{key:04X}": count for key, count in seen.items() if key not in streamed}
        log.append("Lines per message: " + ", ".join(
            f"0x{key:04X} {names.get(key, '?')} {count}" for key, count in sorted(seen.items())) + f". DEV_INFO "
            f"0x{DEV_INFO:04X} (listed in the workbook): {'listed' if DEV_INFO in seen else 'not listed'}.")
        if bad_format:
            log.append(f"{len(bad_format)} line(s) not in the expected format, e.g. {bad_format[:3]}")
        if broken:
            log.append(f"{len(broken)} line(s) not a whole frame, e.g. {broken[:3]}")

        groups = group_by_stamp(lines, streamed)
        inner = groups[1:-1]
        incomplete = [(f"{stamp:.3f}", [names.get(key, hex(key)) for key in keys]) for stamp, keys in inner
                      if sorted(keys) != sorted(streamed)]
        period = 1.0 / RATE
        gaps = [later[0] - earlier[0] for earlier, later in zip(groups, groups[1:])]
        odd_gaps = [f"{gap:.3f}" for gap in gaps if abs(gap - period) > STAMP_TOLERANCE * period]
        log.append(f"{len(groups)} time stamps in the list ({len(inner)} between the first and the last); time between "
                   f"consecutive stamps {min(gaps):.3f} to {max(gaps):.3f} s." if gaps else
                   f"{len(groups)} time stamp(s) in the list.")
        if incomplete:
            log.append(f"Output periods without exactly one line of each message: {incomplete[:5]}")
        if odd_gaps:
            log.append(f"Time stamps not {period:.2f} s apart: {odd_gaps[:10]}")

        valid = [(at, value) for at, value in counter_reads if value is not None]
        measured = None
        if len(valid) >= 2 and valid[-1][0] > valid[0][0]:
            measured = (valid[-1][1]["frames"] - valid[0][1]["frames"]) / (valid[-1][0] - valid[0][0])
            log.append(f"Frames rose by {valid[-1][1]['frames'] - valid[0][1]['frames']} in "
                       f"{valid[-1][0] - valid[0][0]:.1f} s: {measured:.1f} a second (expected {expected_rate}: "
                       f"{len(streamed)} messages x {RATE} Hz).")

        checks = {
            f"{RAW_DATA} lists lines while data flows ({len(lines)} after {WATCH} s)": len(lines) >= expected_rate,
            "Every line starts \"05 05 05 05\" and is upper-case hexadecimal bytes separated by single spaces": (
                bool(lines) and not bad_format),
            "Every line is a whole frame (length field and check byte right)": bool(lines) and not broken,
            "Every output message appears: " + ", ".join(f"0x{key:04X}" for key in sorted(streamed)): not missing,
            "After Clear no frame other than the output messages is listed": not others,
            f"No frame is missing: every output period between the first and the last has one line of each message, "
            f"periods {period:.2f} s apart": len(inner) >= WATCH * RATE - 3 and not incomplete and not odd_gaps,
            f"Frames rises by {expected_rate} a second (+/- {RATE_TOLERANCE:.0%})": (
                measured is not None and abs(measured - expected_rate) <= RATE_TOLERANCE * expected_rate),
            "NMEA, Lost bytes and Lines not shown read 0 every time": (
                len(valid) == len(counter_reads) and all(value["nmea"] == 0 and value["lost"] == 0
                                                         and value["not shown"] == 0 for _, value in valid)),
        }
        if missing:
            log.append(f"Output messages not listed: {missing}")
        if others:
            log.append(f"Other frames listed after Clear: {others}")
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
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
