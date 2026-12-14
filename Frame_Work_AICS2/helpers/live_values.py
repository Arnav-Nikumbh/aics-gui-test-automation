"""Reading the values of the live views (Cockpit, Velocity, ...): a row is a caption, the value and its unit
(LiveValue.java), each a Label, so in tree order each is a Text listed twice: "ROLL", "ROLL", "10.42", "10.42",
"°", "°" (measured 2026-12-11). Captions are shown upper case in the instrument plates (ROLL, PITCH, HEADING, SPEED)
and as written in the rows (North, Vel X, ...). A value is "No data" while it is older than 1 s (STALE_AFTER_MS).
All texts come from one cached UIA read (views.window_texts, about 0.1 s).
"""

import re
import time

from Frame_Work_AICS2.helpers.ui_find import POLL_INTERVAL
from Frame_Work_AICS2.helpers.views import window_texts

NO_DATA = "No data"
NUMBER = re.compile(r"^-?\d+\.(\d+)$")


def value_and_unit(names, caption):
    """(value, unit) after the first Text named ``caption`` in ``names`` (window texts in tree order), or
    (None, None) if the caption is not there."""
    if caption not in names:
        return None, None
    index = names.index(caption)
    while index < len(names) and names[index] == caption:
        index += 1
    value = names[index] if index < len(names) else None
    while index < len(names) and names[index] == value:
        index += 1
    return value, (names[index] if index < len(names) else None)


def read_values(window, captions):
    """{caption: (value, unit)} from one read of the window."""
    names = window_texts(window)
    return {caption: value_and_unit(names, caption) for caption in captions}


def decimals_of(value):
    """Number of decimals of a shown number ("10.42" -> 2), or None if it is not a number."""
    match = NUMBER.match(value or "")
    return len(match.group(1)) if match else None


def all_numbers(values):
    return all(decimals_of(value) is not None for value, _ in values.values())


def wait_for_change(window, captions, before, timeout, seen_no_data=None):
    """Read ``captions`` until their values differ from ``before`` ({caption: (value, unit)}) and are all numbers;
    return (values, seconds) or (last values, None) after ``timeout`` s. Captions showing "No data" on the way are
    added to ``seen_no_data`` (a list) if given."""
    start = time.monotonic()
    values = read_values(window, captions)
    while True:
        if seen_no_data is not None:
            seen_no_data.extend(caption for caption, (value, _) in values.items() if value == NO_DATA)
        changed = [value for value, _ in values.values()] != [value for value, _ in before.values()]
        if changed and all_numbers(values):
            return values, time.monotonic() - start
        if time.monotonic() - start > timeout:
            return values, None
        time.sleep(POLL_INTERVAL / 4)
        values = read_values(window, captions)
