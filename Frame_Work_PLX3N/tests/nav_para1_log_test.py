"""HW-026..HW-028: Binary sentence parameter test, NAV_PARA1 - a 60 s log and its CSV on RS232 and USB.

Two GUIs run side by side on the PLX3-N: the left one is connected to the RS232 port, the right one to
the USB (UART) port.

Setup (not a row): the left GUI saves Output settings with Output Type Binary on RS232 and UART, NAV_PARA1
at 5 Hz and every other packet OFF (the device keeps the settings, so one save configures both ports; the
values before the change are written to the output of HW-026; nothing is restored). Raw Data Packet View is
opened in both GUIs and must list NAV_PARA1 frames.
Logging: File > Start Log in the left GUI, then in the right GUI 3 s later (a log file is named after the
second it starts in). While both log, the File menu (Start Log / Stop Log) and the Raw Data Packet View of each
GUI are read. Each log is stopped 60 s after its own Start Log click (the clicks are timed: there is one
mouse). Then each GUI's File > Export Log To CSV is used on its own .log file. The .log is the raw frame
stream, so the CSV is checked against the logged frames, byte for byte (layout: helpers/nav_para1.py).
HW-026 (RS232) and HW-027 (USB) check the log of their port: the file, its frames (NAV_PARA1 header, CRC,
60 s +/- 1 s, 5 Hz x the logged time +/- 1 frame, 0.2 s apart), the CSV (one row per frame, the columns and values of every
NAV_PARA1 parameter - Epoch time, Microseconds, INS Status, Hw Status, Euler angles, Heading, Vned, Position -
no blank cell, nothing from other packets), the File menu states and that the Raw Data view lists only
NAV_PARA1. HW-028 compares the two CSVs: in the time both cover they hold the same rows with the same values.
The GUIs stay connected; the .log and .csv files are deleted after the run when every row passed,
and moved to HW TEST REPORT/Logs when a row failed.
If the setup or the logging fails, every row fails with "Setup failed: <reason>" or "Logging failed: <reason>".
A port that is not selected or not present fails every row with "<port> port not connected".
"""

import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import log_csv, nav_para1, raw_data, settings_save, view_checks
from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.dual_gui import close_guis, launch_two_guis
from Frame_Work_PLX3N.helpers.scenario_runner import (
    Row,
    ensure_ports_selected,
    resolve_ports,
    summarize,
    write_rows,
)
from Frame_Work_PLX3N.helpers.two_gui_raw_view import (
    OUTPUT_TAB,
    RAW_DATA_VIEW,
    SAVE_BUTTON,
    SAVED_STATUS,
    connect_guis,
)
from Frame_Work_PLX3N.helpers.ui_helpers import dialogs


LOG_SECONDS = 60  # each log runs this long from its own Start Log click
START_GAP_SECONDS = 3  # between the two Start Log clicks: the log file is named after the second it starts in
STOP_PREP_SECONDS = 10  # the Stop Log menu is opened this long before the log is due to stop (opening it and finding the item takes ~5 s)
RATE = "5"  # Hz of NAV_PARA1
RATE_HZ = int(RATE)
RATE_OFF = "OFF"
TIME_TOLERANCE_SECONDS = 1  # the log runs LOG_SECONDS +/- 1 s
MEASURED_COUNT_TOLERANCE = 1  # frames: the .log holds RATE_HZ x the measured log time +/- 1 frame
PERIOD_TOLERANCE = 0.01  # seconds a step between two rows may differ from 1 / RATE_HZ
OVERLAP_MIN_SECONDS = 50  # the two logs cover this long together (they start START_GAP_SECONDS apart)
PACKET_TIMEOUT = 20  # seconds for NAV_PARA1 to be listed in the Raw Data views
LOG_FILE_TIMEOUT = 5  # seconds for the .log file to appear after Start Log
SHOWN_MISMATCHES = 5  # mismatching rows listed in the output

NMEA_PACKETS = ("Gpgga", "Gprmc", "Aoatt", "Aovel", "Aosts", "Aosen", "Aogps")
BINARY_PACKETS = ("NavPara1", "NavPara2", "SensPara", "GpsPara", "PureIns", "ExtdGpsPara")
OUTPUT_STEPS = [
    {"rs232OpTypeCb": "Binary", "uartOpTypeCb": "Binary"},
    {
        f"{port}{packet}Cb": RATE if packet == "NavPara1" else RATE_OFF
        for port in ("rs232", "uart")
        for packet in BINARY_PACKETS
    },
]
OUTPUT_BEFORE_BOXES = ("rs232OpTypeCb", "uartOpTypeCb") + tuple(
    f"{port}{packet}Cb" for port in ("rs232", "uart") for packet in NMEA_PACKETS + BINARY_PACKETS
)
LOGGING = {"Start Log": False, "Stop Log": True, "Export Log To CSV": True}  # File menu while a log runs
IDLE = {"Start Log": True, "Stop Log": False, "Export Log To CSV": True}  # File menu with no log running


class RowFailure(Exception):
    """A step the rows depend on failed; the message is the reason."""


@dataclass(eq=False)
class Capture:
    """One GUI's part of the session: its Raw Data view, its log and its CSV."""

    label: str  # "RS232" or "USB"
    gui: object
    port: str
    saved_status: str = ""  # status bar of the GUI that saved the Output settings, right after the save
    raw_pane: object = None
    raw_listed_after: float = None  # seconds until NAV_PARA1 was first listed
    raw_during: tuple = None  # (counts, others) of the Raw Data view while logging
    started: float = None  # time.monotonic() after the Start Log click
    stopped: float = None
    log_path: Path = None
    log_size: int = None
    states_during: dict = None
    states_after: dict = None
    csv_path: Path = None
    export_error: str = ""
    dialogs_after: list = field(default_factory=list)
    connected: tuple = (False, "not read")
    frames: list = field(default_factory=list)
    table: object = None

    @property
    def title(self):
        return f"{self.gui.name} GUI - {self.label} ({self.port})"


def build():
    rs232 = (
        "With the RS232 port set to Binary and only NAV_PARA1 enabled at 5 Hz, a 60 s log started in the GUI on the "
        "RS232 port runs 60 s +/- 1 s and holds 5 Hz x the logged time of NAV_PARA1 frames (+/- 1 frame, about 300), 0.2 s apart; Export Log To CSV gives a CSV with one row per "
        "frame and a column for every NAV_PARA1 parameter (Epoch time, Microseconds, INS Status, Hw Status, Euler "
        "angles, Heading, Vned, Position) holding the value the frame carried; no other packet is logged and the Raw "
        "Data Packet View lists only NAV_PARA1."
    )
    return {
        1: Row("HW-026", "Binary sentence parameter test: NAV_PARA1 log and CSV on RS232", rs232),
        2: Row("HW-027", "Binary sentence parameter test: NAV_PARA1 log and CSV on USB", rs232.replace("RS232", "USB")),
        3: Row(
            "HW-028",
            "Binary sentence parameter test: NAV_PARA1 CSVs of RS232 and USB agree",
            "The two GUIs logged at the same time: in the time both logs cover, the RS232 CSV and the USB CSV hold the "
            "same rows (every frame is in both) and the same values in every column.",
        ),
    }


# --- Helpers ----------------------------------------------------------------------------------
def reason(error):
    return str(error) if isinstance(error, RowFailure) else f"{type(error).__name__}: {error}"


def sleep_until(moment):
    """Wait until ``time.monotonic()`` reaches ``moment``."""
    while (remaining := moment - time.monotonic()) > 0:
        time.sleep(min(remaining, 0.5))


def finish(row, log, check_dict, details):
    """Report the named checks; a failing row says which ones failed."""
    passed, text = checks.report_checks(check_dict, details)
    log.append(text)
    row.finish(passed, "\n\n".join(log))
    if not passed:
        row.remarks = "Failed: " + "; ".join(name for name, ok in check_dict.items() if not ok) + "."


def fail_all(rows, remarks, output):
    for row in rows.values():
        row.fail(remarks, output)


def connection_state(gui):
    """``(connected, text)``: Disconnect button enabled, status LED green."""
    button = checks.toolbar_button(gui.window, checks.DISCONNECT_BUTTON_HELP_TEXTS)
    enabled = button is not None and button.is_enabled()
    status = checks.get_field_text(gui.controls, "device_status") or "empty"
    indicator = checks.get_indicator_state(gui.window, gui.controls)
    return enabled and indicator == "green", (
        f"Disconnect button {'enabled' if enabled else 'not enabled'}, LED {indicator}, status '{status}'"
    )


def menu_text(states):
    return ", ".join(f"{item} {'enabled' if enabled else 'disabled'}" for item, enabled in states.items())


# --- Setup and logging ------------------------------------------------------------------------
def setup(guis, ports, captures, log):
    """Connect both GUIs, save NAV_PARA1 only on both ports, open the Raw Data views."""
    if not connect_guis(guis, ports, log):
        raise RowFailure("A GUI did not connect.")
    saved = settings_save.save_tab(
        guis[0], OUTPUT_TAB, OUTPUT_STEPS, SAVE_BUTTON, SAVED_STATUS, OUTPUT_BEFORE_BOXES, log
    )
    if not saved:
        raise RowFailure(f"The Output settings were not saved (status bar did not show '{SAVED_STATUS}').")
    saved_status = checks.get_field_text(guis[0].controls, "device_status")
    for capture in captures:
        capture.saved_status = saved_status
        connected, text = connection_state(capture.gui)
        log.append(f"{capture.title} after the save: {text}.")
        if not connected:
            raise RowFailure(f"{capture.title} is not connected after the save ({text}).")

    panes = {}
    for capture in captures:
        capture.raw_pane = panes[capture.title] = view_checks.open_view(capture.gui.window, *RAW_DATA_VIEW)
    results = raw_data.wait_for_packets(panes, nav_para1.RAW_PACKETS, timeout=PACKET_TIMEOUT)
    for capture in captures:
        first_seen, others = results[capture.title]
        capture.raw_listed_after = first_seen["NAV_PARA1"]
        listed = "not listed" if capture.raw_listed_after is None else f"first listed after {capture.raw_listed_after:.1f} s"
        log.append(f"{capture.title}: Raw Data Packet View, NAV_PARA1 {listed}; other frames seen: {others or 'none'}.")


def stop_leftover_logs(captures):
    """After an error: stop a log that is still running, so no GUI is left logging."""
    for capture in captures:
        if capture.started is not None and capture.stopped is None:
            try:
                capture.stopped = log_csv.stop_log_at(capture.gui.window, 0)
            except Exception as error:
                print(f"[WARN] Could not stop the log of {capture.title}: {reason(error)}", flush=True)


def capture_logs(captures, log):
    """Both GUIs log for LOG_SECONDS (left first), then each exports its .log to a CSV."""
    try:
        for index, capture in enumerate(captures):
            if index:
                sleep_until(captures[index - 1].started + START_GAP_SECONDS)
            before = log_csv.snapshot("*.log")
            capture.started = log_csv.start_log(capture.gui.window)
            capture.log_path = log_csv.wait_new_file("*.log", before, LOG_FILE_TIMEOUT)
        for capture in captures:
            capture.states_during = log_csv.menu_states(capture.gui.window)
        for capture in captures:
            capture.raw_during = raw_data.count_packets(raw_data.raw_text(capture.raw_pane), nav_para1.RAW_PACKETS)

        for capture in captures:
            sleep_until(capture.started + LOG_SECONDS - STOP_PREP_SECONDS)
            capture.stopped = log_csv.stop_log_at(capture.gui.window, capture.started + LOG_SECONDS)
    finally:
        stop_leftover_logs(captures)

    origin = captures[0].started
    for capture in captures:
        name = capture.log_path.name if capture.log_path else "no .log file appeared"
        log.append(
            f"{capture.title}: Start Log at +{capture.started - origin:.1f} s, Stop Log at "
            f"+{capture.stopped - origin:.1f} s: logged {capture.stopped - capture.started:.2f} s; file {name}."
        )
        if capture.log_path:
            capture.log_size = log_csv.wait_complete(capture.log_path)
    for capture in captures:
        capture.states_after = log_csv.menu_states(capture.gui.window)
    for capture in captures:
        if capture.log_path is None:
            continue
        try:
            capture.csv_path = log_csv.export_csv(capture.gui.window, capture.log_path)
        except Exception as error:
            capture.export_error = reason(error)
        capture.dialogs_after = [(window.window_text() or "").strip() for window in dialogs(capture.gui.app, capture.gui.window)]
        csv_name = capture.csv_path.name if capture.csv_path else f"no CSV ({capture.export_error or 'none appeared'})"
        log.append(f"{capture.title}: Export Log To CSV: {csv_name}.")
    for capture in captures:
        capture.connected = connection_state(capture.gui)


# --- Analysis ---------------------------------------------------------------------------------
def first_lines(lines, label="mismatching"):
    shown = lines[:SHOWN_MISMATCHES]
    return [f"  {line}" for line in shown] + (
        [f"  ... and {len(lines) - SHOWN_MISMATCHES} more {label}"] if len(lines) > SHOWN_MISMATCHES else []
    )


def table_checks(capture, details):
    """Checks of the exported CSV against the frames of the .log it was made from."""
    table, frames = capture.table, capture.frames
    result = {}
    columns_ok = True
    for parameter, columns in nav_para1.PARAMETER_COLUMNS.items():
        missing = table.missing(columns)
        columns_ok = columns_ok and not missing
        result[f"{parameter} is logged (column {', '.join(columns)})"] = not missing
        if missing:
            details.append(f"{parameter}: column(s) missing: {missing}")
        elif table.rows:
            def shown(row):
                return ", ".join(f"{name} {row[table.index(name)]}" for name in columns)

            details.append(f"{parameter}: first row {shown(table.rows[0])}; last row {shown(table.rows[-1])}")
    details.append(f"CSV: {len(table.rows)} rows x {len(table.header)} columns; frames in the .log: {len(frames)}.")

    blank, ragged = nav_para1.blank_or_ragged(table)
    result["no cell is empty and every row has as many cells as the header"] = blank == 0 and not ragged
    details.append(f"empty cells: {blank}; rows with a wrong cell count: {ragged[:SHOWN_MISMATCHES] or 'none'}")
    result["the CSV has one row per logged frame"] = len(table.rows) == len(frames)

    values_name = "every CSV row has the values of its logged frame (Epoch time ... Position)"
    period_name = f"the rows are {1 / RATE_HZ:.1f} s apart +/- {PERIOD_TOLERANCE} s (no frame lost)"
    other_name = "the columns of the other packets stay 0 in every row (nothing else was logged)"
    if not columns_ok:
        details.append("Values, time steps and other columns were not checked: a NAV_PARA1 column is missing.")
        result.update({values_name: False, period_name: False, other_name: False})
        return result

    mismatches = [
        f"row {number}: {problem}"
        for number, (frame, row) in enumerate(zip(frames, table.rows), start=1)
        for problem in nav_para1.compare_row(nav_para1.decode(frame), table, row)
    ]
    result[values_name] = not mismatches and len(table.rows) == len(frames)
    details.append(f"{min(len(frames), len(table.rows))} rows compared with their frames; mismatches: {len(mismatches)}")
    details.extend(first_lines(mismatches))

    try:
        smallest, largest, bad = nav_para1.period_problems(nav_para1.timeline(table), 1 / RATE_HZ, PERIOD_TOLERANCE)
        result[period_name] = not bad and smallest is not None
        details.append(f"time step between rows: smallest {smallest}, largest {largest}; off-period steps: {len(bad)}")
        details.extend(first_lines([f"step {number}: {step:.3f} s" for number, step in bad], "off-period steps"))
    except (ValueError, IndexError) as error:
        result[period_name] = False
        details.append(f"The time stamps could not be read: {type(error).__name__}: {error}")

    nonzero = nav_para1.foreign_nonzero(table)
    result[other_name] = not nonzero
    details.append(f"columns of other packets that are not 0: {nonzero or 'none'} (Speed is computed from VN and VE)")
    return result


def analyse(capture):
    """``(checks, details)`` of one port's log, CSV, File menu and Raw Data view."""
    result, details = {}, []
    interval = capture.stopped - capture.started
    expected = LOG_SECONDS * RATE_HZ
    if capture.log_path:
        capture.frames, extra = nav_para1.read_frames(capture.log_path)
    else:
        extra = 0
    frames = capture.frames
    problems = nav_para1.frame_problems(frames)

    result[f"status bar showed '{SAVED_STATUS}' after the Output settings were saved"] = capture.saved_status == SAVED_STATUS
    details.append(f"status bar after the save: '{capture.saved_status}'")
    result["Raw Data Packet View listed NAV_PARA1 after the save"] = capture.raw_listed_after is not None
    counts, others = capture.raw_during
    result["Raw Data Packet View lists NAV_PARA1 and no other packet while logging"] = counts["NAV_PARA1"] > 0 and not others
    details.append(f"Raw Data Packet View while logging: {counts['NAV_PARA1']} NAV_PARA1 lines; other frames: {others or 'none'}")
    result["File menu while logging: Start Log disabled, Stop Log enabled"] = capture.states_during == LOGGING
    result["File menu after stopping: Start Log enabled, Stop Log disabled"] = capture.states_after == IDLE
    details.append(f"File menu while logging: {menu_text(capture.states_during)}; after stopping: {menu_text(capture.states_after)}")

    result["Start Log created a .log file"] = capture.log_path is not None
    result["the .log holds only whole NAV_PARA1 frames with a valid CRC"] = bool(frames) and not extra and not problems
    details.append(f".log: {capture.log_size} bytes = {len(frames)} frames of {nav_para1.FRAME_SIZE} bytes, {extra} bytes left over")
    details.extend(first_lines(problems, "bad frames"))
    result[f"the log ran {LOG_SECONDS} s +/- {TIME_TOLERANCE_SECONDS} s (measured from the Start Log to the Stop Log click)"] = (
        abs(interval - LOG_SECONDS) <= TIME_TOLERANCE_SECONDS
    )
    expected_now = RATE_HZ * interval
    result[f"the .log holds 5 Hz x the measured time +/- {MEASURED_COUNT_TOLERANCE} frame"] = (
        abs(len(frames) - expected_now) <= MEASURED_COUNT_TOLERANCE
    )
    details.append(f"logged {interval:.2f} s: {len(frames)} frames; expected {expected} (nominal) / {expected_now:.1f} (measured time)")

    result["Export Log To CSV created the .csv next to the .log"] = capture.csv_path is not None
    result["no dialog was left open after the export"] = not capture.dialogs_after
    if capture.export_error:
        details.append(f"Export error: {capture.export_error}")
    if capture.dialogs_after:
        details.append(f"Dialogs open after the export: {capture.dialogs_after}")
    if capture.csv_path is not None:
        try:
            capture.table = nav_para1.Table(capture.csv_path)
        except Exception as error:
            details.append(f"The CSV could not be read: {reason(error)}")
        else:
            result.update(table_checks(capture, details))
    result["the GUI is still connected after logging and exporting"] = capture.connected[0]
    details.append(f"{capture.title} at the end: {capture.connected[1]}.")
    return result, details


def cross_check(first, second):
    """``(checks, details)`` comparing the two CSVs in the time both cover."""
    result, details = {}, []
    result["the two logs are different files"] = first.log_path is not None and first.log_path != second.log_path
    result["the two CSVs have the same columns"] = first.table.header == second.table.header
    compared = nav_para1.compare_tables(first.table, second.table)
    result[f"the two logs cover at least {OVERLAP_MIN_SECONDS} s together"] = compared["seconds"] >= OVERLAP_MIN_SECONDS
    details.append(f"common time {compared['seconds']:.1f} s; rows in both: {compared['common']}")
    result[f"every row in the common time is in the {first.label} CSV"] = not compared["first_missing"]
    result[f"every row in the common time is in the {second.label} CSV"] = not compared["second_missing"]
    for capture, missing in ((first, compared["first_missing"]), (second, compared["second_missing"])):
        if missing:
            details.append(f"missing from the {capture.label} CSV: {len(missing)} rows, first {missing[0]}")
    result["rows with the same time stamp have the same values in every column"] = compared["common"] > 0 and not compared["different"]
    details.append(f"rows that differ: {len(compared['different'])}")
    details.extend(first_lines([f"{key}: {columns or 'cell count'}" for key, columns in compared["different"]], "differing rows"))
    result["both GUIs are still connected"] = first.connected[0] and second.connected[0]
    return result, details


def run_session(guis, ports, rows):
    captures = [Capture("RS232", guis[0], ports["RS232"][0]), Capture("USB", guis[1], ports["USB"][0])]
    setup_log, session_log = [], []
    try:
        setup(guis, ports, captures, setup_log)
    except Exception as error:
        fail_all(rows, f"Setup failed: {reason(error)}", "\n\n".join(setup_log + [reason(error)]))
        return
    try:
        capture_logs(captures, session_log)
    except Exception as error:
        fail_all(rows, f"Logging failed: {reason(error)}", "\n\n".join(setup_log + session_log + [reason(error)]))
        return

    for capture, row, shared in ((captures[0], rows[1], setup_log), (captures[1], rows[2], [])):
        try:
            check_dict, details = analyse(capture)
            finish(row, shared + session_log, check_dict, details)
        except Exception as error:
            row.fail("Test did not complete.", "\n\n".join(shared + session_log + [reason(error)]))
    try:
        if any(capture.table is None for capture in captures):
            missing = [capture.label for capture in captures if capture.table is None]
            rows[3].fail(f"No CSV to compare ({' and '.join(missing)}).", "No readable CSV from: " + ", ".join(missing))
        else:
            check_dict, details = cross_check(*captures)
            finish(rows[3], [], check_dict, details)
    except Exception as error:
        rows[3].fail("Test did not complete.", reason(error))


def main():
    rows = build()
    if not ensure_ports_selected():
        return 1

    guis, fatal_error = (), None
    logs_before = {}
    try:
        ports = resolve_ports()
        missing = [label for label, (_, problem) in ports.items() if problem is not None]
        if missing:
            for label in missing:
                print(f"[FAIL] {ports[label][1]}", flush=True)
            noun = "port" if len(missing) == 1 else "ports"
            fail_all(
                rows,
                f"{' and '.join(missing)} {noun} not connected.",
                "\n".join(ports[label][1] for label in missing),
            )
        else:
            logs_before = {"*.log": log_csv.snapshot("*.log"), "*.csv": log_csv.snapshot("*.csv")}
            guis = launch_two_guis()
            run_session(guis, ports, rows)
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        print(f"[ERROR] {fatal_error}", flush=True)
        for row in rows.values():
            if not row.done:
                row.fail("Test did not complete.", fatal_error)
    finally:
        try:
            write_rows({row.test_case_id: row for row in rows.values()}, fatal_error)
        finally:
            close_guis(*guis)
            made = [
                path for pattern, before in logs_before.items() for path in log_csv.snapshot(pattern) if path not in before
            ]
            if made and fatal_error is None and all(row.passed for row in rows.values()):
                deleted = log_csv.delete(made)
                print(f"[INFO] All rows passed: deleted {len(deleted)} of {len(made)} log / CSV files.", flush=True)
            elif made:
                moved = log_csv.archive(made)
                print(f"[INFO] A row failed: moved {len(moved)} log / CSV files to {log_csv.ARCHIVE_DIR}.", flush=True)
    return summarize({row.test_case_id: row for row in rows.values()})


if __name__ == "__main__":
    raise SystemExit(main())
