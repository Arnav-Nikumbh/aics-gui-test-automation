"""GEN-038: Raw Data Pause, Clear and line limit (simulator at 50 Hz, briefly).

Setup: simulator for OCT3-NS7700T at RATE (50 Hz: 5 output messages, 250 lines a second), streaming only while AICS is
connected, for well under a minute (workbook: at most 60 s, load rule); AICS v2 started and connected; Raw Data opened
alone. Raw Data (RawDataView) keeps the newest 1000 lines; while "Pause" is selected it moves no line to the list and
the session's RawFeed keeps up to 2000 waiting lines; "Clear" empties the list only. The simulator stamps the frames of
one output period with the PC clock (SimulatedMotion), so a line's time stamp tells when it was sent.
Steps and expected (workbook GEN-038):
  1. Press "Clear" (setup: a list of a few hundred lines can be read several times in the pause; 1000 lines take
     0.8-1.8 s a read on the test PC) and wait for FILL_LINES lines; press "Pause" (UIA Toggle). Within PAUSE_SECONDS in
     all, read the list and the counter line every PAUSE_READ_INTERVAL: Pause reads as pressed; the list does not
     change at all, while Frames keeps rising (by at least half of 250 a second).
  2. Release "Pause"; after QUEUE_SETTLE press "Pause" again only to read the list as it is (a read while lines are
     added can return a line out of place), then release it: the queued lines appeared: right after the last line
     shown before the pause come the frames sent during it, as many as 250 a second for the time between that line's
     stamp and the release (within QUEUE_TOLERANCE lines), all in order.
  3. Press "Clear": the next read holds only lines received after Clear (stamped no earlier than CLEAR_MARGIN before
     it, and no more than were sent since); the counters are not reset (Frames not lower than before, NMEA and Lost
     bytes unchanged).
  4. Read the list's size every READ_INTERVAL until it holds 1000 lines (FULL_TIMEOUT) and for HOLD s more: it never
     holds more than 1000 lines. Then press "Pause", read the list, release it: exactly 1000 lines, time stamps never
     decreasing (oldest at the top, newest at the bottom), the oldest dropped (the first line stamped at least
     DROPPED_AFTER s after Clear), the last line among the newest (stamped within NEWEST_LIMIT s of the pause).
  5. Lines not shown is still 0 at the end (no more than 2000 lines ever waited).
  6. Setup check: the simulator streamed at 50 Hz (from connecting to the last read) for at most STREAM_LIMIT s.
Logged: the counter lines and list sizes. The buttons are found with one UIA search each (ui_find.button_with_tooltip):
a pywinauto snapshot of the window with 1000 lines in the list took tens of seconds (first run, 2026-12-14: 108 s at
50 Hz).
Side effects: none (simulator only; "Pause" is left released).
"""

import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.binary_frames import line_time, streamed_messages
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.raw_data import MAX_LINES, RAW_DATA, CounterLine, clear_button, is_paused
from Frame_Work_AICS2.helpers.raw_data import list_element, list_lines, pause_button, set_paused
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.views import open_view

PRODUCT = "OCT3-NS7700T"
RATE = 50  # Hz (workbook)
FILL_LINES = 300  # lines in the list before Pause
FILL_TIMEOUT = 10  # s
PAUSE_SECONDS = 3  # workbook
PAUSE_SETTLE = 0.1  # s: a screen refresh already under way when Pause lands may still add its lines
READ_INTERVAL = 0.5  # s between reads
PAUSE_READ_INTERVAL = 0.2  # s between reads while paused (a read of the 300-700 lines then takes 0.2-0.6 s)
QUEUE_SETTLE = 0.3  # s after release: enough refreshes (200 lines each, 60 a second) to move the queued lines
QUEUE_TOLERANCE = 10  # lines: two output periods
CLEAR_MARGIN = 0.1  # s: lines already waiting for the next refresh when Clear is pressed
FULL_TIMEOUT = 15  # s: for 1000 lines (about 4 s at 250 lines a second)
HOLD = 2  # s of reads after the list is full
NEWEST_LIMIT = 0.5  # s: the newest line before the pause against the pause
DROPPED_AFTER = 1.0  # s: when full (4 s of lines) plus HOLD, the lines of the first second after Clear are gone
STREAM_LIMIT = 60  # s: connected at 50 Hz (workbook, load rule)


def stamps_of(lines, definitions):
    return [line_time(line, definitions) for line in lines]


def in_order(stamps):
    """True if every line has a time stamp and they never decrease."""
    return all(stamp is not None for stamp in stamps) and all(a <= b for a, b in zip(stamps, stamps[1:]))


def main():
    definitions = streamed_messages(PRODUCT)
    per_second = len(definitions) * RATE
    row = Row(
        "GEN-038",
        "Raw Data Pause, Clear and line limit",
        f"At {RATE} Hz ({per_second} lines a second): while paused the list stays still and Frames keeps rising; after "
        "release the queued lines appear; Clear empties the list but not the counters; the list never holds more than "
        f"{MAX_LINES} lines, newest at the bottom.",
    )
    running, simulator, log, fatal_error, checks = None, None, [], None, {}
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
        streaming_since = time.monotonic()
        log.append(f"Simulator {PRODUCT} at {RATE} Hz; connected in {seconds:.2f} s.")
        if open_view(window, RAW_DATA) is None:
            raise RuntimeError(f"{RAW_DATA} did not open")
        element, counters = list_element(window), CounterLine(window)
        pause, clear = pause_button(window), clear_button(window)
        log.append(f"Pause pressed at the start: {is_paused(pause)}.")
        clear.invoke()  # setup: a short list can be read often while paused (1000 lines take 0.8-1.8 s a read)
        start = time.monotonic()
        while len(list_lines(element)) < FILL_LINES and time.monotonic() - start < FILL_TIMEOUT:
            time.sleep(0.2)

        # 1. Pause
        paused = set_paused(pause, True)
        paused_since = time.monotonic()
        time.sleep(PAUSE_SETTLE)
        start = time.monotonic()
        before = list_lines(element)
        read_seconds = time.monotonic() - start
        first_count = counters.read()
        reads, counts = [], [(0.0, first_count)]
        # the pause lasts at most PAUSE_SECONDS: the lines queued meanwhile (250 a second) must still fit in the 1000
        # lines together with the last line shown before it when they appear
        while time.monotonic() - paused_since + PAUSE_READ_INTERVAL + read_seconds < PAUSE_SECONDS:
            time.sleep(PAUSE_READ_INTERVAL)
            began = time.monotonic()
            reads.append(list_lines(element))
            read_seconds = time.monotonic() - began
            counts.append((time.monotonic() - start, counters.read()))
        time.sleep(max(0.0, PAUSE_SECONDS - (time.monotonic() - paused_since)))
        counts.append((time.monotonic() - start, counters.read()))
        still_paused = is_paused(pause)
        unchanged = [lines == before for lines in reads]
        rise = counts[-1][1]["frames"] - first_count["frames"] if counts[-1][1] and first_count else None
        log.append(f"Paused (Pause pressed: {paused}); {len(before)} lines read {PAUSE_SETTLE} s later, then "
                   f"{len(reads)} more reads up to {counts[-1][0]:.1f} s after that, "
                   f"the same lines each time: {unchanged}; counter lines: "
                   + "; ".join(f"{at:.1f} s {value}" for at, value in counts))
        checks[f"While paused the list does not change ({len(reads)} reads in {PAUSE_SECONDS} s)"] = (
            paused and still_paused and bool(before) and bool(reads) and all(unchanged))
        checks[f"While paused Frames keeps rising (at least {per_second // 2} a second)"] = (
            rise is not None and rise >= per_second / 2 * counts[-1][0])

        # 2. Release: the queued lines appear
        last_before = before[-1] if before else None
        last_stamp = line_time(last_before, definitions) if last_before else None
        released_at = time.time()
        released = not set_paused(pause, False)
        log.append(f"Paused for {time.monotonic() - paused_since:.2f} s in all.")
        time.sleep(QUEUE_SETTLE)
        set_paused(pause, True)
        after = list_lines(element)
        set_paused(pause, False)
        queued, queued_ok = [], False
        if last_before in after and last_stamp is not None:
            follow = after[after.index(last_before) + 1:]
            follow_stamps = stamps_of(follow, definitions)
            queued = [stamp for stamp in follow_stamps if stamp is not None and stamp <= released_at]
            expected = per_second * (released_at - last_stamp)
            queued_ok = (in_order(follow_stamps) and abs(len(queued) - expected) <= QUEUE_TOLERANCE
                         and follow_stamps[:len(queued)] == queued)
            log.append(f"Released (Pause pressed: {not released}); read again paused {QUEUE_SETTLE} s later: "
                       f"{len(after)} lines; after the last line shown before the pause (stamped "
                       f"{released_at - last_stamp:.2f} s before the release) come {len(queued)} lines stamped up to "
                       f"the release (expected {expected:.0f} +/- {QUEUE_TOLERANCE}), in order: {in_order(follow_stamps)}.")
        else:
            log.append(f"Released (Pause pressed: {not released}); the last line shown before the pause is "
                       f"{'not in the list read after' if last_before else 'missing'} ({len(after)} lines read).")
        checks[f"After release the queued lines appear: the frames sent during the pause follow the last line shown "
               f"before it, none missing (+/- {QUEUE_TOLERANCE} lines)"] = released and queued_ok

        # 3. Clear
        before_clear = counters.read()
        cleared_at = time.time()
        clear.invoke()
        first_after = list_lines(element)
        read_at = time.time()
        after_clear = counters.read()
        clear_stamps = stamps_of(first_after, definitions)
        allowed = per_second * (read_at - cleared_at + CLEAR_MARGIN) + QUEUE_TOLERANCE
        clear_ok = (len(first_after) <= allowed
                    and all(stamp is not None and stamp >= cleared_at - CLEAR_MARGIN for stamp in clear_stamps))
        log.append(f"Clear pressed; the next read ({read_at - cleared_at:.2f} s later) holds {len(first_after)} lines"
                   + (f", stamped {min(clear_stamps) - cleared_at:+.2f} to {max(clear_stamps) - cleared_at:+.2f} s "
                      "from Clear" if clear_stamps and None not in clear_stamps else "")
                   + f" (at most {allowed:.0f} allowed); counters before {before_clear}, after {after_clear}.")
        checks["Clear empties the list: the next read holds only lines received after Clear"] = clear_ok
        checks["Clear does not reset the counters (Frames not lower, NMEA and Lost bytes unchanged)"] = (
            bool(before_clear) and bool(after_clear) and after_clear["frames"] >= before_clear["frames"]
            and after_clear["nmea"] == before_clear["nmea"] and after_clear["lost"] == before_clear["lost"])

        # 4. Fill to the limit
        sizes, full_after = [], None
        start = time.monotonic()
        while time.monotonic() - start < FULL_TIMEOUT:
            sizes.append(len(list_lines(element)))
            if full_after is None and sizes[-1] >= MAX_LINES:
                full_after = time.monotonic() - start
            if full_after is not None and time.monotonic() - start >= full_after + HOLD:
                break
            time.sleep(READ_INTERVAL)
        log.append(f"List size every {READ_INTERVAL} s after Clear: {sizes}; {MAX_LINES} lines after "
                   + (f"{full_after:.1f} s." if full_after is not None else "never."))
        checks[f"The list fills up to {MAX_LINES} lines and never holds more"] = (
            full_after is not None and max(sizes) == MAX_LINES)

        set_paused(pause, True)
        final_paused_at = time.time()
        final = list_lines(element)
        set_paused(pause, False)
        final_stamps = stamps_of(final, definitions)
        oldest = final_stamps[0] if final_stamps and final_stamps[0] is not None else None
        dropped = oldest is not None and oldest - cleared_at >= DROPPED_AFTER
        newest = final_stamps[-1] if final_stamps and final_stamps[-1] is not None else None
        log.append(f"Read paused when full: {len(final)} lines, in order (time stamps never decrease): "
                   f"{in_order(final_stamps)}; first line stamped "
                   + (f"{oldest - cleared_at:.2f} s after Clear (the lines of the first {DROPPED_AFTER} s after it "
                      f"dropped: {dropped})" if oldest else "-") + "; last line stamped "
                   + (f"{final_paused_at - newest:.2f} s before the pause." if newest else "-"))
        checks[f"When full the list holds exactly {MAX_LINES} lines, oldest first, newest at the bottom (the oldest "
               "dropped)"] = (len(final) == MAX_LINES and in_order(final_stamps) and dropped and newest is not None
                              and final_paused_at - newest <= NEWEST_LIMIT)
        end = counters.read()
        streamed_for = time.monotonic() - streaming_since
        log.append(f"Counter line at the end: {end}; the simulator streamed at {RATE} Hz for {streamed_for:.0f} s.")
        checks["Lines not shown is still 0 at the end"] = bool(end) and end["not shown"] == 0
        checks[f"Setup: the simulator streamed at {RATE} Hz for at most {STREAM_LIMIT} s (load rule)"] = (
            streamed_for <= STREAM_LIMIT)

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
