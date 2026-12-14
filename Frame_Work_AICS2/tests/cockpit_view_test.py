"""GEN-024: Cockpit view against Raw Data.

The setup, the watch of 5 new NAV_PARA1 (0xAAA1) lines, the checks and the history rule (values shown before a line
was read count, logged) are in helpers/view_vs_raw.py.
Fields (CockpitView, ValueCatalog roll / pitch / heading, LiveValue): ROLL, PITCH and HEADING, NAV_PARA1 f32
radians at frame bytes 24, 28, 32, shown as "%.2f" of Math.toDegrees with the unit "°".
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.view_vs_raw import DEGREES, FRAMES, NAV_PARA1, SHOW_LIMIT, Spec, number, run

SPEC = Spec(
    "GEN-024",
    "Cockpit view against Raw Data",
    "Cockpit",
    [number("ROLL", NAV_PARA1, "att.roll", DEGREES, 2), number("PITCH", NAV_PARA1, "att.pitch", DEGREES, 2),
     number("HEADING", NAV_PARA1, "att.heading", DEGREES, 2)],
    f"For {FRAMES} new NAV_PARA1 (0xAAA1) lines in Raw Data, ROLL, PITCH and HEADING show the frame's values in "
    f"degrees with 2 decimals within {SHOW_LIMIT:g} s of the line; unit \"°\".",
)

if __name__ == "__main__":
    raise SystemExit(run(SPEC))
