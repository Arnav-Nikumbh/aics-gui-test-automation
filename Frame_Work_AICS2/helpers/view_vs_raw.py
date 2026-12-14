"""A live view against Raw Data (workbook GEN-024 and the next live-view cases): the shared flow and checks.

Setup: simulator (OCT3-NS7700T) at 1 Hz; AICS v2 started and connected; the view and Raw Data open side by side
(Windows menu > Tile); angles in degrees (if "rad" is selected, from a saved setting, "deg" is pressed). Every saved
setting the spec names (always the angle unit) is read first and put back exactly at the end.
Steps: watch Raw Data until FRAMES new lines of each message feeding the view have appeared; decode each
(binary_frames, as AICS's TelemetryDecoder) and read the view's values from the same reads (one cached UIA read
every ~0.1 s gives both the lines and the values). Then the spec's own steps (``extra``), if any.
Checks, per message: FRAMES new lines, each a whole frame (header, length, check byte); for each, the view's fields
fed by it show the frame's values no later than SHOW_LIMIT s after the line was first read: a number with the
field's unit and number of decimals, within half its last digit of the decoded value (as "%.<n>f"); a status text
equal to the status word's text (status_model.decode).

History rule: the values shown are kept from every read with the times first and last seen. A line passes if the
view shows its values when the line is first read (0 s) or within SHOW_LIMIT s after, or if it had shown them earlier
in the watch and already moved on before the line was read: a view cannot be blamed for a line read late, so that
counts too and is logged as an observation with how much earlier. The simulator's attitude, velocity and position
change every frame, so a match names one frame; constant values (the GNSS fix) are simply still shown. Measured
2026-12-11 with the Cockpit (GEN-024): in about half the runs one NAV_PARA1 line (about the 8th frame after
connecting) was first read together with the next one, 1.0-1.15 s after the Cockpit showed its values; every other
line within 0.25 s. Whether Raw Data showed it late on screen or only UIA lagged is not known. Raw Data's list is
virtualised, so a line can also be read after a newer one.
"""

import time
import traceback
from dataclasses import dataclass, field
from typing import Callable, Optional

from Frame_Work_AICS2.helpers.binary_frames import decode, frame_problems, message_definitions, message_id, parse_line
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.live_values import decimals_of, value_and_unit
from Frame_Work_AICS2.helpers.main_window import angle_unit_buttons, press_angle_unit, selected_angle_units
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.preferences import ANGLE_UNIT, read_raw, restore
from Frame_Work_AICS2.helpers.raw_data import RAW_DATA
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.status_model import ProductStatus
from Frame_Work_AICS2.helpers.status_model import decode as decode_status
from Frame_Work_AICS2.helpers.views import choose_in_windows_menu, layout, open_view, overlap, visible_parts
from Frame_Work_AICS2.helpers.views import window_texts

PRODUCT = "OCT3-NS7700T"
RATE = 1  # Hz
FRAMES = 5  # new lines checked per message (workbook)
SHOW_LIMIT = 1.0  # s: from the line's first read to the view showing its values (workbook)
WATCH_TIMEOUT = 15  # s: for FRAMES new lines of every message at 1 Hz
READ_PAUSE = 0.05  # s between reads (each read takes about 0.1 s)
NAV_PARA1, NAV_PARA2, GPS_PARA = 0xAAA1, 0xA2A2, 0xA2A4
DEGREES = "°"


@dataclass
class Field:
    """One value of a view: its caption as shown (plates are upper case), the message that feeds it, and what it
    must show for a frame's decoded values: ``expected(decoded)`` is a number (shown with ``unit`` and ``decimals``)
    or, when ``decimals`` is None, a status text (no unit after it)."""

    caption: str
    message: int
    expected: Callable
    unit: Optional[str] = None
    decimals: Optional[int] = None
    note: str = ""  # how the value is worked out, when it is not a field of the frame, e.g. "= sqrt(N² + E²)"


def number(caption, message, quantity, unit, decimals, note=""):
    """A field showing the decoded ``quantity`` (in AICS's units) with ``unit`` and ``decimals``."""
    return Field(caption, message, lambda decoded: decoded[quantity], unit, decimals, note)


def status_text(caption, message, product, key):
    """A field showing the text of status item ``key`` (e.g. "gps.fixType") of the product's status word."""
    item = next(item for items in ProductStatus(product).words.values() for item in items if item.key == key)
    quantity = "status." + (item.word[:-len("Status")] if item.word.endswith("Status") else item.word)
    return Field(caption, message, lambda decoded: decode_status(item, item.extract(int(decoded[quantity])))[1])


@dataclass
class Spec:
    case: str
    name: str
    view: str
    fields: list
    expected_output: str
    saved_settings: list = field(default_factory=list)  # preference names to put back at the end (angle unit too)
    prepare: Optional[Callable] = None  # prepare(log): after the simulator started, before AICS starts
    extra: Optional[Callable] = None  # extra(window, log, checks): more steps and named checks after the frames


def shows(item, value, unit, expected):
    """True if a shown (value, unit) is ``item``'s expected value."""
    if item.decimals is None:
        return value == expected
    return (unit == item.unit and decimals_of(value) == item.decimals
            and abs(float(value) - expected) <= 0.5 * 10 ** -item.decimals * (1 + 1e-6))


def show_expected(item, expected):
    return expected if item.decimals is None else f"{expected:.{item.decimals + 2}f}"


def describe(fields):
    """The fields for a check name: captions grouped by unit and decimals."""
    groups = {}
    for item in fields:
        key = "the status word's text" if item.decimals is None else f"{item.unit} with {item.decimals} decimals"
        groups.setdefault(key, []).append(item.caption + (f" {item.note}" if item.note else ""))
    return "; ".join(f"{' and '.join(captions)} ({key})" for key, captions in groups.items())


def read(window, fields):
    """({(message id, frame bytes): frame} of the lines of the fields' messages, {caption: (value, unit)})."""
    names = window_texts(window)
    wanted = {item.message for item in fields}
    frames = {}
    for name in names:
        frame = parse_line(name)
        if frame and len(frame) > 8 and message_id(frame) in wanted:
            frames[(message_id(frame), frame)] = frame
    return frames, {item.caption: value_and_unit(names, item.caption) for item in fields}


def watch(window, view, fields, definitions, log):
    """Watch for FRAMES new lines of each message; return {message id: [(problems, expected, shown, seconds)]}:
    seconds from the line's first read to the view showing its values (0 if already shown then; negative if the view
    had shown them and moved on before the line was read), or None."""
    by_message = {}
    for item in fields:
        by_message.setdefault(item.message, []).append(item)
    known, _ = read(window, fields)
    known = set(known)
    shown_at = {message: {} for message in by_message}  # {message: {shown values (tuple): [first, last read]}}
    results = {message: [] for message in by_message}
    pending = []  # [message, frame, expected, line first read at]
    deadline = time.monotonic() + WATCH_TIMEOUT
    while time.monotonic() < deadline and (pending or any(len(done) < FRAMES for done in results.values())):
        frames, shown = read(window, fields)
        now = time.monotonic()
        for message, items in by_message.items():
            values = tuple((item.caption, shown[item.caption]) for item in items)
            shown_at[message].setdefault(values, [now, now])[1] = now
        for key, frame in frames.items():
            if key in known:
                continue
            known.add(key)
            message = key[0]
            if len(results[message]) + sum(1 for entry in pending if entry[0] == message) < FRAMES:
                decoded = decode(frame, definitions[message])
                pending.append([message, frame, {item.caption: item.expected(decoded) for item in by_message[message]},
                                now])
        for entry in list(pending):
            message, frame, expected, appeared = entry
            items = by_message[message]
            spans = [(first, last, values) for values, (first, last) in shown_at[message].items()
                     if all(shows(item, *dict(values)[item.caption], expected[item.caption]) for item in items)]
            if not spans and now - appeared <= SHOW_LIMIT:
                continue
            pending.remove(entry)
            on_screen = [span for span in spans if span[1] >= appeared]  # shown at or after the line's first read
            match = min(on_screen or spans, key=lambda span: span[0], default=None)
            seconds = None if match is None else max(0.0, match[0] - appeared) if on_screen else match[0] - appeared
            if seconds is not None and seconds > SHOW_LIMIT:
                seconds = None
            values = dict(match[2]) if match else shown
            results[message].append((frame_problems(frame), expected, values, seconds))
            when = (f"(not the frame's values by {SHOW_LIMIT:g} s after the line)" if seconds is None else
                    f"{seconds:.2f} s after the line" if seconds >= 0 else f"{-seconds:.2f} s before the line was read")
            log.append(f"{definitions[message]['name']} line {len(results[message])}: decoded "
                       + ", ".join(f"{item.caption} {show_expected(item, expected[item.caption])}" for item in items)
                       + f"; {view} " + ", ".join(f"{item.caption} {values[item.caption][0]}"
                                                  + (f" {values[item.caption][1]}" if item.unit else "")
                                                  for item in items)
                       + f" {when}" + (f"; frame problems: {frame_problems(frame)}" if frame_problems(frame) else "")
                       + ".")
        time.sleep(READ_PAUSE)
    return results


def frame_checks(view, fields, definitions, results, log, checks):
    """Add the per-message checks for ``results`` of ``watch`` to ``checks``."""
    for message, done in results.items():
        name = definitions[message]["name"]
        items = [item for item in fields if item.message == message]
        delays = [seconds for _, _, _, seconds in done if seconds is not None]
        early = [seconds for seconds in delays if seconds < 0]
        log.append(f"{len(done)} new {name} lines checked; {view} showed their values at "
                   + (", ".join(f"{seconds:+.2f}" for seconds in delays) or "none") + " s from the line's first read"
                   + (f"; {len(early)} line(s) read after the view had already shown their values and moved on "
                      "(observation: Raw Data or UIA lag)" if early else "") + ".")
        checks[f"{FRAMES} new {name} lines appear, each a whole frame (header, length, check byte)"] = (
            len(done) == FRAMES and not any(problems for problems, _, _, _ in done))
        checks[f"For each {name} line the view shows the frame's values within {SHOW_LIMIT:g} s: {describe(items)}"] = (
            len(done) == FRAMES and len(delays) == FRAMES)


def open_side_by_side(window, view, log):
    """Open ``view`` and Raw Data, tile them; return True if both are open and do not overlap."""
    for title in (view, RAW_DATA):
        if open_view(window, title) is None:
            raise RuntimeError(f"{title} did not open")
    choose_in_windows_menu(window, "Tile")
    frames = {frame.title: frame for frame in layout(window)[1]}
    log.append(f"{view} and {RAW_DATA} tiled: " + "; ".join(
        f"{title}: Close {frame.close_rect}, content {frame.content_rect}" for title, frame in frames.items()) + ".")
    return set(frames) == {view, RAW_DATA} and not any(
        overlap(a, b) for a in visible_parts(frames[view]) for b in visible_parts(frames[RAW_DATA]))


def run(spec):
    """Run one live-view case; return the exit code (0 = passed)."""
    row = Row(spec.case, spec.name, spec.expected_output)
    running = simulator = None
    log, fatal_error, checks = [], None, {}
    saved = {name: read_raw(name) for name in [ANGLE_UNIT] + list(spec.saved_settings)}
    try:
        try:
            simulator = start_simulator(PRODUCT, rate=RATE)
            if spec.prepare:
                spec.prepare(log)
            running = launch_app()
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start.", "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        window = running.window
        wait_for_start_screen(window, log)
        seconds, _ = connect(window, PRODUCT)
        if seconds is None:
            raise RuntimeError(f"\"{connected_text(PRODUCT)}\" not shown after pressing Connect")
        log.append(f"Connected in {seconds:.2f} s.")
        buttons = angle_unit_buttons(window)
        if selected_angle_units(buttons) != ["deg"]:
            press_angle_unit(window, buttons, "deg")
            log.append(f"\"rad\" was selected (saved {saved[ANGLE_UNIT]!r}); pressed \"deg\".")
        side_by_side = open_side_by_side(window, spec.view, log)
        checks[f"Setup: {spec.view} and {RAW_DATA} open side by side, angles in degrees"] = (
            side_by_side and selected_angle_units(buttons) == ["deg"])

        definitions = message_definitions(PRODUCT)
        results = watch(window, spec.view, spec.fields, definitions, log)
        frame_checks(spec.view, spec.fields, definitions, results, log, checks)
        if spec.extra:
            spec.extra(window, log, checks)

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
            close_app(running)
            stop_simulator(simulator)
            not_back = [name for name, raw in saved.items() if read_raw(name) != raw and not restore(name, raw)]
            if not_back:
                row.status = "FAIL"
                row.remarks = (row.remarks + "; " if row.remarks else "") + \
                    f"Saved settings not put back: {', '.join(not_back)}."
        finally:
            write_rows({row.test_case_id: row}, fatal_error)
    return summarize({row.test_case_id: row})


def position_fields(product=PRODUCT):
    """The POSITION and GNSS FIX cards of Position and Map (PositionView, MapView): Latitude and Longitude (NAV_PARA1
    f64 at frame bytes 52 / 60, "°" with 8 decimals), Altitude (ellipsoid) (NAV_PARA1 f32 at byte 68, "m" with 2), Fix
    type and Fix (the GNSS status word of GPS_PARA, items gps.fixType bits 11-14 and gps.fix bit 10)."""
    return [number("Latitude", NAV_PARA1, "nav.lat", DEGREES, 8), number("Longitude", NAV_PARA1, "nav.lon", DEGREES, 8),
            number("Altitude (ellipsoid)", NAV_PARA1, "nav.altEll", "m", 2),
            status_text("Fix type", GPS_PARA, product, "gps.fixType"), status_text("Fix", GPS_PARA, product, "gps.fix")]
