"""GEN-051: CSV export: empty file, garbage file, Cancel.

Setup: simulator for OCT3-NS7700T at RATE (5 Hz); AICS v2 started and connected; "deg" selected (the saved unit is
put back at the end); Logging & CSV Export opened; a LOG_SECONDS log recorded (the material for the long logs). In
AICS2 TEST REPORT\\Logs\\GEN-051 (git-ignored; each file's CSV from an earlier run deleted first), each named
"<serial>_<what>.log" so that AICS takes the product from the name:
  - an empty log (0 bytes);
  - a log of GARBAGE_BYTES random bytes (seed printed; a seed whose bytes hold a whole frame or an NMEA sentence with
    a right checksum is skipped);
  - a medium log: the recorded log repeated MEDIUM_REPEAT times (about 10 minutes of data at 5 Hz), converted to the
    end; its conversion time gives AICS's conversion rate on this PC;
  - a large log: the recorded log repeated to LARGE_MIN bytes (64 MB, about 10 hours of data at 5 Hz; about 6 s of
    conversion at the 10 MB/s measured on 2026-12-14), or more if the medium log's rate says it converts faster.
Steps: convert each; Cancel the large one when the card shows CANCEL_AT % or more.
Expected (workbook GEN-051; CsvExportCard, LogToCsv):
  - empty and garbage logs: "Saved <name>.csv (0 rows)." and a CSV holding only the header (Progress "" for the
    empty file, which reports no progress, "100 %" for the garbage);
  - the medium log converts completely (the CSV equal to AICS's rules; it takes well under a second, so what the card
    showed on the way is only logged);
  - the large log: "Converting..." and a rising "N %" while it converts; Cancel lands at 30-70 %; after it
    "Cancelled; no CSV file was written.", the progress bar emptied (no percent), no <name>.csv and no
    <name>.csv.part left, Convert enabled again and Cancel disabled.
Observation (workbook note, to confirm with the team): an empty or garbage file gives a header-only CSV with no
warning that the file held no data.
Side effects: the recorded log stays in the logs folder; the empty and garbage files and their CSVs stay in the test
folder; the medium and large logs and the medium CSV are deleted at the end (they are only inputs, up to 300 MB).
"""

import random
import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.log_files import (
    csv_of, logs_folder, nmea_like, read_csv, remove_outputs, split_frames, test_folder,
)
from Frame_Work_AICS2.helpers.logging_view import (
    CANCELLED, CONVERTING, PERCENT, LoggingView, choose_log, convert, converted_checks, describe,
    record,
)
from Frame_Work_AICS2.helpers.main_window import (
    angle_unit_buttons, press_angle_unit, selected_angle_units, wait_for_start_screen,
)
from Frame_Work_AICS2.helpers.preferences import ANGLE_UNIT, read_raw, restore
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import reported_identity, start_simulator, stop_simulator

PRODUCT = "OCT3-NS7700T"
RATE = 5  # Hz
LOG_SECONDS = 10  # s: the recorded log the long logs are made of
GARBAGE_BYTES = 64 * 1024
MEDIUM_REPEAT = 60  # copies of the 10 s log: 10 minutes of data
CANCEL_TARGET = 8  # s: the large log's conversion time aimed at
CANCEL_AT = 50  # %: Cancel is pressed at the first read showing at least this
CANCEL_WINDOW = (30, 70)  # %: where the Cancel must have landed for "halfway"
LARGE_MIN = 64 * 1024 * 1024  # bytes: the large log's size at least (the medium log's rate includes the card's read
# delays: 1.6 MB/s measured, against 10 MB/s for a large log)
LARGE_LIMIT = 300 * 1024 * 1024  # bytes: the large log's size at most
CONVERT_TIMEOUT = 120  # s: a long log's conversion


def garbage(seed):
    """Random bytes from ``seed`` (Python's random), and why they cannot be used (None if they can)."""
    data = random.Random(seed).randbytes(GARBAGE_BYTES)
    frames, _, _ = split_frames(data)
    if frames:
        return data, f"{len(frames)} whole frames"
    if nmea_like(data):
        return data, "an NMEA sentence with a right checksum"
    return data, None


def rising(changes):
    """(texts read before the end were only "Converting..." and percents; percents read, in order)."""
    percents = [int(PERCENT.match(p).group(1)) for _, m, p in changes[:-1] if PERCENT.match(p)]
    messages = {m for _, m, _ in changes[:-1] if not m.startswith("(Cancel")}
    return messages <= {CONVERTING}, percents


def main():
    row = Row(
        "GEN-051",
        "CSV export: empty file, garbage file, Cancel",
        "Empty and garbage files give \"Saved <name>.csv (0 rows).\" with a header-only CSV; a large log cancelled "
        "halfway gives \"Cancelled; no CSV file was written.\" and leaves no .csv or .csv.part file.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    saved_unit = read_raw(ANGLE_UNIT)
    big_files = []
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
            log.append(f"Started with {selected_angle_units(buttons)} selected; pressed \"deg\".")
            press_angle_unit(window, buttons, "deg")
        serial, _ = reported_identity(simulator)
        seconds, _ = connect(window, PRODUCT)
        if seconds is None:
            raise RuntimeError(f"\"{connected_text(PRODUCT)}\" not shown after pressing Connect")
        log.append(f"Simulator {PRODUCT} (serial {serial}) at {RATE} Hz; connected in {seconds:.2f} s.")
        view = LoggingView(window, log)
        name, _, _ = record(view, LOG_SECONDS, log)
        recorded = (logs_folder() / name).read_bytes()

        folder = test_folder("GEN-051")
        empty, noise, medium, large = (folder / f"{serial}_{what}.log" for what in ("empty", "garbage", "medium", "large"))
        for path in (empty, noise, medium, large):
            remove_outputs(path)
        empty.write_bytes(b"")
        seed = int(time.time())
        data, problem = garbage(seed)
        while problem:
            log.append(f"Seed {seed} skipped: its bytes hold {problem}.")
            seed += 1
            data, problem = garbage(seed)
        noise.write_bytes(data)
        medium.write_bytes(recorded * MEDIUM_REPEAT)
        big_files += [medium, csv_of(medium), large]
        log.append(f"Made {empty.name} (0 bytes), {noise.name} ({len(data)} random bytes, seed {seed}: random.Random("
                   f"{seed}).randbytes({GARBAGE_BYTES})), {medium.name} ({name} x {MEDIUM_REPEAT} = "
                   f"{medium.stat().st_size} bytes).")

        checks = {}
        for label, path in (("Empty file: ", empty), ("Garbage file: ", noise)):
            chosen, _ = choose_log(view, running.process_id, path)
            done, done_in, _, _ = convert(view)
            log.append(f"{label}chose {path.name} ({describe(chosen, ('Product',))}), Convert: "
                       f"{describe(done, ('csv message', 'Progress'))}"
                       + (f" after {done_in:.2f} s." if done_in is not None else " (did not end)."))
            csv_checks, text = converted_checks(path, PRODUCT, False, done, label)
            log.append(text)
            lines, _ = read_csv(csv_of(path)) if csv_of(path).exists() else ([], [])
            checks.update(csv_checks)
            checks[f"{label}\"Saved {csv_of(path).name} (0 rows).\" and the CSV holds only the header"] = (
                done["csv message"] == f"Saved {csv_of(path).name} (0 rows)." and len(lines) == 1)

        # The medium log: a full conversion, and the conversion rate
        choose_log(view, running.process_id, medium)
        done, medium_in, changes, _ = convert(view, timeout=CONVERT_TIMEOUT)
        only_converting, percents = rising(changes)
        log.append(f"Medium log: Convert: {describe(done, ('csv message', 'Progress'))}"
                   + (f" after {medium_in:.2f} s" if medium_in is not None else " (did not end)")
                   + f"; read on the way: messages {sorted({m for _, m, _ in changes[:-1]})}, percents {percents}.")
        csv_checks, text = converted_checks(medium, PRODUCT, False, done, "Medium log: ")
        log.append(text)
        checks.update(csv_checks)

        # The large log: Cancel halfway
        rate = medium.stat().st_size / medium_in if medium_in else None
        copies = max(LARGE_MIN // len(recorded), int(rate * CANCEL_TARGET / len(recorded)) if rate else 0)
        copies = min(copies, LARGE_LIMIT // len(recorded))
        with large.open("wb") as file:
            for _ in range(copies):
                file.write(recorded)
        log.append(f"Conversion rate {rate / 1e6:.2f} MB/s; made {large.name} ({name} x {copies} = "
                   f"{large.stat().st_size} bytes)." if rate else f"Made {large.name} ({copies} copies).")
        choose_log(view, running.process_id, large)
        before_cancel = time.monotonic()
        done, large_in, changes, cancelled_at = convert(view, timeout=CONVERT_TIMEOUT, cancel_at=CANCEL_AT)
        enabled = view.enabled()
        csv_path, part = csv_of(large), Path(str(csv_of(large)) + ".part")
        cancel_time = next((at for at, m, _ in changes if m.startswith("(Cancel")), None)
        end_time = next((at for at, m, _ in changes if m == CANCELLED), None)
        log.append("Large log: Convert pressed; the card read (s, message, progress):\n" + "\n".join(
            f"  {at:6.2f} s: \"{m}\", \"{p}\"" for at, m, p in changes)
            + f"\nCancel pressed at {cancelled_at} %" + (f", \"{CANCELLED}\" {end_time - cancel_time:.2f} s later"
                                                         if cancel_time is not None and end_time is not None else "")
            + f"; buttons enabled {enabled}; {csv_path.name} " + ("exists" if csv_path.exists() else "absent")
            + f", {part.name} " + ("exists" if part.exists() else "absent") + f" ({time.monotonic() - before_cancel:.1f}"
            " s after Convert).")
        before_end = [change for change in changes if not change[1].startswith("(Cancel") and change[1] != CANCELLED]
        only_converting, percents = rising(before_end + [(0, "", "")])
        checks.update({
            "Large log: before the cancel only \"Converting...\" and a rising \"N %\" were read": (
                only_converting and any(m == CONVERTING for _, m, _ in before_end) and len(percents) >= 2
                and percents == sorted(percents)),
            f"Large log: Cancel pressed while converting, at {CANCEL_WINDOW[0]}-{CANCEL_WINDOW[1]} % (aimed at "
            f"{CANCEL_AT} %)": cancelled_at is not None and CANCEL_WINDOW[0] <= cancelled_at <= CANCEL_WINDOW[1],
            f"Large log: \"{CANCELLED}\" and the progress bar emptied (no percent)": (
                done["csv message"] == CANCELLED and done["Progress"] == ""),
            "Large log: no .csv and no .csv.part file left": not csv_path.exists() and not part.exists(),
            "Large log: after the cancel Convert is enabled and Cancel disabled": (
                enabled["Convert"] and not enabled["Cancel"]),
        })
        log.append("Observation (workbook note): the empty and the garbage file each gave a CSV with only the header "
                   "and \"(0 rows)\", without a warning that the file held no data; to confirm with the team.")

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
            for path in big_files:
                if path.exists():
                    path.unlink()
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
