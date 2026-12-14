"""Binary packets turned on and off every 10 s while one GUI logs, then the exported CSV.

One GUI is connected to the RS232 port. A *schedule* says which binary packets are on (5 Hz) in each 10 s slot
(slot 0 is set before File > Start Log, slot k at Save k). The Configuration View > Output settings stays open
while the log runs: 10 s after Start Log, and every 10 s after, the drop-downs that change are set (beforehand,
so that Save is clicked on time) and Save is clicked. At the end File > Stop Log and File > Export Log To CSV.

The GUI writes a 23-byte Save frame into the .log at each Save, so the frames between two Save frames are one slot.
The CSV has a row per tick of the highest packet rate (5 Hz x the log time), whatever packets are on; the packets'
data are in the columns nav_para1.PACKET_COLUMNS lists (the Save frames are not output frames).
Used by packet_switch_log_test.py and packet_add_log_test.py, which give the schedule, the rows and the texts.
"""

import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from Frame_Work_PLX3N.helpers import binary_log, config_view, log_csv, nav_para1, settings_save, view_checks
from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.connect_port import connect_device
from Frame_Work_PLX3N.helpers.launch_app import launch_app
from Frame_Work_PLX3N.helpers.scenario_runner import ensure_ports_selected, resolve_ports, summarize, write_rows
from Frame_Work_PLX3N.helpers.two_gui_raw_view import CONFIG_VIEW, OUTPUT_TAB, SAVE_BUTTON, SAVED_STATUS
from Frame_Work_PLX3N.helpers.ui_helpers import dialogs


PACKETS = binary_log.PACKETS
BOXES = dict(zip(PACKETS, ("NavPara1", "NavPara2", "SensPara", "GpsPara", "PureIns", "ExtdGpsPara")))
NMEA_PACKETS = ("Gpgga", "Gprmc", "Aoatt", "Aovel", "Aosts", "Aosen", "Aogps")
OUTPUT_BEFORE_BOXES = (
    ("rs232OpTypeCb", "uartOpTypeCb")
    + tuple(f"rs232{packet}Cb" for packet in NMEA_PACKETS + tuple(BOXES.values()))
    + tuple(f"uart{packet}Cb" for packet in BOXES.values())
)
RATE = "5"  # Hz of every packet that is on
RATE_HZ = int(RATE)
RATE_OFF = "OFF"
SLOT_SECONDS = 10  # from Save to Save
TOLERANCE_SECONDS = 1  # a slot and the log last +/- 1 s
SLOT_FRAMES = SLOT_SECONDS * RATE_HZ  # frames of one packet in a slot
FRAME_TOLERANCE = TOLERANCE_SECONDS * RATE_HZ  # frames: 1 s of a packet at RATE_HZ
STOP_PREP_SECONDS = 10  # the Stop Log menu is opened this long before the log is due to stop (opening it and finding the item takes ~5 s)
BUSY_TIMEOUT = 3  # seconds to see the Save button go busy
SAVE_TIMEOUT = 60
LOG_FILE_TIMEOUT = 5  # seconds for the .log file to appear after Start Log
MAX_RATE_HZ = RATE_HZ  # the highest rate of any packet: the CSV has this many rows per second of log
BOUNDARY_ROWS = 2  # rows at the edges of a slot that are not checked (see slot_rows)
SHOWN = 5  # items listed in the output before "... and n more"
LOGGING = {"Start Log": False, "Stop Log": True, "Export Log To CSV": True}  # File menu while a log runs


class RowFailure(Exception):
    """A step the rows depend on failed; the message is the reason."""


@dataclass(eq=False)
class Session:
    port: str
    app: object = None
    window: object = None
    controls: object = None
    pane: object = None
    button: object = None
    saves: list = field(default_factory=list)  # one dict per Save: [0] is the Save before Start Log
    started: float = None  # time.monotonic() after the Start Log click
    stopped: float = None
    log_path: Path = None
    log_size: int = None
    menu_after: dict = None
    csv_path: Path = None
    export_error: str = ""
    dialogs_after: list = field(default_factory=list)
    connected: tuple = (False, "not read")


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
    for row in rows:
        row.fail(remarks, output)


def connection_state(session):
    """``(connected, text)``: Disconnect button enabled, status LED green."""
    button = checks.toolbar_button(session.window, checks.DISCONNECT_BUTTON_HELP_TEXTS)
    enabled = button is not None and button.is_enabled()
    status = checks.get_field_text(session.controls, "device_status") or "empty"
    indicator = checks.get_indicator_state(session.window, session.controls)
    return enabled and indicator == "green", (
        f"Disconnect button {'enabled' if enabled else 'not enabled'}, LED {indicator}, status '{status}'"
    )


def menu_text(states):
    return ", ".join(f"{item} {'enabled' if enabled else 'disabled'}" for item, enabled in states.items())


def first_lines(lines, label="mismatching"):
    shown = [f"  {line}" for line in lines[:SHOWN]]
    return shown + ([f"  ... and {len(lines) - SHOWN} more {label}"] if len(lines) > SHOWN else [])


def rates_of(schedule, slot):
    """``{packet: Hz}`` the RS232 output has in ``slot``."""
    return {packet: (RATE_HZ if packet in schedule[slot] else 0) for packet in PACKETS}


def first_slot(schedule, packet):
    """The first slot in which ``packet`` is on."""
    return next(slot for slot, on in enumerate(schedule) if packet in on)


def change_text(schedule, slot):
    on = [packet for packet in PACKETS if packet in schedule[slot] and packet not in schedule[slot - 1]]
    off = [packet for packet in PACKETS if packet in schedule[slot - 1] and packet not in schedule[slot]]
    return ", ".join([f"{packet} {RATE} Hz" for packet in on] + [f"{packet} {RATE_OFF}" for packet in off])


# --- Setup and logging ------------------------------------------------------------------------
def save(session):
    """Click Save and wait until the button is enabled again; return what was seen."""
    config_view.bring_to_front(session.button)
    session.button.click_input()
    clicked = time.monotonic()
    busy_until = clicked + BUSY_TIMEOUT
    while session.button.is_enabled() and time.monotonic() < busy_until:
        time.sleep(0.05)
    config_view.wait_enabled(session.pane, SAVE_BUTTON, SAVE_TIMEOUT)
    return {
        "clicked": clicked,
        "seconds": time.monotonic() - clicked,
        "status": checks.get_field_text(session.controls, "device_status"),
        "dialogs": [(window.window_text() or "").strip() for window in dialogs(session.app, session.window)],
    }


def choose(session, selections):
    """Choose the options; return the seconds the drop-downs took."""
    began = time.monotonic()
    for attempt in (1, 2):
        try:
            config_view.choose_many(session.pane, selections)
            break
        except Exception as error:
            # A drop-down click that opens no list is a UI flake, not what is under test: try once more.
            print(f"[WARN] Choosing {selections} failed (attempt {attempt}): {reason(error)}", flush=True)
            if attempt == 2:
                raise RowFailure(f"Choosing {selections} failed after {time.monotonic() - began:.1f} s: {reason(error)}") from error
    return time.monotonic() - began


def setup(session, schedule, log):
    """Connect, open Output settings and save Binary with the packets of slot 0 at 5 Hz, the others OFF."""
    session.app, session.window = launch_app()
    session.controls = checks.find_status_controls(session.window)
    initial = checks.get_field_text(session.controls, "device_status")
    checks.bring_to_front(session.window)
    connect_device(session.window, open_with="button", port_name=session.port)
    final, _ = checks.watch_connection(session.controls, initial)
    connected, text = checks.check_connected(session.window, session.controls, final, session.port, checks.EXPECTED_DEVICE_NAME)
    log.append(f"RS232 ({session.port}):\n{text}")
    if not connected:
        raise RowFailure("The GUI did not connect.")

    session.pane = view_checks.open_view(session.window, *CONFIG_VIEW)
    config_view.select_tab(session.pane, OUTPUT_TAB)
    log.append(f"Output settings before the change: {settings_save.shown_before(session.pane, OUTPUT_BEFORE_BOXES)}")
    session.button = config_view.find_controls(session.pane, (SAVE_BUTTON,), "Button")[SAVE_BUTTON]
    choose(session, {"rs232OpTypeCb": "Binary"})
    config_view.wait_controls_enabled(session.pane, [f"rs232{box}Cb" for box in BOXES.values()])
    choose(session, {f"rs232{box}Cb": (RATE if packet in schedule[0] else RATE_OFF) for packet, box in BOXES.items()})
    log.append(
        f"Output settings chosen: RS232 Binary, {', '.join(sorted(schedule[0], key=PACKETS.index))} {RATE} Hz, "
        f"every other RS232 packet {RATE_OFF}."
    )
    record = save(session)
    session.saves.append(record)
    log.append(f"Save 0 (before Start Log): took {record['seconds']:.1f} s; status '{record['status']}'; dialogs {record['dialogs'] or 'none'}.")
    if record["status"] != SAVED_STATUS:
        raise RowFailure(f"The Output settings were not saved (status bar: '{record['status']}').")


def stop_leftover_log(session):
    """After an error: stop a log that is still running, so the GUI is not left logging."""
    if session.started is not None and session.stopped is None:
        try:
            session.stopped = log_csv.stop_log_at(session.window, 0)
        except Exception as error:
            print(f"[WARN] Could not stop the log: {reason(error)}", flush=True)


def run_log(session, schedule, log):
    """Log ``len(schedule)`` slots, changing the packets at every Save; then export the CSV."""
    log_seconds = SLOT_SECONDS * len(schedule)
    try:
        before = log_csv.snapshot("*.log")
        session.started = log_csv.start_log(session.window)
        session.log_path = log_csv.wait_new_file("*.log", before, LOG_FILE_TIMEOUT)
        session.saves[0]["menu"] = log_csv.menu_states(session.window)
        session.saves[0]["connected"] = connection_state(session)
        log.append(f"Start Log: file {session.log_path.name if session.log_path else 'no .log file appeared'}.")

        for slot in range(1, len(schedule)):
            changed = {
                f"rs232{BOXES[packet]}Cb": (RATE if packet in schedule[slot] else RATE_OFF)
                for packet in PACKETS
                if (packet in schedule[slot]) != (packet in schedule[slot - 1])
            }
            chosen = choose(session, changed)
            sleep_until(session.started + SLOT_SECONDS * slot)
            record = save(session)
            record["menu"] = log_csv.menu_states(session.window)
            record["connected"] = connection_state(session)
            session.saves.append(record)
            log.append(
                f"Save {slot} ({change_text(schedule, slot)}): drop-downs chosen in {chosen:.1f} s; Save clicked at "
                f"+{record['clicked'] - session.started:.1f} s, took {record['seconds']:.1f} s; status '{record['status']}'; "
                f"dialogs {record['dialogs'] or 'none'}; {record['connected'][1]}; File menu: {menu_text(record['menu'])}."
            )
        sleep_until(session.started + log_seconds - STOP_PREP_SECONDS)
        session.stopped = log_csv.stop_log_at(session.window, session.started + log_seconds)
    finally:
        stop_leftover_log(session)

    log.append(f"Stop Log at +{session.stopped - session.started:.2f} s.")
    if session.log_path:
        session.log_size = log_csv.wait_complete(session.log_path)
    session.menu_after = log_csv.menu_states(session.window)
    if session.log_path:
        try:
            session.csv_path = log_csv.export_csv(session.window, session.log_path)
        except Exception as error:
            session.export_error = reason(error)
    session.dialogs_after = [(window.window_text() or "").strip() for window in dialogs(session.app, session.window)]
    log.append(
        f"Export Log To CSV: {session.csv_path.name if session.csv_path else 'no CSV (' + (session.export_error or 'none appeared') + ')'}."
    )
    session.connected = connection_state(session)


# --- Analysis ---------------------------------------------------------------------------------
@dataclass
class Files:
    """What the .log and the .csv hold."""

    frames: list = field(default_factory=list)
    skipped: int = 0
    extra: int = 0
    data: list = field(default_factory=list)  # the output frames
    save_frames: list = field(default_factory=list)
    unknown: list = field(default_factory=list)
    slots: list = field(default_factory=list)  # per slot (frames between two Save frames): Counter of packets
    table: object = None
    read_error: str = ""


def read_files(session):
    files = Files()
    if session.log_path:
        files.frames, files.skipped, files.extra = binary_log.parse(session.log_path)
    files.data = [frame for frame in files.frames if frame.name in PACKETS]
    files.save_frames = [frame for frame in files.frames if frame.name == binary_log.SAVE]
    files.unknown = [frame for frame in files.frames if frame.name not in PACKETS and frame.name != binary_log.SAVE]
    files.slots = [Counter()]
    for frame in files.frames:
        if frame.name == binary_log.SAVE:
            files.slots.append(Counter())
        elif frame.name in PACKETS:
            files.slots[-1][frame.name] += 1
    if session.csv_path:
        try:
            files.table = nav_para1.Table(session.csv_path)
        except Exception as error:
            files.read_error = reason(error)
    return files


def slot_rows(files, slot, slots):
    """``(rows, interior)`` of a slot. The CSV has a row per tick of the highest packet rate, so row i is tick i from
    Start Log and slot k is rows k * SLOT_FRAMES up to the next slot (the last slot to the end of the CSV).
    ``interior`` leaves out BOUNDARY_ROWS at each edge: the packets change within a fraction of a second of a Save."""
    rows = files.table.rows
    end = (slot + 1) * SLOT_FRAMES if slot < slots - 1 else len(rows)
    in_slot = rows[slot * SLOT_FRAMES : end]
    return in_slot, in_slot[BOUNDARY_ROWS : max(BOUNDARY_ROWS, len(in_slot) - BOUNDARY_ROWS)]


def slot_text(files, slot):
    counts = files.slots[slot] if slot < len(files.slots) else Counter()
    return ", ".join(f"{packet} {counts[packet]}" for packet in PACKETS if counts[packet]) or "no output frame"


def nav_para1_checks(files, frames, details):
    """Each NAV_PARA1 frame of the .log has the CSV row with its time stamp, and the row has the frame's values."""
    table = files.table
    result = {}
    try:
        by_time = {round(second * 1e6): row for second, row in zip(nav_para1.timeline(table), table.rows)}
    except (ValueError, IndexError) as error:
        details.append(f"The time stamps of the CSV could not be read: {type(error).__name__}: {error}")
        by_time = {}
    missing, mismatches = [], []
    for number, frame in enumerate(frames, start=1):
        values = nav_para1.decode(frame.data)
        row = by_time.get(nav_para1.frame_key(values))
        if row is None:
            missing.append(number)
        else:
            mismatches.extend(f"frame {number}: {problem}" for problem in nav_para1.compare_row(values, table, row))
    result["every NAV_PARA1 frame in the .log has a CSV row with its time stamp"] = bool(frames) and not missing
    result["that row has the values of the frame (Epoch time ... Position)"] = bool(frames) and not missing and not mismatches
    details.append(
        f"{len(frames) - len(missing)} of {len(frames)} NAV_PARA1 frames found in the CSV by time stamp "
        f"(missing: {missing[:SHOWN] or 'none'}); value mismatches: {len(mismatches)}"
    )
    details.extend(first_lines(mismatches))
    return result


def packet_row(session, files, schedule, packet):
    """``(checks, details)`` of one packet: its Save, its frames per slot in the .log, its rows in the CSV."""
    result, details = {}, []
    slot = first_slot(schedule, packet)
    enabling = f"Save {slot} enabling {packet}" if slot else f"Save before Start Log enabling {packet}"
    record = session.saves[slot]
    result[f"{enabling}: status bar showed '{SAVED_STATUS}'"] = record["status"] == SAVED_STATUS
    result[f"{enabling}: no dialog opened"] = not record["dialogs"]
    result[f"{enabling}: GUI connected and the log kept running (Start Log disabled, Stop Log enabled)"] = (
        record["connected"][0] and record["menu"] == LOGGING
    )
    details.append(
        f"{enabling}: status '{record['status']}', dialogs {record['dialogs'] or 'none'}, "
        f"{record['connected'][1]}, File menu: {menu_text(record['menu'])}"
    )
    if slot:
        frame = files.save_frames[slot - 1] if len(files.save_frames) >= slot else None
        rates = binary_log.save_rates(frame) if frame else None
        result[f"the .log holds the frame of Save {slot} (RS232 rates: {', '.join(f'{p} {r}' for p, r in rates_of(schedule, slot).items() if r) or 'all OFF'})"] = (
            rates is not None and rates["RS232"] == rates_of(schedule, slot)
        )
        details.append(f"Save frame {slot} in the .log: {rates['RS232'] if rates else 'missing'}")

    on_slots = [k for k, on in enumerate(schedule) if packet in on]
    off_slots = [k for k in range(len(schedule)) if k not in on_slots]
    counts = [files.slots[k][packet] if k < len(files.slots) else 0 for k in range(len(schedule))]
    seconds = ", ".join(f"slot {k}: {counts[k]}" for k in range(len(schedule)))
    details.append(f".log frames of {packet} per slot ({seconds}); every output frame per slot: " + "; ".join(
        f"slot {k}: {slot_text(files, k)}" for k in range(len(schedule))
    ))
    result[
        f"{packet} was logged in slots {on_slots} ({SLOT_FRAMES} +/- {FRAME_TOLERANCE} frames = {SLOT_SECONDS} s +/- {TOLERANCE_SECONDS} s each)"
        + (f" and not at all in slots {off_slots}" if off_slots else "")
    ] = all(abs(counts[k] - SLOT_FRAMES) <= FRAME_TOLERANCE for k in on_slots) and all(counts[k] == 0 for k in off_slots)

    result["Export Log To CSV created the .csv"] = session.csv_path is not None
    if files.table is None:
        details.append(f"No CSV to check: {files.read_error or session.export_error or 'none was exported'}.")
        return result, details
    table = files.table
    columns = nav_para1.PACKET_COLUMNS[packet]
    missing = table.missing(columns)
    result[f"the CSV has the {len(columns)} columns of {packet}"] = not missing
    details.append(f"CSV: {len(table.rows)} rows x {len(table.header)} columns; {packet} columns missing: {missing or 'none'}")
    indexes = [table.index(column) for column in columns if column in table.header]

    def carries(row):
        return any(i < len(row) and not nav_para1.is_zero(row[i]) for i in indexes)

    slots = len(schedule)
    with_data = {k: slot_rows(files, k, slots) for k in range(slots)}
    for k in range(slots):
        in_slot, interior = with_data[k]
        details.append(
            f"slot {k} ({'on' if k in on_slots else 'off'}): {len(in_slot)} CSV rows; {packet} data in "
            f"{sum(1 for row in interior if carries(row))} of {len(interior)} rows (without {BOUNDARY_ROWS} at each edge)"
        )
    result[f"the CSV has {SLOT_FRAMES} +/- {FRAME_TOLERANCE} rows ({MAX_RATE_HZ} Hz x {SLOT_SECONDS} s) in every slot {packet} is on"] = all(
        abs(len(with_data[k][0]) - SLOT_FRAMES) <= FRAME_TOLERANCE for k in on_slots
    )
    result[f"{packet} data is in every row of the slots it is on"] = all(
        with_data[k][1] and all(carries(row) for row in with_data[k][1]) for k in on_slots
    )
    if off_slots:
        result[f"{packet} data is 0 in every row of the slots it is off (rows must exist)"] = all(
            with_data[k][1] and not any(carries(row) for row in with_data[k][1]) for k in off_slots
        )
    if packet == "NAV_PARA1":
        result.update(nav_para1_checks(files, [frame for frame in files.data if frame.name == packet], details))
    return result, details


def total_row(session, files, schedule):
    """``(checks, details)`` of the whole log and the CSV's row count."""
    result, details = {}, []
    log_seconds = SLOT_SECONDS * len(schedule)
    ran = session.stopped - session.started
    result[f"the log ran {log_seconds} s +/- {TOLERANCE_SECONDS} s (Start Log click to Stop Log click)"] = (
        abs(ran - log_seconds) <= TOLERANCE_SECONDS
    )
    result["Start Log created a .log file"] = session.log_path is not None
    bad_crc = [number for number, frame in enumerate(files.frames, start=1) if not frame.crc_ok]
    # Stop Log can land inside a frame, so the file may end with the first bytes of one: fewer than the largest frame.
    largest = max((len(frame.data) for frame in files.frames), default=0)
    result["the .log holds whole frames with a valid CRC and no unknown frame (a cut-off last frame is allowed)"] = (
        bool(files.frames) and files.extra < largest and not files.skipped and not bad_crc and not files.unknown
    )
    details.append(
        f".log: {session.log_size} bytes = {len(files.frames)} frames ({len(files.data)} output, {len(files.save_frames)} Save); "
        f"{files.skipped} bytes skipped, {files.extra} bytes of a cut-off last frame at the end (allowed up to {largest - 1}); "
        f"frames with a bad CRC: {bad_crc[:SHOWN] or 'none'}; "
        f"unknown frames: {[frame.name for frame in files.unknown[:SHOWN]] or 'none'}"
    )
    result[f"the .log holds {len(schedule) - 1} Save frames, one per Save while logging"] = len(files.save_frames) == len(schedule) - 1
    scheduled = [{packet for packet in PACKETS if packet in on} for on in schedule]
    logged = [{packet for packet in PACKETS if files.slots[k][packet]} if k < len(files.slots) else set() for k in range(len(schedule))]
    result["in every slot exactly the packets that were on are in the .log"] = scheduled == logged and len(files.slots) == len(schedule)
    for k in range(len(schedule)):
        details.append(f"slot {k}: expected {sorted(scheduled[k], key=PACKETS.index)}; .log: {slot_text(files, k)}")
    total = len(files.data)
    expected = sum(len(on) for on in schedule) * SLOT_FRAMES
    tolerance = FRAME_TOLERANCE * max(len(on) for on in schedule)  # 1 s of every packet that is on
    result[f"the .log holds {expected} output frames ({RATE_HZ} Hz per packet that is on) +/- {tolerance}"] = abs(total - expected) <= tolerance
    details.append(f"log ran {ran:.2f} s; {total} output frames between Start Log and Stop Log (expected {expected} +/- {tolerance})")
    result["every Save was accepted (status bar, no dialog) and the log kept running after each"] = all(
        record["status"] == SAVED_STATUS and not record["dialogs"] and record["connected"][0] and record["menu"] == LOGGING
        for record in session.saves
    )

    result["Export Log To CSV created the .csv"] = session.csv_path is not None
    result["no dialog was left open after the export"] = not session.dialogs_after
    if session.export_error:
        details.append(f"Export error: {session.export_error}")
    if session.dialogs_after:
        details.append(f"Dialogs open after the export: {session.dialogs_after}")
    if files.table is not None:
        rows = len(files.table.rows)
        # The CSV has a row per tick of the highest packet rate, however many packets are on.
        expected_rows = MAX_RATE_HZ * ran
        result[f"the CSV has {MAX_RATE_HZ} Hz (highest packet rate) x the log time = {expected_rows:.1f} rows (log ran {ran:.2f} s) +/- 1"] = (
            abs(rows - expected_rows) <= 1
        )
        nominal_rows = MAX_RATE_HZ * log_seconds
        result[f"the CSV has {nominal_rows} rows ({MAX_RATE_HZ} Hz x {log_seconds} s) +/- {FRAME_TOLERANCE}"] = abs(rows - nominal_rows) <= FRAME_TOLERANCE
        details.append(f"CSV: {rows} rows; {MAX_RATE_HZ} Hz x {ran:.2f} s = {expected_rows:.1f}; {total} output frames in the .log")
        period_name = f"the CSV rows are {1 / MAX_RATE_HZ:.1f} s apart +/- 0.01 s (no tick missing)"
        try:
            smallest, largest, bad = nav_para1.period_problems(nav_para1.timeline(files.table), 1 / MAX_RATE_HZ, 0.01)
            result[period_name] = not bad and smallest is not None
            details.append(f"time step between rows: smallest {smallest}, largest {largest}; off-period steps: {len(bad)}")
        except (ValueError, IndexError) as error:
            result[period_name] = False
            details.append(f"The time stamps could not be read: {type(error).__name__}: {error}")
        blank, ragged = nav_para1.blank_or_ragged(files.table)
        result["no cell is empty and every row has as many cells as the header"] = blank == 0 and not ragged
        details.append(f"CSV: {rows} rows x {len(files.table.header)} columns; empty cells: {blank}; rows with a wrong cell count: {ragged[:SHOWN] or 'none'}")
    else:
        details.append(f"No CSV to check: {files.read_error or session.export_error or 'none was exported'}.")
    result["the GUI is still connected after logging and exporting"] = session.connected[0]
    details.append(f"GUI at the end: {session.connected[1]}.")
    details.append(f"Files: {session.log_path}; {session.csv_path or 'no .csv'} (deleted when every row of this test passes, kept when one fails).")
    return result, details


# --- Run ----------------------------------------------------------------------------------------
def run_session(session, schedule, rows):
    """Fill ``rows`` (one per packet in PACKETS order, then the total row)."""
    setup_log, session_log = [], []
    try:
        setup(session, schedule, setup_log)
    except Exception as error:
        fail_all(rows, f"Setup failed: {reason(error)}", "\n\n".join(setup_log + [reason(error)]))
        return
    try:
        run_log(session, schedule, session_log)
    except Exception as error:
        fail_all(rows, f"Logging failed: {reason(error)}", "\n\n".join(setup_log + session_log + [reason(error)]))
        return

    try:
        files = read_files(session)
    except Exception as error:
        fail_all(rows, "Test did not complete.", "\n\n".join(setup_log + session_log + [reason(error)]))
        return
    for index, row in enumerate(rows):
        shared = (setup_log if index == 0 else []) + session_log
        try:
            if index < len(PACKETS):
                check_dict, details = packet_row(session, files, schedule, PACKETS[index])
            else:
                check_dict, details = total_row(session, files, schedule)
            finish(row, shared, check_dict, details)
        except Exception as error:
            row.fail("Test did not complete.", "\n\n".join(shared + [reason(error)]))


def run(rows, schedule):
    """Run the schedule and write ``rows`` to the report; return the exit code."""
    if not ensure_ports_selected():
        return 1

    session, fatal_error = None, None
    try:
        port, problem = resolve_ports()["RS232"]
        if problem is not None:
            print(f"[FAIL] {problem}", flush=True)
            fail_all(rows, "RS232 port not connected.", problem)
        else:
            session = Session(port)
            run_session(session, schedule, rows)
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
            if session is not None and session.app is not None:
                try:
                    session.app.kill()
                except Exception:
                    pass
            if session is not None and fatal_error is None and all(row.passed for row in rows):
                made = [path for path in (session.log_path, session.csv_path) if path]
                deleted = log_csv.delete(made)
                print(f"[INFO] All rows passed: deleted {len(deleted)} of {len(made)} log / CSV files.", flush=True)
            elif session is not None:
                print(f"[INFO] A row failed: kept {session.log_path} and {session.csv_path or 'no .csv'}.", flush=True)
    return summarize({row.test_case_id: row for row in rows})
