"""GEN-028: Position view against Raw Data.

The setup, the watch of 5 new NAV_PARA1 (0xAAA1) and 5 new GPS_PARA (0xA2A4) lines, the checks and the history rule
are in helpers/view_vs_raw.py; the fields are view_vs_raw.position_fields: Latitude and Longitude ("°", 8 decimals),
Altitude (ellipsoid) ("m", 2) from NAV_PARA1, and the GNSS FIX card's Fix type and Fix from GPS_PARA's GNSS status
word (the simulator always has a fix: "GNSS FIX", "Yes").
Recenter (TrackPlot): the track plot zooms so the whole track fits (at least 20 m across) and shows a scale bar
with a round length ("200 m"); "Recenter" (tooltip "Start a new track at the current position.", UIA Invoke) keeps
only the current position. The track is drawn, not readable, so the scale text shows it: the test reads it, presses
Recenter, and the scale must become shorter within RECENTER_TIMEOUT s (a track cut to one point shows the shortest
scale; a track that was not cleared can only keep or grow its scale). Measured 2026-12-14: "200 m" -> "20 m" 0.2 s
after Recenter.
"""

import re
import sys
import time
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.ui_find import find, snapshot
from Frame_Work_AICS2.helpers.view_vs_raw import FRAMES, SHOW_LIMIT, Spec, position_fields, run
from Frame_Work_AICS2.helpers.views import window_texts

RECENTER_TOOLTIP = "Start a new track at the current position."
RECENTER_TIMEOUT = 1.0  # s: from pressing Recenter to the shorter scale (the plot is redrawn at once)
SCALE = re.compile(r"^(\d+(?:\.\d)?) (k?m)$")  # TrackGeometry.scaleText: "%.0f km", "%.0f m" or "%.1f m"


def scale_metres(window):
    """(text, metres) of the track plot's scale text, or (None, None)."""
    for name in window_texts(window):
        match = SCALE.match(name)
        if match:
            return name, float(match.group(1)) * (1000 if match.group(2) == "km" else 1)
    return None, None


def extra(window, log, checks):
    before, metres_before = scale_metres(window)
    buttons = find(snapshot(window), control_type="Button", help=RECENTER_TOOLTIP)
    if len(buttons) != 1:
        raise RuntimeError(f"{len(buttons)} buttons with the tooltip \"{RECENTER_TOOLTIP}\"")
    buttons[0].control.invoke()
    pressed = time.monotonic()
    after, metres_after = scale_metres(window)
    while not (metres_after and metres_before and metres_after < metres_before) \
            and time.monotonic() - pressed < RECENTER_TIMEOUT:
        time.sleep(0.05)
        after, metres_after = scale_metres(window)
    log.append(f"Track scale before Recenter \"{before}\", {time.monotonic() - pressed:.2f} s after \"{after}\".")
    checks[f"\"Recenter\" ({buttons[0].name}) starts a new track: the scale becomes shorter within "
           f"{RECENTER_TIMEOUT:g} s"] = bool(metres_before and metres_after and metres_after < metres_before)


SPEC = Spec(
    "GEN-028",
    "Position view against Raw Data",
    "Position",
    position_fields(),
    f"For {FRAMES} new frames each, Latitude and Longitude equal NAV_PARA1 with 8 decimals (°) and Altitude "
    f"(ellipsoid) with 2 (m), the GNSS FIX card shows Fix type and Fix from GPS_PARA's status word, within "
    f"{SHOW_LIMIT:g} s of the line; \"Recenter\" (tooltip \"Start a new track at the current position.\") clears "
    "the track.",
    extra=extra,
)

if __name__ == "__main__":
    raise SystemExit(run(SPEC))
