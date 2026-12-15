"""GEN-032: IMU view against Raw Data.

The setup, the watch of 5 new SENS_PARA (0xA2A3) lines, the checks and the history rule are in
helpers/view_vs_raw.py. The view (ImuView) is five sensor cards; X, Y, Z repeat in three of them, so every field
names its card:
  - RATE X, Y, Z: "°/s", 4 decimals (gyroscope rates; SENS_PARA f32 at bytes 20 to 28, already in deg/s);
  - ACCELERATION X, Y, Z: "m/s²", 3 (bytes 32 to 40, already in m/s² on OCT3-NS7700T: no g conversion);
  - MAGNETIC FIELD X, Y, Z: "mG", 2 (bytes 44 to 52, mGauss);
  - EULER RATE Roll, Pitch, Yaw: "°/s", 2 (bytes 56 to 64);
  - ENVIRONMENT Temperature "°C" 1 (byte 16, the IO board's temperature), Pressure "Pa" 1 (byte 68), Sensor temp.
    "°C" 1 (byte 72, the pressure sensor's), Baro altitude "m" 2 (byte 76).
Rates follow the angle unit choice; the run selects degrees (view_vs_raw).
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.view_vs_raw import FRAMES, SENS_PARA, SHOW_LIMIT, Spec, number, run

RATE_UNIT = "°/s"
ENVIRONMENT = "ENVIRONMENT"

SPEC = Spec(
    "GEN-032",
    "IMU view against Raw Data",
    "IMU",
    [number(axis, SENS_PARA, f"imu.rate{axis}", RATE_UNIT, 4, card="RATE") for axis in "XYZ"]
    + [number(axis, SENS_PARA, f"imu.acc{axis}", "m/s²", 3, card="ACCELERATION") for axis in "XYZ"]
    + [number(axis, SENS_PARA, f"imu.mag{axis}", "mG", 2, card="MAGNETIC FIELD") for axis in "XYZ"]
    + [number(name, SENS_PARA, f"imu.eulerRate{name[0]}", RATE_UNIT, 2, card="EULER RATE")
       for name in ("Roll", "Pitch", "Yaw")]
    + [number("Temperature", SENS_PARA, "imu.temp", "°C", 1, card=ENVIRONMENT),
       number("Pressure", SENS_PARA, "baro.pressure", "Pa", 1, card=ENVIRONMENT),
       number("Sensor temp.", SENS_PARA, "baro.temp", "°C", 1, card=ENVIRONMENT),
       number("Baro altitude", SENS_PARA, "baro.alt", "m", 2, card=ENVIRONMENT)],
    f"For {FRAMES} new SENS_PARA frames, RATE X/Y/Z (°/s, 4 decimals), ACCELERATION X/Y/Z (m/s², 3), MAGNETIC FIELD "
    "X/Y/Z (mG, 2), EULER RATE Roll/Pitch/Yaw (°/s, 2) and ENVIRONMENT Temperature (°C, 1), Pressure (Pa, 1), "
    f"Sensor temp. (°C, 1), Baro altitude (m, 2) equal the frame, within {SHOW_LIMIT:g} s of the line.",
)

if __name__ == "__main__":
    raise SystemExit(run(SPEC))
