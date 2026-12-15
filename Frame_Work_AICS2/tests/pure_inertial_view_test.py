"""GEN-033: Pure Inertial view against Raw Data.

The setup, the watch of 5 new PURE_INS (0xA2A7) lines, the checks and the history rule are in
helpers/view_vs_raw.py. The view (PureInertialView) is three sensor cards side by side; X, Y, Z repeat in two of them,
so every field names its card:
  - POSITION X, Y, Z: "m", 2 decimals (PURE_INS f32 at bytes 48 to 56);
  - VELOCITY X, Y, Z: "m/s", 2 (bytes 36 to 44);
  - ATTITUDE Roll, Pitch, Heading: "°", 2 (bytes 24 to 32, radians in the frame, shown in degrees).
Only products that send PURE_INS offer the view (capability pureInertialView); OCT3-NS7700T does. That PLX2-NS10,
which does not, shows the view as not available is checked by GEN-010.
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.view_vs_raw import DEGREES, FRAMES, PURE_INS, SHOW_LIMIT, Spec, number, run

SPEC = Spec(
    "GEN-033",
    "Pure Inertial view against Raw Data",
    "Pure Inertial",
    [number(axis, PURE_INS, f"pure.pos{axis}", "m", 2, card="POSITION") for axis in "XYZ"]
    + [number(axis, PURE_INS, f"pure.v{axis.lower()}", "m/s", 2, card="VELOCITY") for axis in "XYZ"]
    + [number(name, PURE_INS, f"pure.{name.lower()}", DEGREES, 2, card="ATTITUDE")
       for name in ("Roll", "Pitch", "Heading")],
    f"For {FRAMES} new PURE_INS frames, POSITION X/Y/Z (m), VELOCITY X/Y/Z (m/s) and ATTITUDE Roll, Pitch, Heading "
    f"(°) equal the frame with 2 decimals, within {SHOW_LIMIT:g} s of the line.",
)

if __name__ == "__main__":
    raise SystemExit(run(SPEC))
