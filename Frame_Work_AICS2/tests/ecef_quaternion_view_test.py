"""GEN-031: ECEF & Quaternion view against Raw Data.

The setup, the watch of 5 new NAV_PARA2 (0xA2A2) lines, the checks and the history rule are in
helpers/view_vs_raw.py. The view (EcefQuaternionView) is two sensor cards: QUATERNION Q0 to Q3 (no unit) and ECEF
POSITION X, Y, Z ("m"), all with 4 decimals as in v1.3 (ValueCatalog.QUATERNION_DECIMALS). NAV_PARA2 (the
OCT3-NS7700T layout, binaryOverrides) carries q0 to q3 as f32 at frame bytes 24 to 36 and ECEF X, Y, Z as f64 at bytes
52, 60 and 68. A quaternion has no unit: its empty unit Label is not read, so each value must be followed by the next
caption, not by a unit text (view_vs_raw.UNITS).
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.view_vs_raw import FRAMES, NAV_PARA2, NO_UNIT, SHOW_LIMIT, Spec, number, run

QUATERNION, ECEF = "QUATERNION", "ECEF POSITION"

SPEC = Spec(
    "GEN-031",
    "ECEF & Quaternion view against Raw Data",
    "ECEF & Quaternion",
    [number(f"Q{index}", NAV_PARA2, f"att.q{index}", NO_UNIT, 4, card=QUATERNION) for index in range(4)]
    + [number(axis, NAV_PARA2, f"nav.ecef{axis}", "m", 4, card=ECEF) for axis in "XYZ"],
    f"For {FRAMES} new NAV_PARA2 frames, QUATERNION Q0 to Q3 (no unit) and ECEF POSITION X, Y, Z (m) equal the "
    f"frame with 4 decimals, within {SHOW_LIMIT:g} s of the line.",
)

if __name__ == "__main__":
    raise SystemExit(run(SPEC))
