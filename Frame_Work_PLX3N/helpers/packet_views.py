"""One binary packet or NMEA sentence at 1 Hz on RS232: the views that show its data against the Raw Data Packet View.

The flow of ``nav_para1_views_vs_raw_data_test.py`` (NAV_PARA1) for any other packet or sentence. A test file describes
its packet in a ``Spec`` and calls ``run(spec)``; its docstring is the specification of the rows. One GUI, in one
session: it connects to RS232, saves the Output Type (Binary or NMEA) with only that packet at 1 Hz and every other RS232
packet of that type OFF (values before are logged, nothing is restored), opens the Raw Data View, drags it to the right
edge (it stays open) and runs the rows. Then one row per view of ``spec.views``, one view after the other: the
view is opened, its fields are found by help text, and for FRAMES consecutive new frames (sentences) the Raw Data View
lists the frame is decoded and the fields are read until each shows that frame's value (to the last digit the view
shows), for at most VIEW_TIMEOUT s; then the view is closed. The views that do not show the packet's data are not read.
"""

import time
from dataclasses import dataclass
from functools import reduce
from operator import xor

from Frame_Work_PLX3N.helpers import (
    config_view, diagnostic_hw_status, diagnostic_ins_status, diagnostic_view, nav_para1, packet_log, raw_data,
    settings_save, view_checks,
)
from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.dual_gui import Gui, connect_both
from Frame_Work_PLX3N.helpers.launch_app import launch_app
from Frame_Work_PLX3N.helpers.nav_para1_views import decimals, expected_text, find_fields, open_view, read_fields
from Frame_Work_PLX3N.helpers.scenario_runner import (
    Row, ensure_ports_selected, resolve_ports, summarize, write_rows,
)
from Frame_Work_PLX3N.helpers.two_gui_raw_view import OUTPUT_TAB, RAW_DATA_VIEW, SAVE_BUTTON, SAVED_STATUS
from Frame_Work_PLX3N.helpers.ui_helpers import dialogs, help_text, visible_frame


RATE = "1"
RATE_HZ = int(RATE)
FRAMES = 5  # consecutive frames compared for each view
SETTLE_TIMEOUT = 15  # seconds for the Raw Data View to list a frame of the packet after the Save
SAMPLE_GRACE = 10  # seconds beyond FRAMES / RATE_HZ for the frames to arrive
RAW_POLL = 0.1  # seconds between two readings of the Raw Data View
VIEW_TIMEOUT = 0.8  # seconds a view has to show a frame (the next frame is 1 / RATE_HZ s behind it)
VIEW_POLL = 0.05
PERIOD_TOLERANCE = 0.01  # seconds a step between two time stamps may differ from 1 / RATE_HZ
ARRIVAL_TOLERANCE = 0.3  # the same for the times the test first saw the frames, for a packet without a time stamp
LAYOUT_GAP = 10  # pixels between the Raw Data View and the right edge of the GUI window
DEFAULT_DECIMALS = 6  # decimals of the expected value when the field shows no number
SHOWN = 5  # items listed in the output before "... and n more"


@dataclass(frozen=True)
class Spec:
    packet: str  # name in packet_log.PACKETS ("NAV_PARA2") or nmea_sentences.SENTENCES ("GPGGA")
    first_number: int  # the number of the first row's id (HW-0xx)
    raw_packets: object  # raw_data.PacketSet with only this packet's header
    decode: object  # Binary: frame bytes -> dict of values; NMEA: line -> dict (ValueError if it is not whole).
    # With ``time_stamped`` the dict must hold "epoch" and "micro".
    views: tuple  # View with Field keys: one row each
    time_stamped: bool = True  # False: the frames carry no time stamp, their spacing is judged by when they were first seen
    output_type: str = "Binary"  # or "NMEA": the RS232 Output Type saved
    boxes: dict = None  # packet -> its rate box (rs232<box>Cb) for every packet of the Output Type; None: the binary ones

    @property
    def frame_size(self):
        header = next(iter(self.raw_packets.headers.values())).split()
        return int("".join(header[4:6]), 16) + 1  # the length field is the frame size - 1

    @property
    def unit(self):
        return "sentence" if self.output_type == "NMEA" else "frame"

    def row_id(self, number):
        return f"HW-{self.first_number + number:03d}"


def shown_by(view):
    """``(what the view shows of a frame, its items)`` for the row texts."""
    if view.status == "INS_STS":
        return "INS status (INS_STS)", (
            "its Filter Source LEDs read back as a 32-bit INS_STS (green = bit set, grey = clear, the one green Vertical Speed "
            f"LED = the code in bits 31..30) equal the INS_STS it carries, in the {diagnostic_ins_status.SHOWN_BITS} bits the "
            "view has LEDs for"
        )
    if view.status == "HW_STS":
        return "hardware status (HW_STS)", (
            "its health LEDs and reset flag read back as a 32-bit HW_STS (red = bit set, green = clear; reset flag 'WDT Reset' "
            f"= bit 14 set, 'PWR Reset' = clear) equal the HW_STS it carries, in the {diagnostic_hw_status.SHOWN_BITS} bits the "
            "view shows"
        )
    return "values", ", ".join(item.name for item in view.fields)


def build(spec):
    unit = spec.unit
    rows = {}
    for number, view in enumerate(spec.views):
        what, items = shown_by(view)
        rows[spec.row_id(number)] = Row(
            spec.row_id(number),
            f"{spec.packet} at {RATE_HZ} Hz: the {view.name} shows the {what} of {FRAMES} consecutive Raw Data View {unit}s on RS232",
            f"With only {spec.packet} at {RATE_HZ} Hz on RS232 ({spec.output_type}), the Raw Data View lists {FRAMES} {spec.packet} "
            f"{unit}s {1 / RATE_HZ:.0f} s apart and the {view.name} shows, within {VIEW_TIMEOUT} s of each {unit}, the {what} that "
            f"{unit} carries ({items}).",
        )
    return rows


# --- The Raw Data View ------------------------------------------------------------------------
def raw_lines(spec, control):
    """The frames the Raw Data View lists now, oldest first (it keeps only the newest 21)."""
    return raw_data.frame_lines(config_view.displayed_text(control), spec.raw_packets)


def decode_line(spec, line):
    """``(values, problem)`` of one Raw Data line: its decoded values, or what is wrong with it."""
    if spec.raw_packets.classify(line) is None:
        return None, f"not {spec.packet}: {spec.raw_packets.header_of(line)}"
    if spec.output_type == "NMEA":
        try:
            return spec.decode(line), None
        except ValueError as error:
            return None, str(error)
    try:
        frame = bytes.fromhex(line)
    except ValueError:
        return None, f"not hex bytes: {line[:40]}"
    if len(frame) != spec.frame_size:
        return None, f"{len(frame)} bytes instead of {spec.frame_size}"
    if reduce(xor, frame[:-1]) != frame[-1]:
        return None, f"CRC is {frame[-1]:02X}, expected {reduce(xor, frame[:-1]):02X}"
    return spec.decode(frame), None


def wait_for_packet(spec, raw, log):
    """Wait until the Raw Data View's newest frame is a frame of the packet."""
    start = time.monotonic()
    while time.monotonic() - start < SETTLE_TIMEOUT:
        lines = raw_lines(spec, raw)
        if lines and spec.raw_packets.classify(lines[-1]):
            log.append(f"The Raw Data View lists a {spec.packet} {spec.unit} as its newest after {time.monotonic() - start:.1f} s.")
            return
        time.sleep(0.2)
    raise packet_log.RowFailure(f"The Raw Data View listed no {spec.packet} {spec.unit} within {SETTLE_TIMEOUT} s.")


# --- Setup ------------------------------------------------------------------------------------
def rate_boxes(spec):
    """Every RS232 rate box of the Output Type: the packet at 1 Hz, the rest OFF."""
    return {
        f"rs232{box}Cb": RATE if packet == spec.packet else packet_log.RATE_OFF
        for packet, box in (spec.boxes or packet_log.BOXES).items()
    }


def start_gui():
    print("[INFO] Launching the GUI.", flush=True)
    app, window = launch_app()
    return Gui("RS232", app, window)


def connect(gui, port, log):
    [(final_status, _)] = connect_both([(gui, port)])
    connected, text = checks.check_connected(gui.window, gui.controls, final_status, port, checks.EXPECTED_DEVICE_NAME)
    log.append(f"RS232 ({port}):\n{text}")
    if not connected:
        raise packet_log.RowFailure("The GUI did not connect.")


def save_output(spec, gui, log):
    """Save the Output Type with only the spec's packet at 1 Hz on RS232 (the Raw Data View is closed, so it cannot cover the Save button)."""
    checks.bring_to_front(gui.window)
    steps = [{"rs232OpTypeCb": spec.output_type}, rate_boxes(spec)]
    if not settings_save.save_tab(gui, OUTPUT_TAB, steps, SAVE_BUTTON, SAVED_STATUS, packet_log.OUTPUT_BEFORE_BOXES, log):
        raise packet_log.RowFailure("The Output settings were not saved.")
    log.append(
        f"Output settings saved: RS232 {spec.output_type}, {spec.packet} {RATE} Hz, every other RS232 "
        f"{'sentence' if spec.output_type == 'NMEA' else 'packet'} {packet_log.RATE_OFF}."
    )


def open_raw_view(gui, log):
    """Open the Raw Data View, drag it to the right edge of the GUI window; returns its text field."""
    checks.bring_to_front(gui.window)
    pane = open_view(gui.window, *RAW_DATA_VIEW)
    raw = config_view.find_controls(pane, (raw_data.RAW_TEXT_HELP_TEXT,), "Edit")[raw_data.RAW_TEXT_HELP_TEXT]
    size = view_checks.settled_rectangle(pane)
    left = visible_frame(gui.window)[2] - LAYOUT_GAP - size.width()
    moved = view_checks.move_view_to(pane, left, size.top)
    log.append(f"Raw Data View moved to the right: from ({size.left}, {size.top}) to ({moved.left}, {moved.top}).")
    return raw


def close_pane(gui, name, pane_help_text):
    """Close the view with its title pane's Close button; one that is already closed is left."""
    try:
        checks.bring_to_front(gui.window)
        pane = next((item for item in view_checks.title_panes(gui.window) if help_text(item) == pane_help_text), None)
        if pane is not None:
            view_checks.close_view_pane(gui.window, pane, pane_help_text)
    except Exception as error:
        print(f"[WARN] Could not close the {name}: {type(error).__name__}: {error}", flush=True)


def close_view(gui, view):
    close_pane(gui, view.name, view.pane_help_text)


def gui_state(gui, named, details):
    """Add the checks that the GUI is still connected and shows no dialog."""
    connected, state = packet_log.connection_state(gui)
    open_dialogs = [(window.window_text() or "").strip() for window in dialogs(gui.app, gui.window)]
    named["the GUI is still connected"] = connected
    named["no dialog is open"] = not open_dialogs
    details.append(f"{state}; dialogs: {open_dialogs or 'none'}")


# --- One view of the packet -------------------------------------------------------------------
def sample(spec, raw, read):
    """Until FRAMES new frames are listed: read the view against each one. Returns ``(frames, skipped)``.

    ``read(values)`` reads the open view against a decoded frame (``read_fields`` for text fields, ``until_shown`` with
    ``ins_reading`` / ``hw_reading`` for the Diagnostic View rows). ``frames`` has one dict per frame the Raw Data View listed (``line``,
    ``values``, ``problem``, and ``shown`` as ``read`` gives it, None if the frame was not read); ``skipped`` counts frames
    that were listed together with a newer one, so only the newest of them could be read.
    """
    stream = raw_data.Stream(raw_lines(spec, raw))
    frames, skipped = [], 0
    began = time.monotonic()
    deadline = began + FRAMES / RATE_HZ + SAMPLE_GRACE
    while len(frames) < FRAMES and time.monotonic() < deadline:
        known = len(stream.entries)
        stream.update(raw_lines(spec, raw), time.monotonic() - began)
        new = stream.entries[known:]
        if not new:
            time.sleep(RAW_POLL)
            continue
        skipped += len(new) - 1
        for line, seen in new:
            values, problem = decode_line(spec, line)
            frames.append({"line": line, "values": values, "problem": problem, "seen": seen, "shown": None})
        newest = frames[-1]
        if newest["values"] is not None:
            newest["shown"] = read(newest["values"])
    return frames[:FRAMES], skipped


def word_mismatches(helper, packet, view, problems):
    """What differs between the status word read from the Diagnostic View (``helper``: diagnostic_ins_status or
    diagnostic_hw_status) and the frame's ``packet``, in the bits the view shows, and every indicator that could not be read
    as a bit; empty if they are equal."""
    wrong = [
        f"{diagnostic_view.name_of(led)} ({led}) is {seen}" if led in diagnostic_view.LED_NAMES else f"{led}: {seen}"
        for led, seen in problems
    ]
    if (view ^ packet) & helper.SHOWN_MASK:
        wrong += [f"{what} (Raw Data {packet_value}, view {view_value})" for what, packet_value, view_value in helper.differences(packet, view)]
    return wrong


def ins_reading(window, leds, packet):
    """One reading of the INS status row: the 32-bit INS_STS the Filter Source LEDs show (helpers/diagnostic_ins_status.py)
    and what differs from the frame's INS_STS ``packet``."""
    view, problems = diagnostic_ins_status.read_ins_status(window, leds)
    return view, word_mismatches(diagnostic_ins_status, packet, view, problems)


def hw_reading(window, leds, packet):
    """One reading of the hardware status row: the 32-bit HW_STS the health LEDs and the reset flag show
    (helpers/diagnostic_hw_status.py) and what differs from the frame's HW_STS ``packet``."""
    view, problems = diagnostic_hw_status.read_hw_status(window, leds)
    return view, word_mismatches(diagnostic_hw_status, packet, view, problems)


# view.status -> (the helper that reads the Diagnostic View as a 32-bit word, the decoded value it is compared with, what
# the word is read from, one reading)
STATUS_ROWS = {
    "INS_STS": (diagnostic_ins_status, "ins_status", "Filter Source LEDs", ins_reading),
    "HW_STS": (diagnostic_hw_status, "hw_status", "health LEDs and reset flag", hw_reading),
}


def until_shown(reading):
    """Call ``reading()`` -> ``(shown, mismatches)`` until it has no mismatch or VIEW_TIMEOUT passed.

    Returns ``(shown, seconds until it had no mismatch or None, mismatches of the last reading)``.
    """
    began = time.monotonic()
    while True:
        shown, wrong = reading()
        if not wrong:
            return shown, time.monotonic() - began, wrong
        if time.monotonic() - began >= VIEW_TIMEOUT:
            return shown, None, wrong
        time.sleep(VIEW_POLL)


def status_checks(view, frames):
    """``(checks, details)`` of a Diagnostic View row: the status word read from the view against every frame's."""
    helper, key, source, _ = STATUS_ROWS[view.status]
    results = [(k, frame, frame["shown"]) for k, frame in enumerate(frames, start=1) if frame["shown"] is not None]
    late = [k for k, _, (_, seconds, _) in results if seconds is None]
    named = {
        f"{view.name}: the {view.status} read from the {source} equals the frame's {view.status} (the {helper.SHOWN_BITS} "
        f"bits the view shows), for every one of the {FRAMES} frames within {VIEW_TIMEOUT} s": len(results) == FRAMES and not late
    }
    details = [
        f"{view.status} of every frame: received in the Raw Data View, and read from the Diagnostic View's {source} "
        f"(compared in the {helper.SHOWN_BITS} bits the view shows):"
    ]
    for k, frame, (seen, _, wrong) in results:
        packet = frame["values"][key]
        hidden = helper.hidden_set(packet)
        details.append(f"  frame {k}  Raw Data View   0x{packet:08X} = {grouped(packet)}" + (f"  ({', '.join(hidden)}: not shown)" if hidden else ""))
        details.append(f"  {' ' * len(str(k))}        Diagnostic View 0x{seen:08X} = {grouped(seen)}  {verdict(wrong)}")
    return named, details


def grouped(word):
    """A 32-bit word in binary, in groups of four bits."""
    bits = f"{word:032b}"
    return " ".join(bits[i:i + 4] for i in range(0, 32, 4))


def verdict(wrong):
    """MATCH, or NOT MATCH and what differs."""
    if not wrong:
        return "MATCH"
    return "NOT MATCH: " + ", ".join(wrong[:SHOWN]) + (f", ... and {len(wrong) - SHOWN} more" if len(wrong) > SHOWN else "")


def checks_of(spec, view, found, missing, frames, skipped):
    """``(checks, details)`` of the frames listed while the view was open and what its fields showed."""
    problems = [f"  frame {k}: {frame['line'][:40]}...: {frame['problem']}" for k, frame in enumerate(frames, start=1) if frame["problem"]]
    if spec.time_stamped:
        times = [nav_para1.frame_key(frame["values"]) / 1e6 for frame in frames if frame["values"] is not None]
        tolerance, spacing = PERIOD_TOLERANCE, "time stamps are"
    else:
        times = [frame["seen"] for frame in frames if frame["values"] is not None]
        tolerance, spacing = ARRIVAL_TOLERANCE, "frames were first seen (the packet has no time stamp)"
    smallest, largest, bad = nav_para1.period_problems(times, 1 / RATE_HZ, tolerance)
    unread = [k for k, frame in enumerate(frames, start=1) if frame["values"] is not None and frame["shown"] is None]
    named = {
        f"every {'indicator' if view.status else 'field'} of the {view.name} was found by its help text": not missing,
        f"the Raw Data View listed {FRAMES} new frames in {FRAMES / RATE_HZ + SAMPLE_GRACE:.0f} s ({len(frames)} listed)": len(frames) == FRAMES,
        f"the Raw Data View lists only whole {spec.packet} {spec.unit}s with a valid {'checksum' if spec.output_type == 'NMEA' else 'CRC'}": bool(frames) and not problems,
        f"the frames' {spacing} {1 / RATE_HZ:.0f} s apart +/- {tolerance} s (consecutive, no frame lost)": len(times) > 1 and not bad,
        f"every frame was held against the view, none arrived together with a newer one ({skipped} skipped)": not unread,
    }
    details = [f"{len(frames)} new frames listed" + (f"; time stamp steps {smallest:.3f} .. {largest:.3f} s" if times[1:] else "")]
    if missing:
        details.append(f"{'Indicators' if view.status else 'Fields'} not found: {missing}")
    if problems:
        details += [f"Lines that are not whole {spec.packet} {spec.unit}s:"] + problems[:SHOWN]
    if bad:
        details.append(f"Steps that are not {1 / RATE_HZ:.0f} s: " + ", ".join(f"step {number}: {step:.3f} s" for number, step in bad[:SHOWN]))
    if unread:
        details.append(f"Frames that were not read against the view: {unread}")
    if view.status:
        status_named, status_details = status_checks(view, frames)
        named.update(status_named)
        details += status_details
    for index, (item, _) in enumerate(found):
        name = f"{view.name} {item.name} ({item.help_text})"
        results = [(k, frame, frame["shown"][index]) for k, frame in enumerate(frames, start=1) if frame["shown"] is not None]
        wrong = [(k, frame, text) for k, frame, (text, seconds) in results if seconds is None]
        named[f"{name} shows the value of every one of the {FRAMES} frames within {VIEW_TIMEOUT} s"] = len(results) == FRAMES and not wrong
        for k, frame, (text, seconds) in results:
            places = decimals(text)  # the expected value is printed with the decimals the GUI shows
            expected = [expected_text(frame["values"][key], DEFAULT_DECIMALS if places is None else places) for key in item.keys]
            details.append(
                f"  {name}, frame {k}: expected {expected}, shown '{text}'"
                + (f" after {seconds:.2f} s" if seconds is not None else " - NOT shown within the time")
            )
    return named, details


def run_view(spec, row, view, gui, raw, log):
    """Open the view, compare FRAMES consecutive frames with its fields, close it, and finish the row."""
    view_log = list(log)
    try:
        checks.bring_to_front(gui.window)
        pane = open_view(gui.window, view.toolbar_help_text, view.pane_help_text)
        if view.status:
            # a Diagnostic View row: its helper finds the LEDs its table lists once, every reading is then one grab of the
            # screen turned into a 32-bit word (a search per sentence is too slow)
            helper, key, _, reading = STATUS_ROWS[view.status]
            leds = helper.find_leds(gui.window, pane)
            found, missing = [], sorted(set(helper.LEDS) - set(leds.rects))
            view_log.append(
                f"{view.name} opened for the {view.status}; {len(leds.rects)} indicators found" + (f", missing {missing}" if missing else "") + "."
            )

            def read(values):
                return until_shown(lambda: reading(gui.window, leds, values[key]))
        else:
            controls = find_fields(pane, [item.help_text for item in view.fields])
            found = [(item, controls[item.help_text]) for item in view.fields if item.help_text in controls]
            missing = [item.help_text for item in view.fields if item.help_text not in controls]
            view_log.append(f"{view.name} opened; {len(found)} of {len(view.fields)} fields found" + (f", missing {missing}" if missing else "") + ".")

            def read(values):
                return read_fields(found, values, VIEW_TIMEOUT, VIEW_POLL)

        frames, skipped = sample(spec, raw, read)
        view_log.append(f"{len(frames)} new frames of the Raw Data View read against the {view.name}.")
    finally:
        close_view(gui, view)
    named, details = checks_of(spec, view, found, missing, frames, skipped)
    gui_state(gui, named, details)
    packet_log.finish(row, view_log, named, details)


# --- The test ---------------------------------------------------------------------------------
def run_spec(spec, rows, gui, log):
    """One packet of the session: save it alone at 1 Hz, open the Raw Data View, run its rows, close the Raw Data View.

    A packet whose setup fails fails its own rows ("Setup failed: ...") and the session goes on with the next one.
    """
    spec_log = list(log)
    try:
        save_output(spec, gui, spec_log)
        raw = open_raw_view(gui, spec_log)
        wait_for_packet(spec, raw, spec_log)
    except Exception as error:
        close_pane(gui, "Raw Data View", RAW_DATA_VIEW[1])
        packet_log.fail_all(rows.values(), f"Setup failed: {packet_log.reason(error)}", "\n\n".join(spec_log + [packet_log.reason(error)]))
        return
    try:
        for number, view in enumerate(spec.views):
            row = rows[spec.row_id(number)]
            try:
                run_view(spec, row, view, gui, raw, spec_log)
            except Exception as error:
                print(f"[ERROR] {view.name}: {type(error).__name__}: {error}", flush=True)
                row.fail(f"Sampling failed: {packet_log.reason(error)}", "\n\n".join(spec_log + [f"{type(error).__name__}: {error}"]))
    finally:
        close_pane(gui, "Raw Data View", RAW_DATA_VIEW[1])


def run_all(specs):
    """Run every row of every spec in one GUI session (connect once) and write the report; returns the exit code."""
    rows_of = {spec.packet: build(spec) for spec in specs}
    rows = {row_id: row for spec_rows in rows_of.values() for row_id, row in spec_rows.items()}
    if not ensure_ports_selected():
        return 1
    gui, log, fatal_error = None, [], None
    try:
        port, problem = resolve_ports()["RS232"]
        if problem is not None:
            print(f"[FAIL] {problem}", flush=True)
            packet_log.fail_all(rows.values(), "RS232 port not connected.", problem)
        else:
            gui = start_gui()
            try:
                connect(gui, port, log)
            except Exception as error:
                packet_log.fail_all(rows.values(), f"Setup failed: {packet_log.reason(error)}", "\n\n".join(log + [packet_log.reason(error)]))
            else:
                for spec in specs:
                    run_spec(spec, rows_of[spec.packet], gui, log)
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        packet_log.fail_all([row for row in rows.values() if not row.done], "Test did not complete.", "\n\n".join(log + [fatal_error]))
    finally:
        try:
            write_rows(rows, fatal_error)
        finally:
            if gui is not None:
                gui.close()
    return summarize(rows)


def run(spec):
    """Run every row of one spec's test and write the report; returns the exit code."""
    return run_all([spec])
