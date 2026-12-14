"""GEN-025: Heading view against Raw Data and heading format.

The setup, the watch of 5 new NAV_PARA1 (0xAAA1) lines, the checks and the history rule are in
helpers/view_vs_raw.py. Field (HeadingView, ValueCatalog.heading): HEADING, NAV_PARA1 f32 radians at frame byte 32,
shown as "%.2f" of Math.toDegrees with the unit "°".
Heading format (HeadingView.showFormat, Session.readHeadingFormatLater, HeadingFormatReader): at every connect AICS
reads the device's heading output format (property 0x0064) and the view shows "Heading format: " + the label of its
value in the descriptor ("0 to ±180" for 1, "0 to 360" for 2) under the compass.
  - Before AICS starts, the test reads 0x0064 from the simulator itself (helpers/device_link.py); after the frames,
    the caption must be "Heading format: " + that value's label.
  - Then AICS disconnects, the test writes the other value to the simulator and reads it back, AICS connects again
    and Heading is opened again (a disconnect closes it): the caption must change to the new value's label within
    CAPTION_TIMEOUT s.
The simulator keeps the written value only while it runs; it is stopped at the end, so nothing stays changed. Its
heading output is always 0 to 360 degrees whatever the setting (SimulatedMotion), so only the caption follows it.
"""

import sys
import time
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.build_files import products
from Frame_Work_AICS2.helpers.connection import connect, disconnect
from Frame_Work_AICS2.helpers.device_link import read_property, write_property
from Frame_Work_AICS2.helpers.view_vs_raw import (
    DEGREES, FRAMES, NAV_PARA1, PRODUCT, SHOW_LIMIT, Spec, number, open_side_by_side, run,
)
from Frame_Work_AICS2.helpers.views import window_texts

VIEW = "Heading"
HEADING_FORMAT = 0x0064
CAPTION_START = "Heading format: "
CAPTION_TIMEOUT = 5  # s: from "Connected" to the caption (AICS reads the setting in the background)
state = {}  # the setting read before AICS started


def format_labels():
    """{value: label} of the heading output format in the product's descriptor."""
    prop = next(item for item in products()[PRODUCT]["properties"] if item.get("id") == f"0x{HEADING_FORMAT:04X}")
    return {choice["value"]: choice["label"] for choice in prop["fields"][0]["enum"]}


def captions(window):
    return sorted({name for name in window_texts(window) if name.startswith(CAPTION_START)})


def prepare(log):
    payload = read_property(HEADING_FORMAT)
    state["start"] = payload[0] if payload else None
    log.append(f"Heading output format read from the simulator before AICS started: {payload!r} "
               f"({format_labels().get(state['start'])!r}).")


def extra(window, log, checks):
    labels = format_labels()
    start = state.get("start")
    shown = captions(window)
    expected = CAPTION_START + labels.get(start, "?")
    log.append(f"Caption under the compass: {shown}; expected \"{expected}\" (setting {start}).")
    checks[f"The caption shows the device's heading format at the first connect (\"{expected}\")"] = (
        shown == [expected])

    other = next(value for value in labels if value != start)
    wanted = CAPTION_START + labels[other]
    seconds, _ = disconnect(window)
    if seconds is None:
        raise RuntimeError("Not disconnected before changing the heading format")
    written = write_property(HEADING_FORMAT, bytes([other]))
    read_back = read_property(HEADING_FORMAT)
    log.append(f"Disconnected in {seconds:.2f} s; wrote {other} ({labels[other]}) to the simulator: reply {written!r}, "
               f"read back {read_back!r}.")
    seconds, _ = connect(window, PRODUCT)
    if seconds is None:
        raise RuntimeError("Not connected again after changing the heading format")
    open_side_by_side(window, VIEW, log)
    start_wait, shown = time.monotonic(), captions(window)
    while shown != [wanted] and time.monotonic() - start_wait < CAPTION_TIMEOUT:
        time.sleep(0.1)
        shown = captions(window)
    waited = time.monotonic() - start_wait
    log.append(f"Connected again in {seconds:.2f} s; caption {shown} {waited:.2f} s after Heading opened.")
    checks[f"After the device's setting is changed to {other} ({labels[other]}) and AICS reconnects, the caption reads "
           f"\"{wanted}\" "
           f"within {CAPTION_TIMEOUT} s"] = read_back == bytes([other]) and shown == [wanted]


SPEC = Spec(
    "GEN-025",
    "Heading view against Raw Data and heading format",
    VIEW,
    [number("HEADING", NAV_PARA1, "att.heading", DEGREES, 2)],
    f"For {FRAMES} new NAV_PARA1 lines HEADING shows the frame's heading (2 decimals, \"°\") within {SHOW_LIMIT:g} s; "
    "the caption under the compass reads \"Heading format: 0 to ±180\" or \"Heading format: 0 to 360\" matching the "
    "device's heading output format, also after the setting is changed and AICS reconnects.",
    prepare=prepare,
    extra=extra,
)

if __name__ == "__main__":
    raise SystemExit(run(SPEC))
