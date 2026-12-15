"""GEN-046: Disconnect while logging.

Setup: simulator for OCT3-NS7700T at RATE (5 Hz); AICS v2 started and connected; Logging & CSV Export opened; Start
Log pressed and LOG_SECONDS (5 s) waited.
Steps: press "Disconnect" (found by its tooltip); watch the status bar until "Disconnected"; read the Logging view;
then choose the log in CONVERT LOG TO CSV and press "Convert".
Expected (workbook GEN-046; texts from LogRecorder, LoggingView, StatusBar):
  - the status bar says "Disconnected" within DISCONNECT_TIMEOUT and its "REC" pill is gone;
  - the Logging view stays open and shows "Logging stopped: the device was disconnected.", Status "Not recording",
    File still the log's name, Elapsed / Size "-"; Start Log and Stop Log disabled (no device);
  - the file is closed: AICS's diagnostic log records "Logging stopped: the device was disconnected. File: <path>,
    <n> bytes." with n = the file's size, and the file holds only whole frames (header, length, check byte);
  - it converts to CSV: "Saved <name>.csv (<n> rows).", and the CSV equals AICS's conversion rules line by line
    (logging_view.converted_checks; the conversion needs no device).
Side effects: the log and its CSV stay in the logs folder.
"""

import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import (
    DISCONNECT_TIMEOUT, DISCONNECTED, StatusBar, connect, connected_text, describe_changes, disconnect_fast,
)
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.log_files import logging_record, logs_folder, split_frames
from Frame_Work_AICS2.helpers.logging_view import (
    FIRST_READ_TIMEOUT, NOT_RECORDING, RECORDING, REC, START_TOOLTIP, STOPPED_BY_DISCONNECT, VIEW, LoggingView,
    choose_log, convert, converted_checks, describe,
)
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.views import view_window_titles

PRODUCT = "OCT3-NS7700T"
RATE = 5  # Hz
LOG_SECONDS = 5  # s of logging before Disconnect (workbook)
DIAGNOSTIC_TIMEOUT = 5  # s: for LogRecorder's stop line to be in the diagnostic log
CARD = ("Status", "File", "Elapsed", "Size", "log message")


def main():
    row = Row(
        "GEN-046",
        "Disconnect while logging",
        "After Disconnect the Logging view stays open and shows \"Logging stopped: the device was disconnected.\"; "
        "Start Log is disabled; the file is closed (whole frames, its size in AICS's diagnostic log) and converts to "
        "CSV.",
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
        view = LoggingView(window, log)
        bar = StatusBar(window)

        view.button(START_TOOLTIP).invoke()
        started = time.time()
        recording, shown_in = view.wait(lambda v: v["Status"] == RECORDING, FIRST_READ_TIMEOUT)
        if shown_in is None:
            raise RuntimeError(f"recording did not start: {describe(recording)}")
        name = recording["File"]
        time.sleep(max(0.0, LOG_SECONDS - (time.time() - started)))
        before = view.read()
        bar_before = bar.read()[0]
        log.append(f"Logging for {time.time() - started:.1f} s: {describe(before, CARD)}; status bar {bar_before}.")

        disconnected_in, changes = disconnect_fast(window, bar=bar)
        after, _ = view.wait(lambda v: v["Status"] == NOT_RECORDING and v["log message"] == STOPPED_BY_DISCONNECT,
                             FIRST_READ_TIMEOUT)
        enabled = view.enabled()
        titles = view_window_titles(window)
        bar_after = bar.read()[0]
        log.append("Disconnect pressed; status bar:\n" + describe_changes(changes) + "\n\"Disconnected\" "
                   + (f"{disconnected_in:.2f} s after the press." if disconnected_in is not None else "never shown."))
        log.append(f"Then: open views {titles}; {describe(after, CARD)}; buttons enabled {enabled}; status bar "
                   f"{bar_after}.")

        path = logs_folder() / name
        deadline = time.monotonic() + DIAGNOSTIC_TIMEOUT
        recorded = logging_record(path)
        while "reason" not in recorded and time.monotonic() < deadline:
            time.sleep(0.5)
            recorded = logging_record(path)
        data = path.read_bytes() if path.exists() else b""
        frames, discarded, left = split_frames(data)
        log.append(f"{path}: {len(data)} bytes, {len(frames)} whole frames, {discarded} bytes outside a frame, {left} "
                   f"cut off at the end. Diagnostic log: \"{recorded.get('reason')}\" with {recorded.get('bytes')} "
                   f"bytes at {recorded.get('stopped')}.")

        chosen, chosen_in = choose_log(view, running.process_id, path)
        done, done_in, _, _ = convert(view)
        log.append(f"Chose the log ({describe(chosen, ('Log file', 'Product'))}) and pressed Convert: "
                   f"{describe(done, ('csv message', 'Progress'))}"
                   + (f" after {done_in:.2f} s." if done_in is not None else " (did not end)."))
        csv_checks, text = converted_checks(path, PRODUCT, False, done)
        log.append(text)

        checks = {
            f"The status bar says \"{DISCONNECTED}\" within {DISCONNECT_TIMEOUT} s and shows no REC": (
                disconnected_in is not None and not any(REC.match(text) for text in bar_after)),
            f"The Logging view stays open and shows \"{STOPPED_BY_DISCONNECT}\", \"{NOT_RECORDING}\", File still the "
            "log's name, Elapsed / Size \"-\"": (
                VIEW in titles and after["log message"] == STOPPED_BY_DISCONNECT and after["Status"] == NOT_RECORDING
                and after["File"] == name and after["Elapsed"] == "-" and after["Size"] == "-"),
            "Start Log and Stop Log are disabled": not enabled["Start Log"] and not enabled["Stop Log"],
            f"The file is closed: the diagnostic log records \"{STOPPED_BY_DISCONNECT}\" with the file's size, and the "
            "file holds only whole frames": (
                recorded.get("reason") == STOPPED_BY_DISCONNECT and recorded.get("bytes") == len(data)
                and bool(frames) and discarded == 0 and left == 0),
            **csv_checks,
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
