"""HW-077..HW-079: Binary sentence parameter test, SENS_PARA - a 60 s log and its CSV on RS232 and USB.

Same test as nav_para2_log_test.py (HW-074..076) for SENS_PARA; the flow is helpers/two_gui_packet_log.py.
Two GUIs run side by side on the PLX3-N (left RS232, right USB). The left GUI saves Output Type Binary on both ports
with only SENS_PARA at 5 Hz and every other packet OFF (values before the change in the output of HW-077; nothing is
restored); the Raw Data Packet View is opened in both. Both GUIs log for 60 s (File > Start Log 3 s apart, each stopped
60 s after its own click) and export their .log to a CSV.
HW-077 (RS232) and HW-078 (USB): the .log (SENS_PARA header, 81 bytes, CRC, 60 s +/- 1 s, 5 Hz x the logged time
+/- 1 frame, no other packet), the CSV (one row per frame, 0.2 s apart, the columns and values of every SENS_PARA
parameter - Epoch time, Microseconds, Temperature, Rate X / Y / Z, Acc X / Y / Z, Mag X / Y / Z, Euler Rate R / P / Y,
Barometric Pressure, pressure sensor Temperature, Barometric Altitude - no blank cell, nothing from other packets), the
File menu states and that the Raw Data view lists only SENS_PARA. HW-079: the two CSVs hold the same rows with the same
values in the time both cover.
Read from a real log (tools/probe_packet_log.py): the CSV prints the temperatures with 1 decimal, Rate with 4, Acc with
3, Mag, Euler Rate and Barometric Altitude with 2 and Barometric Pressure with 1; the values are the frame's as the
decoder (helpers/packet_frames.py) returns them. The layout is from the virtual profile; the CSV agreeing with it on the
real unit is part of what the test shows.
The GUIs stay connected; the .log and .csv files are deleted after the run when every row passed,
and moved to HW TEST REPORT/Logs when a row failed.
If the setup or the logging fails, every row fails with "Setup failed: <reason>" or "Logging failed: <reason>".
A port that is not selected or not present fails every row with "<port> port not connected".
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import packet_frames
from Frame_Work_PLX3N.helpers.two_gui_packet_log import Spec, run


SPEC = Spec(
    packet="SENS_PARA",
    ids=("HW-077", "HW-078", "HW-079"),
    size=81,
    decode=packet_frames.decode_sens_para,
    parameters=(
        "Epoch time, Microseconds, Temperature, Rate X / Y / Z, Acc X / Y / Z, Mag X / Y / Z, Euler Rate R / P / Y, "
        "Barometric Pressure, Temperature of the pressure sensor, Barometric Altitude"
    ),
    numbers=(
        ("Temperature (°C)", "temperature"),
        ("Rate X (degree/s)", "rate_x"), ("Rate Y (degree/s)", "rate_y"), ("Rate Z (degree/s)", "rate_z"),
        ("Acc X (m/s²)", "acc_x"), ("Acc Y (m/s²)", "acc_y"), ("Acc Z (m/s²)", "acc_z"),
        ("Mag X (mGauss)", "mag_x"), ("Mag Y (mGauss)", "mag_y"), ("Mag Z (mGauss)", "mag_z"),
        ("Euler Rate R (degree/s)", "roll_rate"), ("Euler Rate P (degree/s)", "pitch_rate"), ("Euler Rate Y (degree/s)", "yaw_rate"),
        ("Barometric Pressure (pascals)", "pressure"),
        ("Temperature (pressure sensor) (°C)", "pressure_temperature"),
        ("Barometric Altitude (meter)", "baro_altitude"),
    ),  # fmt: skip
)


def main():
    return run(SPEC)


if __name__ == "__main__":
    raise SystemExit(main())
