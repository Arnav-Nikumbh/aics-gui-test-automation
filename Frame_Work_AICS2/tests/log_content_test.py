"""GEN-043: The log holds exactly the received frames (simulator at 5 Hz, 10 s).

Setup: simulator for OCT3-NS7700T at RATE (5 Hz); AICS v2 started and connected; Raw Data opened, then Logging & CSV
Export (the workbook takes the log of GEN-042; this test records its own, so it runs alone).
Steps: press Raw Data's "Clear"; Start Log; wait LOG_SECONDS (10 s); Stop Log; press Raw Data's "Pause" and read its
whole list; read the .log file and AICS's diagnostic log (LogRecorder writes "Logging started: <path>" and "<reason>
File: <path>, <n> bytes." with millisecond times, so the logged time is AICS's own).
Expected (workbook GEN-043):
  - the .log holds only whole frames with a valid header, length and check byte: no byte outside a frame, nothing cut
    off at the end;
  - every output message the simulator streams for the product (binary_frames.streamed_messages: all of the
    descriptor's except DEV_INFO 0xA2A6) is present, and nothing else;
  - each message has RATE x the logged seconds frames (+/- 1), the logged seconds from the diagnostic log;
  - each message's frames are stamped 1 / RATE s apart (+/- STAMP_TOLERANCE): none missing or doubled;
  - beyond the workbook (its title): the frames are exactly the ones Raw Data listed while logging, in the same
    order, byte for byte (a run of consecutive Raw Data lines), and the diagnostic log's byte count is the file's size.
Side effects: the log file stays in the logs folder.
"""

import struct
import sys
import time
import traceback
from collections import Counter, defaultdict
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.binary_frames import decode, frame_time, parse_line, streamed_messages
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.log_files import logging_record, logs_folder, split_frames
from Frame_Work_AICS2.helpers.logging_view import LoggingView, record
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.raw_data import RAW_DATA, clear_button, list_element, list_lines, pause_button, set_paused
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.views import open_view

PRODUCT = "OCT3-NS7700T"
RATE = 5  # Hz (workbook)
LOG_SECONDS = 10  # s (workbook)
COUNT_TOLERANCE = 1  # frames per message (workbook)
STAMP_TOLERANCE = 0.05  # s: a message's stamps 1 / RATE apart (the simulator's timer: 0.186-0.208 s measured); a
# missing frame makes a 0.4 s step, a doubled one 0 s
DIAGNOSTIC_TIMEOUT = 5  # s: for LogRecorder's stop line to be in the diagnostic log (a FileHandler flushes each line)


def contiguous_in(frames, lines):
    """(index in ``lines`` where ``frames`` start as a run of consecutive lines, or None; lines before; lines after)."""
    for index in range(len(lines) - len(frames) + 1):
        if lines[index] == frames[0] and lines[index:index + len(frames)] == frames:
            return index, index, len(lines) - index - len(frames)
    return None, None, None


def main():
    row = Row(
        "GEN-043",
        "The log holds exactly the received frames",
        "The .log holds only whole frames with a valid header and check byte; every output message of the product is "
        "present and nothing else; each message has 5 x the logged seconds frames (+/- 1), stamped 0.2 s apart; the "
        "frames are the ones Raw Data listed while logging, byte for byte.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    try:
        try:
            simulator = start_simulator(PRODUCT, rate=RATE)
            running = launch_app()
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start.", "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        window = running.window
        wait_for_start_screen(window, log)
        seconds, _ = connect(window, PRODUCT)
        if seconds is None:
            raise RuntimeError(f"\"{connected_text(PRODUCT)}\" not shown after pressing Connect")
        log.append(f"Simulator {PRODUCT} at {RATE} Hz; connected in {seconds:.2f} s.")
        if open_view(window, RAW_DATA) is None:
            raise RuntimeError(f"{RAW_DATA} did not open")
        raw_list, clear, pause = list_element(window), clear_button(window), pause_button(window)
        view = LoggingView(window, log)

        clear.invoke()
        name, pressed, stopped = record(view, LOG_SECONDS, log)
        set_paused(pause, True)
        lines = list_lines(raw_list)
        path = logs_folder() / name
        data = path.read_bytes()
        deadline = time.monotonic() + DIAGNOSTIC_TIMEOUT
        recorded = logging_record(path)
        while "stopped" not in recorded and time.monotonic() < deadline:
            time.sleep(0.5)
            recorded = logging_record(path)

        # The frames and what AICS recorded
        frames, discarded, left = split_frames(data)
        streamed = streamed_messages(PRODUCT)
        counts = Counter(struct.unpack(">H", frame[6:8])[0] for frame in frames)
        logged = ((recorded["stopped"] - recorded["started"]).total_seconds()
                  if "started" in recorded and "stopped" in recorded else None)
        expected = RATE * logged if logged is not None else None
        stamps = defaultdict(list)
        for frame in frames:
            message = struct.unpack(">H", frame[6:8])[0]
            if message in streamed:
                stamp = frame_time(decode(frame, streamed[message]))
                if stamp is not None:
                    stamps[message].append(stamp)
        gaps = {message: sorted({round(b - a, 3) for a, b in zip(times, times[1:])})
                for message, times in stamps.items()}
        log.append(f"{path}: {len(data)} bytes, {len(frames)} whole frames, {discarded} bytes outside a frame, "
                   f"{left} bytes cut off at the end. Diagnostic log: started {recorded.get('started')}, stopped "
                   f"{recorded.get('stopped')} (\"{recorded.get('reason')}\", {recorded.get('bytes')} bytes); logged "
                   + (f"{logged:.3f} s, so {expected:.1f} frames per message expected." if logged else "time unknown."))
        log.append("Frames per message: " + ", ".join(
            f"0x{message:04X} {streamed[message]['name'] if message in streamed else '?'} {count}"
            for message, count in sorted(counts.items())) + ".\nStamp steps per message (s): " + "; ".join(
            f"0x{message:04X} {steps}" for message, steps in sorted(gaps.items())) + ".")

        # Raw Data
        raw_frames = [parse_line(line) for line in lines]
        listed = [frame for frame in raw_frames if frame is not None]
        start, before, after = contiguous_in(frames, listed) if frames else (None, None, None)
        log.append(f"Raw Data (paused after Stop Log): {len(lines)} lines, {len(listed)} of them frames; the log's "
                   + (f"{len(frames)} frames are lines {start + 1} to {start + len(frames)} in a row ({before} lines "
                      f"before Start Log, {after} after Stop Log)." if start is not None
                      else "frames are not a run of consecutive Raw Data lines."))
        if start is None and frames:
            first = listed.index(frames[0]) if frames[0] in listed else None
            log.append(f"First log frame is Raw Data frame {first}; log frames not listed: "
                       f"{sum(1 for frame in frames if frame not in listed)}.")

        checks = {
            "The .log holds only whole frames with a valid header, length and check byte (no byte outside a frame, "
            "nothing cut off at the end)": bool(frames) and discarded == 0 and left == 0,
            f"Every message the simulator streams for {PRODUCT} is present ("
            + ", ".join(f"0x{message:04X}" for message in sorted(streamed)) + ") and nothing else": (
                set(counts) == set(streamed)),
            f"Each message has {RATE} x the logged seconds frames (+/- {COUNT_TOLERANCE})": (
                expected is not None and set(counts) == set(streamed)
                and all(abs(count - expected) <= COUNT_TOLERANCE for count in counts.values())),
            f"Each message's frames are {1 / RATE:g} s apart by their stamps (+/- {STAMP_TOLERANCE} s)": (
                set(stamps) == set(streamed) and all(
                    abs(step - 1 / RATE) <= STAMP_TOLERANCE for steps in gaps.values() for step in steps)),
            "The log's frames are the ones Raw Data listed while logging, in the same order, byte for byte": (
                start is not None),
            "The diagnostic log records the log's start and its stop (\"Logging stopped.\") with the file's size": (
                logged is not None and recorded.get("reason") == "Logging stopped."
                and recorded.get("bytes") == len(data)),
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
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
