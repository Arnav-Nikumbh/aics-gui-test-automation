"""The Raw Data view of AICS v2: its counter line "Frames <n>   NMEA <n>   Lost bytes <n>   Lines not shown <n>"
(RawDataView.updateCounters; measured 2026-12-11, GEN-019), shown below the list of received frames, the list itself,
and its "Pause" and "Clear" buttons.

The list (RawDataView): each refresh (at most 60 a second) moves up to 200 waiting lines from the session's RawFeed to
the bottom of the list, drops the oldest beyond 1000 lines (MAX_LINES) and scrolls to the last one; while "Pause" is
selected nothing is moved (the RawFeed keeps up to 2000 waiting lines, older ones are dropped and counted as "Lines not
shown"); "Clear" empties the list only, not the counters. UIA lists every line the list holds, oldest first, not only
the lines on screen (2026-12-14: 321 ListItems in 0.17 s on the test PC). While lines are added, a read can come back
with a line out of place (the list's cells are reused while it scrolls): read the list while paused to see it as it is.
"""

import re

from pywinauto.uia_defines import IUIA

from Frame_Work_AICS2.helpers.ui_find import button_with_tooltip, is_gone_error, retry_if_gone, wait_until
from Frame_Work_AICS2.helpers.views import content_elements, window_texts

RAW_DATA = "Raw Data"
MAX_LINES = 1000  # RawDataView.MAX_LINES
COUNTERS = re.compile(r"^Frames (\d+) {3}NMEA (\d+) {3}Lost bytes (\d+)")
COUNTER_LINE = re.compile(r"^Frames (\d+) {3}NMEA (\d+) {3}Lost bytes (\d+) {3}Lines not shown (\d+)$")
FLOW_TIMEOUT = 3  # s: for a frame count to show or rise (the simulator sends at least 1 frame a second)
CLEAR_TOOLTIP = "Remove all lines from the list."  # RawDataView: the "Clear" button
PAUSE_TOOLTIP = "Stop scrolling so a line can be read. New data is still counted."  # the "Pause" toggle button


def clear_button(window):
    """Raw Data's "Clear" button."""
    return button_with_tooltip(window, CLEAR_TOOLTIP)


def clear_lines(window):
    """Press Raw Data's "Clear" (UIA Invoke): the list is emptied; the counters keep counting."""
    clear_button(window).invoke()


def pause_button(window):
    """Raw Data's "Pause" ToggleButton (a UIA Button with the Toggle pattern)."""
    return button_with_tooltip(window, PAUSE_TOOLTIP)


def is_paused(button):
    return button.iface_toggle.CurrentToggleState == 1


def set_paused(button, paused):
    """Press "Pause" (UIA Toggle) if it is not already in the wanted state; return the state read after."""
    if is_paused(button) != paused:
        button.iface_toggle.Toggle()
    return is_paused(button)


def list_element(window):
    """The UIA element of Raw Data's list (views.content_elements)."""
    found = content_elements(window)
    if RAW_DATA not in found:
        raise RuntimeError(f"No list found in the {RAW_DATA} window")
    return found[RAW_DATA]


def list_lines(element):
    """Every line of Raw Data's list, oldest first: the Names of the List's ListItems (one cached UIA call)."""
    uia = IUIA()
    dll, iuia = uia.UIA_dll, uia.iuia
    cache = iuia.CreateCacheRequest()
    cache.AddProperty(dll.UIA_NamePropertyId)
    condition = iuia.CreatePropertyCondition(dll.UIA_ControlTypePropertyId, dll.UIA_ListItemControlTypeId)
    found = element.FindAllBuildCache(dll.TreeScope_Children, condition, cache)
    return [found.GetElement(index).CachedName or "" for index in range(found.Length)]


class CounterLine:
    """Fast reads of Raw Data's counter line: its Text is found once (one cached read of the window), then only its
    Name is read (a few ms, also with 1000 lines in the list)."""

    def __init__(self, window):
        self.window = window
        self.element = self._find()

    def _find(self):
        uia = IUIA()
        dll, iuia = uia.UIA_dll, uia.iuia
        cache = iuia.CreateCacheRequest()
        cache.AddProperty(dll.UIA_NamePropertyId)
        condition = iuia.CreatePropertyCondition(dll.UIA_ControlTypePropertyId, dll.UIA_TextControlTypeId)

        def read():
            found = iuia.ElementFromHandle(self.window.handle).FindAllBuildCache(dll.TreeScope_Descendants, condition,
                                                                                  cache)
            for index in range(found.Length):
                element = found.GetElement(index)
                if COUNTER_LINE.match(element.CachedName or ""):
                    return element
            return None
        element = retry_if_gone(read)
        if element is None:
            raise RuntimeError(f"No {RAW_DATA} counter line shown")
        return element

    def text(self):
        try:
            return self.element.CurrentName or ""
        except Exception as error:  # the label went away (the view rebuilt): find it again
            if not is_gone_error(error):
                raise
            self.element = self._find()
            return self.element.CurrentName or ""

    def read(self):
        """{"frames", "nmea", "lost", "not shown": int} from the counter line, or None if it shows something else."""
        found = COUNTER_LINE.match(self.text())
        if not found:
            return None
        return dict(zip(("frames", "nmea", "lost", "not shown"), (int(group) for group in found.groups())))


def frame_count(window):
    """The frame count of the Raw Data counter line of ``window`` (the main window or a separate window), or None
    if it is not shown."""
    for text in window_texts(window):
        found = COUNTERS.match(text)
        if found:
            return int(found.group(1))
    return None


def frames_rising(window, timeout=FLOW_TIMEOUT):
    """(first count, a higher count) read from Raw Data's counter line within ``timeout`` each; None where not
    seen."""
    first = wait_until(lambda: [frame_count(window)] if frame_count(window) is not None else None, timeout)
    if not first:
        return None, None
    higher = wait_until(lambda: [count for count in [frame_count(window)] if count is not None and count > first[0]],
                        timeout)
    return first[0], higher[0] if higher else None
