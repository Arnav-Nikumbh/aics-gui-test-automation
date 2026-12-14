"""HW-080..HW-082: Binary sentence parameter test, GPS_PARA - a 60 s log and its CSV on RS232 and USB.

Same test as nav_para2_log_test.py (HW-074..076) for GPS_PARA; the flow is helpers/two_gui_packet_log.py.
Two GUIs run side by side on the PLX3-N (left RS232, right USB). The left GUI saves Output Type Binary on both ports
with only GPS_PARA at 5 Hz and every other packet OFF (values before the change in the output of HW-080; nothing is
restored); the Raw Data Packet View is opened in both. Both GUIs log for 60 s (File > Start Log 3 s apart, each stopped
60 s after its own click) and export their .log to a CSV.
HW-080 (RS232) and HW-081 (USB): the .log (GPS_PARA header, 57 bytes, CRC, 60 s +/- 1 s, 5 Hz x the logged time
+/- 1 frame, no other packet), the CSV (one row per frame, 0.2 s apart, the columns and values of every GPS_PARA
parameter - Epoch time, Microseconds, GNSS Status, GNSS Lat / Lon / Alt (ellipsoidal), GNSS Alt (MSL), Undulation,
PDOP, HDOP, GDOP - no blank cell, nothing from other packets), the File menu states and that the Raw Data view lists
only GPS_PARA. HW-082: the two CSVs hold the same rows with the same values in the time both cover.
Read from a real log (tools/probe_packet_log.py): the unit had no GNSS fix, so the frames carry constants (latitude,
longitude and altitude 0, undulation 17, DOPs 99.99, GNSS Status 0x00050000) and the test shows that the CSV holds
them; it would not catch a GNSS column that is wired to the wrong frame field while all of them are 0. The CSV prints
the position with 8 decimals and the rest with 2; GNSS Alt (MSL) is the frame's altitude - undulation. The columns Fix,
Fix Type and Number Of Satellite are filled from the GNSS status, whose bit layout is not known (the layout in
helpers/packet_frames.py does not match 0x00050000): they are not compared with the frame, only allowed to be non-zero.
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
    packet="GPS_PARA",
    ids=("HW-080", "HW-081", "HW-082"),
    size=57,
    decode=packet_frames.decode_gps_para,
    parameters=(
        "Epoch time, Microseconds, GNSS Status, GNSS Lat / Lon / Alt (ellipsoidal), GNSS Alt (MSL), Undulation, "
        "PDOP, HDOP, GDOP"
    ),
    numbers=(
        ("GNSS Lat (degree)", "latitude"), ("GNSS Lon (degree)", "longitude"),
        ("GNSS Alt (Ellipsoidal) (meter)", "altitude"), ("GNSS Alt (MSL) (meter)", "msl_altitude"),
        ("Undulation (m)", "undulation"),
        ("PDOP", "pdop"), ("HDOP", "hdop"), ("GDOP", "gdop"),
    ),  # fmt: skip
    hexes=(("GNSS Status", "status", 0xFFFFFFFF),),
    unchecked=("Fix", "Fix Type", "Number Of Satellite"),
)


def main():
    return run(SPEC)


if __name__ == "__main__":
    raise SystemExit(main())
