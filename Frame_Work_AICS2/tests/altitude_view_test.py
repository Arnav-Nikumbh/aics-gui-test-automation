"""GEN-027: Altitude view against Raw Data.

The setup, the watch of 5 new NAV_PARA1 (0xAAA1) lines, the checks and the history rule are in
helpers/view_vs_raw.py. Field (AltitudeView, ValueCatalog.altitude): ALTITUDE (ELLIPSOID), NAV_PARA1 f32 altEll at
frame byte 68, "m" with 2 decimals.
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.view_vs_raw import FRAMES, NAV_PARA1, SHOW_LIMIT, Spec, number, run

SPEC = Spec(
    "GEN-027",
    "Altitude view against Raw Data",
    "Altitude",
    [number("ALTITUDE (ELLIPSOID)", NAV_PARA1, "nav.altEll", "m", 2)],
    f"ALTITUDE (ELLIPSOID) equals the NAV_PARA1 altitude, m, 2 decimals, for {FRAMES} new frames, within "
    f"{SHOW_LIMIT:g} s of the line.",
)

if __name__ == "__main__":
    raise SystemExit(run(SPEC))
