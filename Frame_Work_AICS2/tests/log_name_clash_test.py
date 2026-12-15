"""GEN-045: Two logs started in the same second.

Setup: simulator for OCT3-NS7700T at RATE (5 Hz); AICS v2 started and connected; Logging & CSV Export opened. Until
the session's first log every UIA call on that view takes seconds (Start Log's Invoke 2.4 s, logging_view.py), so a
WARM_UP_SECONDS log is recorded first; after it the calls take about 0.1 s.
Steps: wait for the PC clock's next second (+ ALIGN_AFTER); Start Log, read the card (first log's name), wait until
FIRST_SECONDS after that second began, Stop Log, Start Log again, read the card (second log's name); log SECOND_SECONDS;
Stop Log. If the second Start Log was not in the same second as the first (the second name has no "_2"), the try is
logged and repeated, up to ATTEMPTS times. Then convert both logs to CSV.
Expected (workbook GEN-045; LogFileName.freeFile: a name already taken gets "_2" ... "_99"):
  - two files: "<serial>_<dd-MM-yyyy-HH-mm-ss>.log" and "<serial>_<same time>_2.log", the second shown in "Logging in
    <name>";
  - they are two files: each holds only whole frames and has the size AICS's diagnostic log records for it (the
    first was not overwritten or appended to);
  - both convert to CSV: "Saved <name>.csv (<n> rows)." and the CSV equal to AICS's conversion rules line by line.
Side effects: the warm-up log, both logs (and any failed try's logs) and the CSVs stay in the logs folder.
"""

import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.log_files import LOG_NAME, logging_record, logs_folder, split_frames
from Frame_Work_AICS2.helpers.logging_view import (
    FIRST_READ_TIMEOUT, LOGGING_IN, NOT_RECORDING, START_TOOLTIP, STOP_TOOLTIP, LoggingView, choose_log, convert,
    converted_checks, describe, record,
)
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import reported_identity, start_simulator, stop_simulator

PRODUCT = "OCT3-NS7700T"
RATE = 5  # Hz
WARM_UP_SECONDS = 1  # s: the first log of the session, which makes the view's UIA calls fast
ALIGN_AFTER = 0.03  # s after the PC clock's second begins: the first Start Log
FIRST_SECONDS = 0.45  # s after that second began: Stop Log of the first log (about 2 periods logged)
SECOND_SECONDS = 2  # s: length of the second log
ATTEMPTS = 3
STOPPED = "Logging stopped."


def at(moment):
    return datetime.fromtimestamp(moment).strftime("%H:%M:%S.%f")[:-3]


def file_report(path):
    """(whole frames only, size matches the diagnostic log, text) of one log file."""
    data = path.read_bytes() if path.exists() else b""
    frames, discarded, left = split_frames(data)
    recorded = logging_record(path)
    text = (f"{path.name}: {len(data)} bytes, {len(frames)} whole frames, {discarded} bytes outside a frame, {left} cut "
            f"off; diagnostic log \"{recorded.get('reason')}\" with {recorded.get('bytes')} bytes.")
    return discarded == 0 and left == 0 and path.exists(), recorded.get("bytes") == len(data) and bool(data), text


def try_clash(view, log):
    """One try: Start / Stop / Start within one second. Return (first name, second name, message after the second
    Start)."""
    now = time.time()
    second = int(now) + 1
    time.sleep(second + ALIGN_AFTER - now)
    view.button(START_TOOLTIP).invoke()
    first_started = time.time()
    first = view.read()["File"]
    time.sleep(max(0.0, second + FIRST_SECONDS - time.time()))
    view.button(STOP_TOOLTIP).invoke()
    first_stopped = time.time()
    view.button(START_TOOLTIP).invoke()
    second_started = time.time()
    shown = view.read()
    time.sleep(max(0.0, SECOND_SECONDS - (time.time() - second_started)))
    view.button(STOP_TOOLTIP).invoke()
    stopped, _ = view.wait(lambda v: v["Status"] == NOT_RECORDING, FIRST_READ_TIMEOUT)
    log.append(f"Start Log returned at {at(first_started)} (\"{first}\"), Stop Log at {at(first_stopped)}, Start Log "
               f"again at {at(second_started)} (\"{shown['File']}\", message \"{shown['log message']}\"); stopped at "
               f"{at(time.time())}: \"{stopped['log message']}\".")
    return first, shown["File"], shown["log message"]


def main():
    row = Row(
        "GEN-045",
        "Two logs started in the same second",
        "Start Log, Stop Log, Start Log again within the same second, Stop Log: two files, the second with \"_2\" "
        "added to the name; both convert to CSV.",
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
        serial, _ = reported_identity(simulator)
        seconds, _ = connect(window, PRODUCT)
        if seconds is None:
            raise RuntimeError(f"\"{connected_text(PRODUCT)}\" not shown after pressing Connect")
        log.append(f"Simulator {PRODUCT} (serial {serial}) at {RATE} Hz; connected in {seconds:.2f} s.")
        view = LoggingView(window, log)
        log.append("Warm-up log:")
        record(view, WARM_UP_SECONDS, log)

        first = second = message = None
        for attempt in range(1, ATTEMPTS + 1):
            first, second, message = try_clash(view, log)
            if second == first[:-len(".log")] + "_2.log":
                log.append(f"Try {attempt}: both Start Logs in the same second.")
                break
            log.append(f"Try {attempt}: the second Start Log was not in the first one's second (names \"{first}\" "
                       f"and \"{second}\").")

        folder = logs_folder()
        first_path, second_path = folder / first, folder / second
        match = LOG_NAME.match(first or "")
        first_whole, first_size, first_text = file_report(first_path)
        second_whole, second_size, second_text = file_report(second_path)
        log += [first_text, second_text]

        results = {}
        for label, path in (("First log: ", first_path), ("Second log: ", second_path)):
            chosen, chosen_in = choose_log(view, running.process_id, path)
            done, done_in, _, _ = convert(view)
            log.append(f"{label}chose {path.name} ({describe(chosen, ('Product',))}), Convert: "
                       f"{describe(done, ('csv message', 'Progress'))}"
                       + (f" after {done_in:.2f} s." if done_in is not None else " (did not end)."))
            csv_checks, text = converted_checks(path, PRODUCT, False, done, label)
            log.append(text)
            results.update(csv_checks)

        checks = {
            f"Two files: \"<serial>_<dd-MM-yyyy-HH-mm-ss>.log\" (serial {serial}) and the same name with \"_2\", the "
            f"second shown as \"{LOGGING_IN}<name>\"": (
                match is not None and match.group("serial") == serial and not match.group("number")
                and second == first[:-len(".log")] + "_2.log" and message == LOGGING_IN + second),
            "Each file holds only whole frames": first_whole and second_whole,
            f"Each file has the size the diagnostic log records for it at its \"{STOPPED}\" (the first was not "
            "overwritten or appended to)": first_size and second_size,
            **results,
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
