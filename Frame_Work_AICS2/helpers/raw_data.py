"""The Raw Data view of AICS v2: its counter line "Frames <n>   NMEA <n>   Lost bytes <n>   Lines not shown <n>"
(RawDataView.updateCounters; measured 2026-12-11, GEN-019), shown below the list of received frames.
"""

import re

from Frame_Work_AICS2.helpers.ui_find import wait_until
from Frame_Work_AICS2.helpers.views import window_texts

RAW_DATA = "Raw Data"
COUNTERS = re.compile(r"^Frames (\d+) {3}NMEA (\d+) {3}Lost bytes (\d+)")
FLOW_TIMEOUT = 3  # s: for a frame count to show or rise (the simulator sends at least 1 frame a second)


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
