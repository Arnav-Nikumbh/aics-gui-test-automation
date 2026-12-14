"""GEN-026: Velocity view against Raw Data.

The setup, the watch of 5 new NAV_PARA1 (0xAAA1) and 5 new NAV_PARA2 (0xA2A2) lines, the checks and the history rule
are in helpers/view_vs_raw.py. Fields (VelocityView, ValueCatalog), all "m/s" with 2 decimals:
  - North, East, Down: NAV_PARA1 f32 vn / ve / vd at frame bytes 40, 44, 48;
  - SPEED: sqrt(vn² + ve²) of the same NAV_PARA1 frame (TelemetryDecoder.addDerivedValues; no OCT3-NS7700T message
    carries nav.speed itself);
  - Vel X, Vel Y, Vel Z: NAV_PARA2 f32 vx / vy / vz at frame bytes 40, 44, 48 (the product's NAV_PARA2 override).
"""

import math
import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.view_vs_raw import FRAMES, NAV_PARA1, NAV_PARA2, SHOW_LIMIT, Field, Spec, number, run

MS = "m/s"

SPEC = Spec(
    "GEN-026",
    "Velocity view against Raw Data",
    "Velocity",
    [Field("SPEED", NAV_PARA1, lambda decoded: math.sqrt(decoded["nav.vn"] ** 2 + decoded["nav.ve"] ** 2), MS, 2,
           "= sqrt(North² + East²)"),
     number("North", NAV_PARA1, "nav.vn", MS, 2), number("East", NAV_PARA1, "nav.ve", MS, 2),
     number("Down", NAV_PARA1, "nav.vd", MS, 2),
     number("Vel X", NAV_PARA2, "nav.vx", MS, 2), number("Vel Y", NAV_PARA2, "nav.vy", MS, 2),
     number("Vel Z", NAV_PARA2, "nav.vz", MS, 2)],
    f"For {FRAMES} new NAV_PARA1 and {FRAMES} new NAV_PARA2 lines in Raw Data: North, East, Down equal NAV_PARA1 "
    f"VN / VE / VD; SPEED = sqrt(VN² + VE²); Vel X, Vel Y, Vel Z equal NAV_PARA2; all m/s with 2 decimals, within "
    f"{SHOW_LIMIT:g} s of the line.",
)

if __name__ == "__main__":
    raise SystemExit(run(SPEC))
