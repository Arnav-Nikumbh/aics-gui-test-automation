"""GEN-047: Exit while logging.

Setup: simulator for OCT3-NS7700T at RATE (5 Hz); AICS v2 started and connected; Logging & CSV Export opened; Start
Log pressed and LOG_SECONDS (5 s) waited.
Steps: close the main window (a posted WM_CLOSE, as its title bar X); press OK on "Do you want to close application?";
wait for java to end. Read the log file and AICS's diagnostic log. Start AICS again (no device), open Logging & CSV
Export, choose the log, press "Convert".
Expected (workbook GEN-047; texts from LogRecorder, Session.shutdown):
  - the exit question appears and after OK java ends within app_exit.EXIT_TIMEOUT;
  - the .log is complete: only whole frames (header, length, check byte), nothing outside a frame or cut off;
  - AICS closed it on the way out: the diagnostic log records "Logging stopped: the application was closed. File:
    <path>, <n> bytes." with n = the file's size;
  - in a new AICS session the log converts to CSV: Product "OCT3-NS7700T (from the file name)", "Saved <name>.csv
    (<n> rows).", the CSV equal to AICS's conversion rules line by line (logging_view.converted_checks).
The new session's Logging view is slow to read until a log is recorded (logging_view.py); nothing is timed against
that. Side effects: the log and its CSV stay in the logs folder.
"""

import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.app_exit import EXIT_QUESTION, EXIT_TIMEOUT, exit_with_ok
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.log_files import logging_record, logs_folder, split_frames
from Frame_Work_AICS2.helpers.logging_view import (
    FIRST_READ_TIMEOUT, FROM_FILE_NAME, RECORDING, START_TOOLTIP, STOPPED_BY_EXIT, LoggingView, choose_log, convert,
    converted_checks, describe,
)
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator

PRODUCT = "OCT3-NS7700T"
RATE = 5  # Hz
LOG_SECONDS = 5  # s of logging before closing (workbook)
CONVERT_TIMEOUT = 60  # s: the conversion read in a new session, where each read of the view takes 2-3 s
CARD = ("Status", "File", "Elapsed", "Size", "log message")


def main():
    row = Row(
        "GEN-047",
        "Exit while logging",
        "After closing the window and OK on the exit question the app closes; the .log holds only whole frames, AICS's "
        "diagnostic log records \"Logging stopped: the application was closed.\" with the file's size, and the log "
        "converts to CSV in a new app session.",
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

        view.button(START_TOOLTIP).invoke()
        started = time.time()
        recording, shown_in = view.wait(lambda v: v["Status"] == RECORDING, FIRST_READ_TIMEOUT)
        if shown_in is None:
            raise RuntimeError(f"recording did not start: {describe(recording)}")
        name = recording["File"]
        time.sleep(max(0.0, LOG_SECONDS - (time.time() - started)))
        before = view.read()
        log.append(f"Logging for {time.time() - started:.1f} s: {describe(before, CARD)}.")

        # Exit with OK while logging
        ended_in, exit_problem = None, None
        try:
            ended_in = exit_with_ok(running)
        except RuntimeError as error:
            exit_problem = str(error)
        log.append(f"Closed the window, \"{EXIT_QUESTION}\" answered with OK: "
                   + (f"java ended {ended_in:.2f} s after OK." if ended_in is not None else exit_problem))
        close_app(running)  # the launcher, and java if it still runs
        running = None

        path = logs_folder() / name
        recorded = logging_record(path)
        data = path.read_bytes() if path.exists() else b""
        frames, discarded, left = split_frames(data)
        log.append(f"{path}: {len(data)} bytes, {len(frames)} whole frames, {discarded} bytes outside a frame, {left} "
                   f"cut off at the end. Diagnostic log: \"{recorded.get('reason')}\" with {recorded.get('bytes')} "
                   f"bytes at {recorded.get('stopped')}.")

        # A new session converts it
        running = launch_app()
        window = running.window
        wait_for_start_screen(window, log)
        log.append(f"AICS started again (no device): window ready {running.start_seconds:.1f} s after launch.")
        view = LoggingView(window, log)
        chosen, chosen_in = choose_log(view, running.process_id, path)
        done, done_in, _, _ = convert(view, timeout=CONVERT_TIMEOUT)
        log.append(f"Chose the log ({describe(chosen, ('Log file', 'Product'))}) and pressed Convert: "
                   f"{describe(done, ('csv message', 'Progress'))}"
                   + (f" after {done_in:.1f} s." if done_in is not None else " (did not end)."))
        csv_checks, text = converted_checks(path, PRODUCT, False, done)
        log.append(text)

        checks = {
            f"The exit question appears and after OK java ends within {EXIT_TIMEOUT} s": ended_in is not None,
            "The .log holds only whole frames (header, length, check byte), nothing outside a frame or cut off": (
                bool(frames) and discarded == 0 and left == 0),
            f"The diagnostic log records \"{STOPPED_BY_EXIT}\" with the file's size": (
                recorded.get("reason") == STOPPED_BY_EXIT and recorded.get("bytes") == len(data)),
            f"In a new session the card shows the log and \"{PRODUCT}{FROM_FILE_NAME}\"": (
                chosen_in is not None and chosen["Product"] == PRODUCT + FROM_FILE_NAME),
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
