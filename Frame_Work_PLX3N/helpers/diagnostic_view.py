"""Diagnostic View: read every indicator as a snapshot and compare snapshots.

The indicators are LEDs: UIA ``Image`` controls whose help text is the fx:id (``fsVelocityExternal``,
``headingAF``, ``failure0``, ...), plus the reset flag text field. A LED has no state in UIA, so its
colour is read from the screen pixels: the GUI is brought to front and the whole window is grabbed
once per snapshot. The view is big (840 x 675), so a test opens it on top only while it reads it
(``open_pane``) and closes it again.

``snapshot`` returns ``{help text: state}`` (green, red, orange, grey or unknown(r, g, b); the reset
flag as its text). ``stable_snapshot`` only accepts a snapshot that was read the same several times,
``diff`` lists what changed between two snapshots.
"""

import time
from contextlib import contextmanager
from dataclasses import dataclass

from PIL import ImageGrab

from Frame_Work_PLX3N.helpers import config_view, view_checks
from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.ui_helpers import help_text


DIAGNOSTIC_VIEW = ("diagnosticsViewButton", "diagnosticsWindow")
RESET_FLAG = "rstFlagTf"
SNAPSHOT_INTERVAL = 1  # seconds between two snapshots of a stable reading
SNAPSHOT_REPEATS = 3  # identical snapshots in a row that make a reading stable
SNAPSHOT_TIMEOUT = 30  # seconds to wait for a stable (and expected) snapshot
REPAINT_SECONDS = 0.2  # let the window repaint after it was brought to front, before the pixels are read

# Filter Source: parameter -> {LED help text: source}. One source is green (active) per parameter.
FILTER_SOURCES = {
    "Position": {"fsPositionGnss": "GNSS", "fsPositionExternal": "External", "fsPositionInertial": "Inertial"},
    "Attitude": {"fsAttitudeGnss": "GNSS", "fsAttitudeExternal": "External", "fsAttitudeInertial": "Inertial"},
    "Heading": {
        "fsHeadingGnss": "GNSS",
        "fsHeadingExternal": "External",
        "fsHeadingInertial": "Inertial",
        "fsHeadingMag": "Int Mag",
        "fsHeadingExtMag": "Ext Mag",
    },
    "Horizontal velocity": {
        "fsVelocityGnss": "GNSS",
        "fsVelocityExternal": "External",
        "fsVelocityInertial": "Inertial",
    },
    "Altitude": {
        "fsAltitudeGnss": "GNSS",
        "fsAltitudeExternal": "External",
        "fsAltitudeInertial": "Inertial",
        "fsAltitudeBaro": "Barometer",
    },
    "Vertical velocity": {
        "fsVerSpdGps": "GNSS",
        "fsVerSpdExt": "External",
        "fsVerSpdInertial": "Inertial",
        "fsVerSpdBaro": "Barometer",
    },
}
ALIGNMENT_FLAGS = {
    "headingAF": "Heading Init",
    "attitudeAF": "Attitude Init",
    "positionAF": "Position Init",
    "altitudeAF": "Altitude Init",
    "velocityAF": "Velocity Init",
    "courseAF": "Coarse Align",
    "fineAF": "Fine Align",
}
# Health LEDs: section -> {LED help text: what it shows} (green OK, red not OK).
HEALTH_LEDS = {
    "Hardware health": {
        "failure0": "GNSS",
        "failure1": "Accelerometer",
        "failure2": "Gyroscope",
        "failure3": "Magnetometer",
        "failure4": "Barometer",
        "failure11": "RAM",
        "failure13": "Config Memory",
        "failure12": "Firmware",
        "failureExtMag": "Ext Magnetometer",
        "failureExtAirSpd": "Ext Air Speed",
        "failure31": "Hardware Version Detection",
    },
    "Overrange": {
        "failure5": "Voltage",
        "failure6": "Temperature",
        "failure7": "Accelerometer Saturation",
        "failure8": "Rate Saturation",
        "failure10": "ComPort Rx Overrun",
    },
    "Calibration health": {
        "failure24": "Accelerometer Temperature",
        "failure25": "Gyroscope Temperature",
        "failure27": "Accelerometer",
        "failure28": "Gyroscope",
        "failure29": "Magnetometer",
    },
}
# The status LEDs are read back as 32-bit words: the Filter Source LEDs as INS_STS by helpers/diagnostic_ins_status.py,
# the health LEDs and the reset flag as HW_STS by helpers/diagnostic_hw_status.py.


def _names():
    names = {RESET_FLAG: "Reset flag"}
    for group, sources in FILTER_SOURCES.items():
        names.update({led: f"{group} / {source}" for led, source in sources.items()})
    names.update(ALIGNMENT_FLAGS)
    for section, leds in HEALTH_LEDS.items():
        names.update({led: f"{section} / {name}" for led, name in leds.items()})
    return names


LED_NAMES = _names()


def name_of(label):
    """A readable name for an indicator's help text."""
    return LED_NAMES.get(label, label)


def _classify(red, green, blue):
    if red < 60 and green > 100 and blue < 60:
        return "green"
    if red > 100 and green < 60 and blue < 60:
        return "red"
    if red > 200 and 120 <= green <= 200 and blue < 80:
        return "orange"
    if abs(red - green) < 25 and abs(green - blue) < 25:
        return "grey"
    return f"unknown({red}, {green}, {blue})"


def _color(picture, rect, bounds):
    """LED colour: the most saturated pixel in the middle row of the square at the control's left edge.

    A LED sits at the left of its box and some boxes are wider than the LED; a grey LED has no
    saturated pixel, so its row is all grey.
    """
    size = max(1, min(rect.width(), rect.height()))
    y = rect.top + rect.height() // 2 - bounds.top
    pixels = [picture.getpixel((x - bounds.left, y))[:3] for x in range(rect.left, rect.left + size)]
    red, green, blue = max(pixels, key=lambda pixel: max(pixel) - min(pixel))
    return _classify(red, green, blue)


def _inside(rect, bounds):
    return (
        rect.width() > 0
        and rect.height() > 0
        and rect.left >= bounds.left
        and rect.top >= bounds.top
        and rect.right <= bounds.right
        and rect.bottom <= bounds.bottom
    )


@contextmanager
def open_pane(window):
    """Open the Diagnostic View on top (its toolbar button), yield its pane, close it again."""
    checks.bring_to_front(window)
    pane = view_checks.open_view(window, *DIAGNOSTIC_VIEW)
    try:
        yield pane
    finally:
        try:
            view_checks.close_view_pane(window, pane, DIAGNOSTIC_VIEW[1])
        except Exception as error:
            # An open view is found again by the next open_view, so this is not fatal.
            print(f"[WARN] Could not close the Diagnostic View: {type(error).__name__}: {error}", flush=True)


@dataclass
class Located:
    """The LEDs of an open Diagnostic View: their screen rectangles and the reset flag field, found once."""

    rects: dict  # help text -> rectangle
    reset: object  # the reset flag text field, None if it was not looked for
    bounds: object  # the GUI window's rectangle the rectangles were read in


def locate(window, pane, help_texts=None, reset_flag=None):
    """Find every LED of the pane and the reset flag field (the slow part of a snapshot, for a test that reads many).

    With ``help_texts`` only the LEDs with those help texts are kept, and the reset flag field is looked for only with
    ``reset_flag=True``. Raises LookupError if no LED is found or a LED lies outside the GUI window (the view does not
    fit on the half screen), because its pixels could not be read. The view must not be moved afterwards.
    """
    leds = {}
    for control in pane.descendants(control_type="Image"):
        text = help_text(control)
        if text and text not in leds and (help_texts is None or text in help_texts):
            leds[text] = control
    if not leds:
        raise LookupError("The Diagnostic View has no LEDs (Image controls with a help text).")
    if reset_flag is None:
        reset_flag = help_texts is None
    reset = config_view.find_controls(pane, (RESET_FLAG,), "Edit")[RESET_FLAG] if reset_flag else None

    bounds = window.rectangle()
    rects = {text: control.rectangle() for text, control in leds.items()}
    hidden = sorted(text for text, rect in rects.items() if not _inside(rect, bounds))
    if hidden:
        raise LookupError(f"Diagnostic View indicators outside the GUI window (the view does not fit): {hidden}")
    return Located(rects, reset, bounds)


def read(window, located):
    """``{help text: state}`` of every located LED (and the reset flag text, if located), from one grab of the screen."""
    bounds = located.bounds
    checks.bring_to_front(window)
    time.sleep(REPAINT_SECONDS)
    picture = ImageGrab.grab(bbox=(bounds.left, bounds.top, bounds.right, bounds.bottom))
    state = {text: _color(picture, rect, bounds) for text, rect in located.rects.items()}
    if located.reset is not None:
        state[RESET_FLAG] = config_view.displayed_text(located.reset) or "(empty)"
    return state


def snapshot(window, pane):
    """``{help text: state}`` of every LED in the pane and the reset flag text (see ``locate`` for what it raises)."""
    return read(window, locate(window, pane))


def stable_snapshot(window, pane, ready=None, timeout=SNAPSHOT_TIMEOUT, interval=SNAPSHOT_INTERVAL, repeats=SNAPSHOT_REPEATS):
    """Read snapshots ``interval`` s apart until ``repeats`` in a row are identical (and ``ready(snapshot)``).

    ``ready`` is an optional condition on a snapshot (e.g. "the velocity sources are External");
    a snapshot that does not meet it restarts the count. Returns ``(snapshot, stable, readings)``:
    the last snapshot, whether it was accepted before ``timeout``, and how many were read.
    """
    deadline = time.monotonic() + timeout
    streak = []
    readings = 0
    while True:
        current = snapshot(window, pane)
        readings += 1
        if ready is not None and not ready(current):
            streak = []
        elif streak and current != streak[-1]:
            streak = [current]
        else:
            streak.append(current)
        if len(streak) >= repeats:
            return current, True, readings
        if time.monotonic() >= deadline:
            return current, False, readings
        time.sleep(interval)


def diff(before, after):
    """``[(help text, was, now)]`` for every indicator that differs between two snapshots."""
    return [
        (label, before.get(label, "not found"), after.get(label, "not found"))
        for label in sorted(set(before) | set(after))
        if before.get(label) != after.get(label)
    ]


def describe(state):
    """Every indicator of a snapshot as readable lines (the reference a test logs)."""
    lines = []
    for group, sources in FILTER_SOURCES.items():
        lines.append(f"{group}: " + ", ".join(f"{source}={state.get(led, 'not found')}" for led, source in sources.items()))
    lines.append(
        "Alignment flags: " + ", ".join(f"{name}={state.get(led, 'not found')}" for led, name in ALIGNMENT_FLAGS.items())
    )
    for section, leds in HEALTH_LEDS.items():
        lines.append(f"{section}: " + ", ".join(f"{name}={state.get(led, 'not found')}" for led, name in leds.items()))
    known = set(LED_NAMES)
    others = {led: value for led, value in state.items() if led not in known}
    if others:
        lines.append("Other indicators: " + ", ".join(f"{led}={value}" for led, value in sorted(others.items())))
    lines.append(f"Reset flag: {state.get(RESET_FLAG, 'not found')}")
    return lines
