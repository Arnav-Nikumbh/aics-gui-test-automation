"""GEN-042: Start and stop a log (simulator at 5 Hz).

Setup: simulator for OCT3-NS7700T at RATE (5 Hz); AICS v2 started and connected; Logging & CSV Export opened from the
sidebar. Every UIA read of that view takes 2-3 s until the first Start Log of the session (logging_view.py), so the
first read and the first Start Log are slow; nothing here is timed against that.
Steps: read the RECORD LOG card; press "Start Log" (UIA Invoke); read the card and the status bar every READ_INTERVAL
for WATCH s; press "Stop Log"; read them again.
Expected (workbook GEN-042; texts from LoggingView, LogRecorder, LogFileName, StatusBar):
  - before: Status "Not recording", File / Elapsed / Size "-", Start Log enabled, Stop Log disabled, no "REC" on the
    status bar;
  - while recording: Status "Recording", the message "Logging in <name>" with <name> = File =
    "<serial>_<dd-MM-yyyy-HH-mm-ss>.log" (the simulator's serial, the second Start Log was pressed in, +/- 1 s),
    Folder = <Documents>\\Aeron INS Connect Suite\\Logs, Elapsed "hh:mm:ss" and Size rising, the status bar's
    "REC hh:mm:ss" rising with Elapsed (+/- 1 s), Start Log disabled, Stop Log enabled;
  - after Stop Log: "Logging stopped.", Status "Not recording", Elapsed / Size "-", File still <name>, Start Log
    enabled, Stop Log disabled, "REC" gone from the status bar (the pill is back to its icon); the file <name> exists
    in the logs folder and its size agrees with the last Size shown (at least its lower bound, at most its upper
    bound plus the bytes received between that read and Stop Log, from the log's own byte rate).
The pill's tooltip ("Logging off. Click to open Logging.") is on a JavaFX HBox, which UIA does not show: not checked.
Side effects: the log file stays in the logs folder (as any log the user records).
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
from Frame_Work_AICS2.helpers.connection import StatusBar, connect, connected_text
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.log_files import LOG_NAME, TIME_FORMAT, logs_folder
from Frame_Work_AICS2.helpers.logging_view import (
    ELAPSED, FIRST_READ_TIMEOUT, LOGGING_IN, NOT_RECORDING, REC, RECORDING, START_TOOLTIP, STOP_TOOLTIP,
    STOPPED_BY_USER, LoggingView, describe, seconds_of, size_in_bytes,
)
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import reported_identity, start_simulator, stop_simulator

PRODUCT = "OCT3-NS7700T"
RATE = 5  # Hz (workbook)
WATCH = 10  # s of recording (workbook)
READ_INTERVAL = 1.0  # s
NAME_TOLERANCE = 1  # s: the name's time against the second Start Log was pressed in
CARD = ("Status", "File", "Elapsed", "Size", "log message")


def rec_text(texts):
    return next((text for text in texts if REC.match(text)), None)


def main():
    row = Row(
        "GEN-042",
        "Start and stop a log",
        "Before: \"Not recording\", Start Log enabled, Stop Log disabled. Recording: \"Recording\", \"Logging in "
        "<serial>_<dd-MM-yyyy-HH-mm-ss>.log\", Elapsed, Size and the status bar's \"REC hh:mm:ss\" rising. After Stop "
        "Log: \"Logging stopped.\", the file in Documents\\Aeron INS Connect Suite\\Logs with the size shown, \"REC\" "
        "gone.",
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
        bar = StatusBar(window)

        # Before
        before, enabled_before = view.read(), view.enabled()
        bar_before = bar.read()[0]
        log.append(f"Before: {describe(before, CARD + ('Folder',))}; buttons enabled {enabled_before}; status bar "
                   f"{bar_before}.")

        # Recording
        pressed = time.time()
        view.button(START_TOOLTIP).invoke()  # AICS starts the log during this call (2.5 s before the first log)
        returned = time.time()
        started, shown_in = view.wait(lambda v: v["Status"] == RECORDING, FIRST_READ_TIMEOUT)
        enabled_recording = view.enabled()
        reads = []
        while time.time() - returned < WATCH:
            time.sleep(READ_INTERVAL)
            values, texts = view.read(), bar.read()[0]
            reads.append((time.time() - returned, values, rec_text(texts)))
        last_at, last_values = time.time(), reads[-1][1] if reads else started
        view.button(STOP_TOOLTIP).invoke()
        stopped_at = time.time()
        name = started.get("File") or ""
        log.append(f"Start Log's Invoke from {datetime.fromtimestamp(pressed):%H:%M:%S.%f}"[:-3]
                   + f" to {datetime.fromtimestamp(returned):%H:%M:%S.%f}"[:-3] + "; \"Recording\" "
                   + (f"shown {shown_in:.1f} s later" if shown_in is not None else "never shown")
                   + f"; buttons enabled {enabled_recording}. Reads (s after the Invoke returned: Elapsed, Size, "
                   "status bar):\n"
                   + "\n".join(f"  {at:5.1f} s: {v['Status']}, {v['Elapsed']}, {v['Size']}, {rec}; message "
                               f"\"{v['log message']}\"" for at, v, rec in reads))

        # After
        after, after_in = view.wait(lambda v: v["Status"] == NOT_RECORDING, FIRST_READ_TIMEOUT)
        enabled_after, bar_after = view.enabled(), bar.read()[0]
        path = logs_folder() / name if name else None
        size = path.stat().st_size if path and path.exists() else None
        log.append(f"Stop Log pressed {stopped_at - returned:.1f} s after Start Log; after: {describe(after, CARD)}; "
                   f"buttons enabled {enabled_after}; status bar {bar_after}; file {path} "
                   + (f"{size} bytes." if size is not None else "not found."))

        # Evaluate
        match = LOG_NAME.match(name)
        name_time = datetime.strptime(match.group("time"), TIME_FORMAT).timestamp() if match else None
        elapsed = [seconds_of(ELAPSED.match(v["Elapsed"])) for _, v, _ in reads if ELAPSED.match(v["Elapsed"] or "")]
        sizes = [size_in_bytes(v["Size"]) for _, v, _ in reads]
        recs = [seconds_of(REC.match(rec)) if rec else None for _, _, rec in reads]
        recording_ok = all(v["Status"] == RECORDING and v["File"] == name and v["log message"] == LOGGING_IN + name
                           for _, v, _ in reads)
        rate = size / (stopped_at - returned) if size else 0
        shown_size = size_in_bytes(last_values["Size"])
        size_ok = (size is not None and shown_size is not None and shown_size[0] <= size
                   <= shown_size[1] + rate * (stopped_at - last_at + 0.5))
        log.append(f"Last Size shown \"{last_values['Size']}\" ({shown_size}) {stopped_at - last_at:.1f} s before "
                   f"Stop Log; file {size} bytes; log byte rate {rate:.0f} B/s.")
        checks = {
            "Before: \"Not recording\", File / Elapsed / Size \"-\", Start Log enabled, Stop Log disabled, no REC on the "
            "status bar": (before["Status"] == NOT_RECORDING and before["File"] == before["Elapsed"] == before["Size"]
                           == "-" and enabled_before["Start Log"] and not enabled_before["Stop Log"]
                           and rec_text(bar_before) is None),
            f"While recording: \"{RECORDING}\", File = \"<serial>_<dd-MM-yyyy-HH-mm-ss>.log\" with serial {serial} and "
            f"a second within Start Log's Invoke, message \"{LOGGING_IN}<name>\"": (
                bool(reads) and recording_ok and match is not None and match.group("serial") == serial
                and not match.group("number") and int(pressed) <= name_time <= returned),
            f"While recording: Folder = {logs_folder()}": started.get("Folder") == str(logs_folder()),
            f"While recording: Start Log disabled, Stop Log enabled": (
                not enabled_recording["Start Log"] and enabled_recording["Stop Log"]),
            f"Elapsed and Size rise over the {WATCH} s (Elapsed reaching at least {WATCH - 1} s)": (
                len(elapsed) == len(reads) and elapsed == sorted(elapsed) and elapsed[-1] >= WATCH - 1
                and all(sizes) and [low for low, _ in sizes] == sorted(low for low, _ in sizes)
                and sizes[-1][0] > sizes[0][1]),
            "The status bar shows \"REC hh:mm:ss\" rising with Elapsed (+/- 1 s)": (
                all(rec is not None for rec in recs) and recs == sorted(recs)
                and all(abs(rec - value) <= 1 for rec, value in zip(recs, elapsed))),
            f"After Stop Log: \"{STOPPED_BY_USER}\", \"{NOT_RECORDING}\", Elapsed / Size \"-\", File still the log's "
            "name, Start Log enabled, Stop Log disabled": (
                after_in is not None and after["log message"] == STOPPED_BY_USER and after["Elapsed"] == "-"
                and after["Size"] == "-" and after["File"] == name and enabled_after["Start Log"]
                and not enabled_after["Stop Log"]),
            "After Stop Log the status bar shows no REC (the pill is back to its icon)": rec_text(bar_after) is None,
            "The file exists in the logs folder with that name and the size shown": size_ok,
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
