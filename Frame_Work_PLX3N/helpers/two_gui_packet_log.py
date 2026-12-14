"""Two GUIs log ONE binary packet for 60 s at the same time, then each exports its .log to a CSV.

The flow of nav_para1_log_test.py for any other binary packet. Left GUI on RS232, right GUI on USB (UART). The left
GUI saves Output Type Binary on both ports with only the packet of the ``Spec`` at 5 Hz (every other packet OFF) and
both open the Raw Data Packet View. File > Start Log in the left GUI, 3 s later in the right one; each log is stopped
60 s after its own Start Log click. Then each GUI exports its .log to a CSV. Three rows: the RS232 log, the USB log
(the .log, the CSV against the logged frames, the File menu, the Raw Data view) and the two CSVs against each other.

What the CSV holds for each packet was read from a real log of that packet (tools/probe_packet_log.py): the CSV has
a row per frame, the columns of the packet carry the frame's values printed with a fixed number of decimals (angles
and so on as the decoder returns them), INS Date / INS Time / Micro seconds carry the frame's time stamp (EXT_GPS_PARA
has none: they stay 0/0/0, 0:0:0, 0), and every other column stays 0.
"""

import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from Frame_Work_PLX3N.helpers import (
    binary_log,
    log_csv,
    nav_para1,
    packet_frames,
    packet_log,
    raw_data,
    settings_save,
    view_checks,
)
from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.dual_gui import close_guis, launch_two_guis
from Frame_Work_PLX3N.helpers.packet_log import RowFailure, finish, first_lines, menu_text, reason, sleep_until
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
STOP_PREP_SECONDS = 10  # the Stop Log menu is opened this long before the log is due to stop (measured: ~6 s to open it and find the item with two GUIs)
RATE = "5"  # Hz of the packet
RATE_HZ = int(RATE)
RATE_OFF = "OFF"
TIME_TOLERANCE_SECONDS = 1  # the log runs LOG_SECONDS +/- 1 s
MEASURED_COUNT_TOLERANCE = 1  # frames: the .log holds RATE_HZ x the measured log time +/- 1 frame
PERIOD_TOLERANCE = 0.01  # seconds a step between two rows may differ from 1 / RATE_HZ
OVERLAP_MIN_SECONDS = 50  # the two logs cover this long together (they start START_GAP_SECONDS apart)
SHIFT_SLACK_ROWS = 3  # rows: a packet without time stamp is matched between the two CSVs this far from the click gap
PACKET_TIMEOUT = 20  # seconds for the packet to be listed in the Raw Data views
LOG_FILE_TIMEOUT = 5  # seconds for the .log file to appear after Start Log
ROW_TOLERANCE = 1e-15  # relative: a printed number is the nearest double of a decimal, not the double itself
ZERO_TIME = {"INS Date": "0/0/0", "INS Time": "0:0:0", "Micro seconds": "0"}  # the CSV of a frame without time stamp
TIME_COLUMNS = tuple(ZERO_TIME)

NMEA_PACKETS = packet_log.NMEA_PACKETS
BINARY_BOXES = tuple(packet_log.BOXES.values())
OUTPUT_BEFORE_BOXES = ("rs232OpTypeCb", "uartOpTypeCb") + tuple(
    f"{port}{name}Cb" for port in ("rs232", "uart") for name in NMEA_PACKETS + BINARY_BOXES
)
LOGGING = packet_log.LOGGING  # File menu while a log runs
IDLE = {"Start Log": True, "Stop Log": False, "Export Log To CSV": True}  # File menu with no log running


@dataclass(frozen=True)
class Spec:
    """One packet's log test: which frame fields are in which CSV columns."""

    packet: str  # binary_log.PACKETS name
    ids: tuple  # test case ids: RS232, USB, the two CSVs
    size: int  # bytes of one frame
    decode: Callable  # frame bytes -> {key: value}
    parameters: str  # the packet's parameters in words, for the expected output
    numbers: tuple  # (CSV column, decoded key): the value is printed with its own number of decimals
    hexes: tuple = ()  # (CSV column, decoded key, mask): printed as 0x..., the frame's value & mask
    unchecked: tuple = ()  # CSV columns the packet fills whose value is not compared (what they show is unknown)
    timed: bool = True  # the frame has an epoch and microseconds

    @property
    def columns(self):
        """Every CSV column the packet fills."""
        data = [name for name, *_ in self.numbers + self.hexes] + list(self.unchecked)
        return tuple(TIME_COLUMNS if self.timed else ()) + tuple(data)

    @property
    def raw_packets(self):
        header_hex = next(key for key, value in binary_log.HEADERS.items() if value == self.packet)
        header = " ".join(header_hex[i : i + 2] for i in range(0, len(header_hex), 2))
        return packet_frames.raw_packets(self.packet, header)


@dataclass(eq=False)
class Capture:
    """One GUI's part of the session: its Raw Data view, its log and its CSV."""

    label: str  # "RS232" or "USB"
    gui: object
    port: str
    saved_status: str = ""  # status bar of the GUI that saved the Output settings, right after the save
    raw_pane: object = None
    raw_listed_after: float = None  # seconds until the packet was first listed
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
    frames: list = field(default_factory=list)  # binary_log.Frame
    skipped: int = 0
    extra: int = 0
    table: object = None

    @property
    def title(self):
        return f"{self.gui.name} GUI - {self.label} ({self.port})"


def build(spec):
    packet = spec.packet
    spacing = ", 0.2 s apart" if spec.timed else ""
    port = (
        f"With the RS232 port set to Binary and only {packet} enabled at {RATE_HZ} Hz, a {LOG_SECONDS} s log started in the GUI "
        f"on the RS232 port runs {LOG_SECONDS} s +/- {TIME_TOLERANCE_SECONDS} s and holds {RATE_HZ} Hz x the logged time of "
        f"{packet} frames (+/- {MEASURED_COUNT_TOLERANCE} frame, about {LOG_SECONDS * RATE_HZ}){spacing}; Export Log To CSV gives a "
        f"CSV with one row per frame and a column for every {packet} parameter ({spec.parameters}) holding the value the "
        f"frame carried; no other packet is logged and the Raw Data Packet View lists only {packet}."
    )
    if spec.timed:
        cross = (
            "The two GUIs logged at the same time: in the time both logs cover, the RS232 CSV and the USB CSV hold the "
            "same rows (every frame is in both) and the same values in every column."
        )
    else:
        cross = (
            f"The two GUIs logged at the same time: {packet} has no time stamp, so the rows are matched by position (the "
            "two logs start a few seconds apart); in the rows both cover the RS232 CSV and the USB CSV hold the same "
            "values in every column."
        )
    name = f"Binary sentence parameter test: {packet}"
    return [
        Row(spec.ids[0], f"{name} log and CSV on RS232", port),
        Row(spec.ids[1], f"{name} log and CSV on USB", port.replace("RS232", "USB")),
        Row(spec.ids[2], f"{name} CSVs of RS232 and USB agree", cross),
    ]


# --- Helpers ----------------------------------------------------------------------------------
def output_steps(packet):
    box = packet_log.BOXES[packet]
    return [
        {"rs232OpTypeCb": "Binary", "uartOpTypeCb": "Binary"},
        {f"{port}{name}Cb": RATE if name == box else RATE_OFF for port in ("rs232", "uart") for name in BINARY_BOXES},
    ]


def connection_state(gui):
    """``(connected, text)``: Disconnect button enabled, status LED green."""
    button = checks.toolbar_button(gui.window, checks.DISCONNECT_BUTTON_HELP_TEXTS)
    enabled = button is not None and button.is_enabled()
    status = checks.get_field_text(gui.controls, "device_status") or "empty"
    indicator = checks.get_indicator_state(gui.window, gui.controls)
    return enabled and indicator == "green", (
        f"Disconnect button {'enabled' if enabled else 'not enabled'}, LED {indicator}, status '{status}'"
    )


# --- Setup and logging ------------------------------------------------------------------------
def setup(spec, guis, ports, captures, log):
    """Connect both GUIs, save the packet only on both ports, open the Raw Data views."""
    if not connect_guis(guis, ports, log):
        raise RowFailure("A GUI did not connect.")
    saved = settings_save.save_tab(
        guis[0], OUTPUT_TAB, output_steps(spec.packet), SAVE_BUTTON, SAVED_STATUS, OUTPUT_BEFORE_BOXES, log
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
    results = raw_data.wait_for_packets(panes, spec.raw_packets, timeout=PACKET_TIMEOUT)
    for capture in captures:
        first_seen, others = results[capture.title]
        capture.raw_listed_after = first_seen[spec.packet]
        listed = "not listed" if capture.raw_listed_after is None else f"first listed after {capture.raw_listed_after:.1f} s"
        log.append(f"{capture.title}: Raw Data Packet View, {spec.packet} {listed}; other frames seen: {others or 'none'}.")


def stop_leftover_logs(captures):
    """After an error: stop a log that is still running, so no GUI is left logging."""
    for capture in captures:
        if capture.started is not None and capture.stopped is None:
            try:
                capture.stopped = log_csv.stop_log_at(capture.gui.window, 0)
            except Exception as error:
                print(f"[WARN] Could not stop the log of {capture.title}: {reason(error)}", flush=True)


def capture_logs(spec, captures, log):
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
            capture.raw_during = raw_data.count_packets(raw_data.raw_text(capture.raw_pane), spec.raw_packets)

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
def compare_row(spec, values, table, row):
    """Where a CSV row differs from the frame it was exported from (``values`` = ``spec.decode(frame)``)."""
    problems = []

    def cell(name):
        return row[table.index(name)].strip()

    try:
        if spec.timed:
            date = tuple(int(part) for part in cell("INS Date").split("/"))
            clock = tuple(int(part) for part in cell("INS Time").split(":"))
            moment = time.gmtime(values["epoch"])
            year = moment.tm_year % 100
            if clock != (moment.tm_hour, moment.tm_min, moment.tm_sec) or date not in (
                (moment.tm_mday, moment.tm_mon, year),
                (moment.tm_mon, moment.tm_mday, year),
            ):
                problems.append(f"epoch time: CSV {cell('INS Date')} {cell('INS Time')}, frame {values['epoch']} s (UTC)")
            if int(cell("Micro seconds")) != values["micro"]:
                problems.append(f"Micro seconds: CSV {cell('Micro seconds')}, frame {values['micro']}")
        for name, key, mask in spec.hexes:
            if int(cell(name), 16) != values[key] & mask:
                problems.append(f"{name}: CSV {cell(name)}, frame 0x{values[key] & mask:X}")
        for name, key in spec.numbers:
            text = cell(name)
            shown, expected = float(text), values[key]
            allowed = 0.5 * 10 ** -len(text.partition(".")[2]) + abs(expected) * ROW_TOLERANCE  # half a unit of the last decimal
            if not (math.isnan(shown) and math.isnan(expected)) and not abs(shown - expected) <= allowed:
                problems.append(f"{name}: CSV {text}, frame {expected:.8g}")
    except (ValueError, IndexError) as error:
        problems.append(f"a cell could not be read ({type(error).__name__}: {error})")
    return problems


def table_checks(spec, capture, details):
    """Checks of the exported CSV against the frames of the .log it was made from."""
    table = capture.table
    frames = [frame for frame in capture.frames if frame.name == spec.packet]
    result = {}
    missing = table.missing(spec.columns)
    result[f"the CSV has the {len(spec.columns)} columns of {spec.packet}"] = not missing
    details.append(f"CSV: {len(table.rows)} rows x {len(table.header)} columns; frames in the .log: {len(frames)}; columns missing: {missing or 'none'}")
    if not missing and table.rows:
        def shown(row):
            return ", ".join(f"{name} {row[table.index(name)]}" for name in spec.columns)

        details.append(f"first row {shown(table.rows[0])}")
        details.append(f"last row {shown(table.rows[-1])}")
    if spec.unchecked:
        details.append(f"Not compared with the frame (what the column shows is unknown): {', '.join(spec.unchecked)}")

    blank, ragged = nav_para1.blank_or_ragged(table)
    result["no cell is empty and every row has as many cells as the header"] = blank == 0 and not ragged
    details.append(f"empty cells: {blank}; rows with a wrong cell count: {ragged[:packet_log.SHOWN] or 'none'}")
    result["the CSV has one row per logged frame"] = len(table.rows) == len(frames)

    values_name = f"every CSV row has the values of its logged frame ({spec.packet} parameters)"
    period_name = f"the rows are {1 / RATE_HZ:.1f} s apart +/- {PERIOD_TOLERANCE} s (no frame lost)"
    time_name = "the rows carry no time stamp (INS Date 0/0/0, INS Time 0:0:0, Micro seconds 0): the packet has none"
    other_name = "the columns of the other packets stay 0 in every row (nothing else was logged)"
    if missing:
        details.append("Values, time steps and other columns were not checked: a column is missing.")
        result.update({values_name: False, period_name if spec.timed else time_name: False, other_name: False})
        return result

    mismatches = [
        f"row {number}: {problem}"
        for number, (frame, row) in enumerate(zip(frames, table.rows), start=1)
        for problem in compare_row(spec, spec.decode(frame.data), table, row)
    ]
    result[values_name] = not mismatches and len(table.rows) == len(frames)
    details.append(f"{min(len(frames), len(table.rows))} rows compared with their frames; mismatches: {len(mismatches)}")
    details.extend(first_lines(mismatches))

    if spec.timed:
        try:
            smallest, largest, bad = nav_para1.period_problems(nav_para1.timeline(table), 1 / RATE_HZ, PERIOD_TOLERANCE)
            result[period_name] = not bad and smallest is not None
            details.append(f"time step between rows: smallest {smallest}, largest {largest}; off-period steps: {len(bad)}")
            details.extend(first_lines([f"step {number}: {step:.3f} s" for number, step in bad], "off-period steps"))
        except (ValueError, IndexError) as error:
            result[period_name] = False
            details.append(f"The time stamps could not be read: {type(error).__name__}: {error}")
    else:
        wrong = {
            name: sum(1 for row in table.rows if row[table.index(name)].strip() != zero)
            for name, zero in ZERO_TIME.items()
        }
        result[time_name] = bool(table.rows) and not any(wrong.values())
        details.append(f"rows whose time columns are not the zero time stamp: {wrong}")

    own = set(spec.columns) | set(nav_para1.DERIVED_COLUMNS) | (set() if spec.timed else set(TIME_COLUMNS))
    nonzero = nav_para1.foreign_nonzero(table, own=own)
    result[other_name] = not nonzero
    details.append(f"columns of other packets that are not 0: {nonzero or 'none'} (Speed is computed from VN and VE)")
    return result


def analyse(spec, capture):
    """``(checks, details)`` of one port's log, CSV, File menu and Raw Data view."""
    result, details = {}, []
    packet = spec.packet
    interval = capture.stopped - capture.started
    if capture.log_path:
        capture.frames, capture.skipped, capture.extra = binary_log.parse(capture.log_path)
    frames = capture.frames
    foreign = [frame.name for frame in frames if frame.name != packet]
    bad_crc = [number for number, frame in enumerate(frames, start=1) if not frame.crc_ok]
    wrong_size = [number for number, frame in enumerate(frames, start=1) if len(frame.data) != spec.size]

    result[f"status bar showed '{SAVED_STATUS}' after the Output settings were saved"] = capture.saved_status == SAVED_STATUS
    details.append(f"status bar after the save: '{capture.saved_status}'")
    result[f"Raw Data Packet View listed {packet} after the save"] = capture.raw_listed_after is not None
    counts, others = capture.raw_during
    result[f"Raw Data Packet View lists {packet} and no other packet while logging"] = counts[packet] > 0 and not others
    details.append(f"Raw Data Packet View while logging: {counts[packet]} {packet} lines; other frames: {others or 'none'}")
    result["File menu while logging: Start Log disabled, Stop Log enabled"] = capture.states_during == LOGGING
    result["File menu after stopping: Start Log enabled, Stop Log disabled"] = capture.states_after == IDLE
    details.append(f"File menu while logging: {menu_text(capture.states_during)}; after stopping: {menu_text(capture.states_after)}")

    result["Start Log created a .log file"] = capture.log_path is not None
    result[f"the .log holds only whole {packet} frames ({spec.size} bytes) with a valid CRC"] = (
        bool(frames) and not capture.extra and not capture.skipped and not foreign and not bad_crc and not wrong_size
    )
    details.append(
        f".log: {capture.log_size} bytes = {len(frames)} frames of {spec.size} bytes, {capture.extra} bytes left over, "
        f"{capture.skipped} bytes skipped; frames of other packets: {sorted(set(foreign)) or 'none'}"
    )
    details.extend(first_lines([f"frame {number}: CRC wrong" for number in bad_crc] + [f"frame {number}: size not {spec.size}" for number in wrong_size], "bad frames"))
    result[f"the log ran {LOG_SECONDS} s +/- {TIME_TOLERANCE_SECONDS} s (measured from the Start Log to the Stop Log click)"] = (
        abs(interval - LOG_SECONDS) <= TIME_TOLERANCE_SECONDS
    )
    expected_now = RATE_HZ * interval
    result[f"the .log holds {RATE_HZ} Hz x the measured time +/- {MEASURED_COUNT_TOLERANCE} frame"] = (
        abs(len(frames) - expected_now) <= MEASURED_COUNT_TOLERANCE
    )
    details.append(f"logged {interval:.2f} s: {len(frames)} frames; expected {expected_now:.1f} (measured time)")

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
            result.update(table_checks(spec, capture, details))
    result["the GUI is still connected after logging and exporting"] = capture.connected[0]
    details.append(f"{capture.title} at the end: {capture.connected[1]}.")
    return result, details


def compare_by_position(first, second):
    """Two CSVs without time stamps: row i of the first is row i - shift of the second; the shift is the click gap
    (rows of the first log before the second one started) +/- SHIFT_SLACK_ROWS, the one with most equal rows."""
    expected = round((second.started - first.started) * RATE_HZ)
    best = None
    for shift in range(expected - SHIFT_SLACK_ROWS, expected + SHIFT_SLACK_ROWS + 1):
        pairs = [
            (index, row, second.table.rows[index - shift])
            for index, row in enumerate(first.table.rows)
            if 0 <= index - shift < len(second.table.rows)
        ]
        different = [index for index, a, b in pairs if a != b]
        if best is None or (len(different), -len(pairs)) < (len(best["different"]), -best["common"]):  # fewest differing, then most rows
            best = {"shift": shift, "common": len(pairs), "different": different}
    best["expected_shift"] = expected
    return best


def cross_check(spec, first, second):
    """``(checks, details)`` comparing the two CSVs in the time (or the rows) both cover."""
    result, details = {}, []
    result["the two logs are different files"] = first.log_path is not None and first.log_path != second.log_path
    result["the two CSVs have the same columns"] = first.table.header == second.table.header
    if spec.timed:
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
    else:
        compared = compare_by_position(first, second)
        seconds = compared["common"] / RATE_HZ
        result[f"the two logs cover at least {OVERLAP_MIN_SECONDS} s together ({RATE_HZ} Hz: rows both hold)"] = seconds >= OVERLAP_MIN_SECONDS
        details.append(
            f"matched with the {first.label} CSV {compared['shift']} rows ahead (click gap {compared['expected_shift']} rows "
            f"+/- {SHIFT_SLACK_ROWS}); rows in both: {compared['common']} = {seconds:.1f} s; rows that differ: {len(compared['different'])}"
        )
        result["rows in both CSVs have the same values in every column"] = compared["common"] > 0 and not compared["different"]
        details.extend(first_lines([f"{first.label} row {index + 1}" for index in compared["different"]], "differing rows"))
    result["both GUIs are still connected"] = first.connected[0] and second.connected[0]
    return result, details


def run_session(spec, guis, ports, rows):
    captures = [Capture("RS232", guis[0], ports["RS232"][0]), Capture("USB", guis[1], ports["USB"][0])]
    setup_log, session_log = [], []
    try:
        setup(spec, guis, ports, captures, setup_log)
    except Exception as error:
        packet_log.fail_all(rows, f"Setup failed: {reason(error)}", "\n\n".join(setup_log + [reason(error)]))
        return
    try:
        capture_logs(spec, captures, session_log)
    except Exception as error:
        packet_log.fail_all(rows, f"Logging failed: {reason(error)}", "\n\n".join(setup_log + session_log + [reason(error)]))
        return

    for capture, row, shared in ((captures[0], rows[0], setup_log), (captures[1], rows[1], [])):
        try:
            check_dict, details = analyse(spec, capture)
            finish(row, shared + session_log, check_dict, details)
        except Exception as error:
            row.fail("Test did not complete.", "\n\n".join(shared + session_log + [reason(error)]))
    try:
        if any(capture.table is None for capture in captures):
            missing = [capture.label for capture in captures if capture.table is None]
            rows[2].fail(f"No CSV to compare ({' and '.join(missing)}).", "No readable CSV from: " + ", ".join(missing))
        else:
            check_dict, details = cross_check(spec, *captures)
            finish(rows[2], [], check_dict, details)
    except Exception as error:
        rows[2].fail("Test did not complete.", reason(error))


def run(spec):
    """Run the test of ``spec`` and write its three rows to the report; return the exit code."""
    rows = build(spec)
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
            packet_log.fail_all(
                rows,
                f"{' and '.join(missing)} {noun} not connected.",
                "\n".join(ports[label][1] for label in missing),
            )
        else:
            logs_before = {"*.log": log_csv.snapshot("*.log"), "*.csv": log_csv.snapshot("*.csv")}
            guis = launch_two_guis()
            run_session(spec, guis, ports, rows)
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        print(f"[ERROR] {fatal_error}", flush=True)
        for row in rows:
            if not row.done:
                row.fail("Test did not complete.", fatal_error)
    finally:
        try:
            write_rows({row.test_case_id: row for row in rows}, fatal_error)
        finally:
            close_guis(*guis)
            made = [
                path for pattern, before in logs_before.items() for path in log_csv.snapshot(pattern) if path not in before
            ]
            if made and fatal_error is None and all(row.passed for row in rows):
                deleted = log_csv.delete(made)
                print(f"[INFO] All rows passed: deleted {len(deleted)} of {len(made)} log / CSV files.", flush=True)
            elif made:
                moved = log_csv.archive(made)
                print(f"[INFO] A row failed: moved {len(moved)} log / CSV files to {log_csv.ARCHIVE_DIR}.", flush=True)
    return summarize({row.test_case_id: row for row in rows})
