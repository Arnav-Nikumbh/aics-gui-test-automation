"""The text fields of the views that show NAV_PARA1 data, read against the frames of the Raw Data Packet View.

``Field`` / ``View`` describe a view's text fields (found by help text, see ``find_fields``); ``raw_lines`` reads the
frames the Raw Data View lists; ``decode_line`` decodes one of them; ``shows`` tells whether a field's text is a value
of a decoded frame, to the last digit the view shows. The decoded values are ``nav_para1.decode`` values (angles in
degrees).
"""

import re
import struct
import time
from dataclasses import dataclass

from Frame_Work_PLX3N.helpers import config_view, nav_para1, packet_log, raw_data, view_checks
from Frame_Work_PLX3N.helpers.ui_helpers import help_text

OPEN_ATTEMPTS = 2  # a toolbar click that opens no view is a UI flake: one more try


@dataclass(frozen=True)
class Field:
    help_text: str  # fx:id (UIA help text) of the text field
    name: str  # what the field is, for messages
    keys: tuple = ()  # nav_para1.decode values it shows; no keys: the field does not carry NAV_PARA1 data
    wrap: int = 0  # 360 for an angle: 359.99 and -0.01 are the same angle


@dataclass(frozen=True)
class View:
    name: str
    toolbar_help_text: str
    pane_help_text: str
    fields: tuple = ()
    tiled: bool = False  # dragged to its own place; the others stay one over another
    status: str = None  # a Diagnostic View row (no text fields): "INS_STS" (Filter Source LEDs) or "HW_STS" (health LEDs, reset flag)


def raw_lines(control):
    """The frames the Raw Data View lists now, oldest first (it keeps only the newest 21)."""
    return raw_data.frame_lines(config_view.displayed_text(control), nav_para1.RAW_PACKETS)


def open_view(window, toolbar_help_text, pane_help_text):
    """``view_checks.open_view``, tried OPEN_ATTEMPTS times."""
    for attempt in range(1, OPEN_ATTEMPTS + 1):
        try:
            return view_checks.open_view(window, toolbar_help_text, pane_help_text)
        except (TimeoutError, LookupError) as error:
            print(f"[WARN] Opening {pane_help_text} failed (attempt {attempt}): {error}", flush=True)
            if attempt == OPEN_ATTEMPTS:
                raise


def wait_for_nav_para1(raw, log, timeout):
    """Wait until the Raw Data View's newest frame is a NAV_PARA1 frame; ``raw`` is its text field."""
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        lines = raw_lines(raw)
        if lines and nav_para1.RAW_PACKETS.classify(lines[-1]):
            log.append(f"The Raw Data View lists a NAV_PARA1 frame as its newest after {time.monotonic() - start:.1f} s.")
            return
        time.sleep(0.2)
    raise packet_log.RowFailure(f"The Raw Data View listed no NAV_PARA1 frame within {timeout} s.")


def read_fields(fields, values, timeout, poll):
    """Read ``[(Field, control)]`` until each shows the frame's ``values`` or ``timeout`` passed.

    Returns ``[(text, seconds until it showed the frame or None)]``, one per field.
    """
    began = time.monotonic()
    result, last, pending = {}, {}, list(range(len(fields)))
    while pending:
        for index in list(pending):
            field, control = fields[index]
            last[index] = config_view.displayed_text(control)
            if shows(field, last[index], values):
                result[index] = (last[index], time.monotonic() - began)
                pending.remove(index)
        if pending and time.monotonic() - began >= timeout:
            break
        if pending:
            time.sleep(poll)
    result.update({index: (last[index], None) for index in pending})
    return [result[index] for index in range(len(fields))]


def find_fields(pane, help_texts):
    """``{help text: control}`` of the text fields of the pane that exist; a help text used twice gives the visible one."""
    found, visible = {}, {}
    for control in pane.descendants(control_type="Edit"):
        text = help_text(control)
        if text not in help_texts:
            continue
        rect = control.rectangle()
        shown = rect.width() > 0 and rect.height() > 0
        if text not in found or (shown and not visible[text]):
            found[text], visible[text] = control, shown
    return found


def decode_line(line):
    """``(values, problem)`` of one Raw Data line: its decoded NAV_PARA1 values, or what is wrong with it."""
    if nav_para1.RAW_PACKETS.classify(line) is None:
        return None, f"not NAV_PARA1: {nav_para1.RAW_PACKETS.header_of(line)}"
    try:
        frame = bytes.fromhex(line)
    except ValueError:
        return None, f"not hex bytes: {line[:40]}"
    if len(frame) != nav_para1.FRAME_SIZE:
        return None, f"{len(frame)} bytes instead of {nav_para1.FRAME_SIZE}"
    problems = nav_para1.frame_problems([frame])
    if problems:
        return None, problems[0].split(": ", 1)[1]
    return nav_para1.decode(frame), None


def decimals(text):
    """Decimals of the first number in the text; None if there is none."""
    found = re.search(r"-?\d+(?:\.(\d+))?", text)
    return None if found is None else len(found.group(1) or "")


def difference(first, second, wrap=0):
    """How far two values are apart; with ``wrap`` (360) angles are compared on the circle."""
    if wrap:
        return abs((first - second + wrap / 2) % wrap - wrap / 2)
    return abs(first - second)


def single(value):
    """The value as a 32-bit float: the GUI keeps these values in single precision (1049812629375.35 is shown as 1049812598784.00)."""
    return struct.unpack("f", struct.pack("f", value))[0]


def expected_text(value, places):
    """The value printed with ``places`` decimals, plus its 32-bit float form when the view would show that instead."""
    text, rounded = f"{value:.{places}f}", f"{single(value):.{places}f}"
    return text if rounded == text else f"{text} (32-bit float: {rounded})"


def shows(field, text, values):
    """True if the field's text is a value of the frame (or that value as a 32-bit float), to the last digit the view shows."""
    found = re.search(r"-?\d+(?:\.(\d+))?", text)
    if found is None:
        return False
    shown, places = float(found.group()), len(found.group(1) or "")
    return any(
        difference(shown, expected, field.wrap) <= 0.5 * 10 ** -places + 1e-9 * abs(expected)
        for key in field.keys
        for expected in (values[key], single(values[key]))
    )
