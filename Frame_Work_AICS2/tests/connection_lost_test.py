"""GEN-018: Connection lost while logging (simulator part).

Setup: simulator for OCT3-NS7700T at RATE (5 Hz); AICS v2 started and connected; Velocity opened; Logging & CSV Export
opened; Start Log pressed and LOG_SECONDS (5 s) waited.
Steps (workbook GEN-018): stop the simulator (its process tree is killed: on hardware, unplugging the USB-serial
adapter); watch the status bar until "Connection lost: ..." and "Disconnected"; read the views; wait STAY_SECONDS and
read the status bar again; then choose the log in CONVERT LOG TO CSV and press "Convert".
Expected (texts from Session, StatusBar, LogRecorder, LoggingView):
  - the status bar shows "Connection lost: <reason>" and "Disconnected" within LOSS_TIMEOUT, no "REC" pill; the message
    is a problem message and is still shown STAY_SECONDS (6 s) later (an ordinary message hides after 5 s);
  - Velocity is closed (a device view); Logging & CSV Export stays open and shows "Logging stopped: the device was
    disconnected.", Status "Not recording";
  - the file is closed: AICS's diagnostic log records "Logging stopped: the device was disconnected. File: <path>, <n>
    bytes." with n = the file's size, the file is not empty and holds only whole frames;
  - it converts to CSV: "Saved <name>.csv (<n> rows).", the CSV equal to AICS's conversion rules line by line
    (logging_view.converted_checks).
Not run here: the hardware variant (unplugging the adapter) needs a device; the workbook row stays "No" until it runs.
Side effects: the log and its CSV stay in the logs folder; the simulator is gone.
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
    DISCONNECTED, StatusBar, connect, connected_text, describe_changes,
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
from Frame_Work_AICS2.helpers.views import open_view, view_window_titles

PRODUCT = "OCT3-NS7700T"
RATE = 5  # Hz
LOG_SECONDS = 5  # s of logging before the simulator is stopped
LOSS_TIMEOUT = 5  # s from stopping the simulator to "Connection lost: ..." and "Disconnected" (GEN-036: within 2 s)
STAY_SECONDS = 6  # s after which the problem message must still be shown (ordinary messages hide after 5 s)
DIAGNOSTIC_TIMEOUT = 5  # s: for LogRecorder's stop line to be in the diagnostic log
LOST = "Connection lost: "
VELOCITY = "Velocity"
CARD = ("Status", "File", "Elapsed", "Size", "log message")


def lost_message(texts):
    return next((text for text in texts if text.startswith(LOST)), None)


def main():
    row = Row(
        "GEN-018",
        "Connection lost while logging (simulator part)",
        "\"Connection lost: ...\" stays shown, link text \"Disconnected\", Velocity closed; the Logging view shows "
        "\"Logging stopped: the device was disconnected.\"; the .log is closed, not empty, and converts to CSV.",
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
        if open_view(window, VELOCITY) is None:
            raise RuntimeError(f"{VELOCITY} did not open")
        log.append(f"Simulator {PRODUCT} at {RATE} Hz; connected in {seconds:.2f} s; {VELOCITY} open.")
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
        log.append(f"Logging for {time.time() - started:.1f} s: {describe(before, CARD)}; open views "
                   f"{view_window_titles(window)}; status bar {bar.read()[0]}.")

        stop_simulator(simulator)
        simulator = None
        lost_in, changes = bar.watch(lambda texts: DISCONNECTED in texts and lost_message(texts) is not None,
                                     LOSS_TIMEOUT)
        after, _ = view.wait(lambda v: v["Status"] == NOT_RECORDING and v["log message"] == STOPPED_BY_DISCONNECT,
                             FIRST_READ_TIMEOUT)
        titles = view_window_titles(window)
        bar_after = bar.read()[0]
        log.append("Simulator stopped; status bar:\n" + describe_changes(changes) + "\n\"Connection lost\" and "
                   + f"\"{DISCONNECTED}\" " + (f"{lost_in:.2f} s after the stop." if lost_in is not None
                                               else "not both shown."))
        log.append(f"Then: open views {titles}; {describe(after, CARD)}; status bar {bar_after}.")
        time.sleep(STAY_SECONDS)
        bar_later = bar.read()[0]
        log.append(f"{STAY_SECONDS} s later the status bar shows {bar_later}.")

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

        chosen, _ = choose_log(view, running.process_id, path)
        done, done_in, _, _ = convert(view)
        log.append(f"Chose the log ({describe(chosen, ('Log file', 'Product'))}) and pressed Convert: "
                   f"{describe(done, ('csv message', 'Progress'))}"
                   + (f" after {done_in:.2f} s." if done_in is not None else " (did not end)."))
        csv_checks, text = converted_checks(path, PRODUCT, False, done)
        log.append(text)

        message = lost_message(bar_after)
        checks = {
            f"the status bar shows \"{LOST}<reason>\" and \"{DISCONNECTED}\" within {LOSS_TIMEOUT} s, no REC": (
                lost_in is not None and message is not None and DISCONNECTED in bar_after
                and not any(REC.match(text) for text in bar_after)),
            f"the \"{LOST}...\" message is still shown {STAY_SECONDS} s later": (
                message is not None and message in bar_later and DISCONNECTED in bar_later),
            f"{VELOCITY} is closed and {VIEW} stays open": VELOCITY not in titles and VIEW in titles,
            f"the Logging view shows \"{STOPPED_BY_DISCONNECT}\" and \"{NOT_RECORDING}\"": (
                after["log message"] == STOPPED_BY_DISCONNECT and after["Status"] == NOT_RECORDING),
            f"the file is closed: the diagnostic log records \"{STOPPED_BY_DISCONNECT}\" with the file's size, the file "
            "is not empty and holds only whole frames": (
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
