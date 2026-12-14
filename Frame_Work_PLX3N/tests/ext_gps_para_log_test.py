"""HW-086..HW-088: Binary sentence parameter test, EXT_GPS_PARA - a 60 s log and its CSV on RS232 and USB.

Same test as nav_para2_log_test.py (HW-074..076) for EXT_GPS_PARA; the flow is helpers/two_gui_packet_log.py.
Two GUIs run side by side on the PLX3-N (left RS232, right USB). The left GUI saves Output Type Binary on both ports
with only EXT_GPS_PARA at 5 Hz and every other packet OFF (values before the change in the output of HW-086; nothing
is restored); the Raw Data Packet View is opened in both. Both GUIs log for 60 s (File > Start Log 3 s apart, each
stopped 60 s after its own click) and export their .log to a CSV.
HW-086 (RS232) and HW-087 (USB): the .log (EXT_GPS_PARA header, 49 bytes, CRC, 60 s +/- 1 s, 5 Hz x the logged time
+/- 1 frame, no other packet), the CSV (one row per frame, the columns and values of every EXT_GPS_PARA parameter -
hAcc, vAcc, sAcc, VDOP, GNSS Vn / Ve / Vd - no blank cell, nothing from other packets), the File menu states and that
the Raw Data view lists only EXT_GPS_PARA.
EXT_GPS_PARA has no time stamp. Read from a real log (tools/probe_packet_log.py): the CSV rows then carry INS Date
0/0/0, INS Time 0:0:0 and Micro seconds 0, which the test checks (it also has no time steps to check, so the rows
are not checked to be 0.2 s apart; only the count against 5 Hz x the logged time). The CSV prints everything with 2
decimals. The unit had no GNSS fix, so hAcc, sAcc, VDOP and the velocities are constants and only vAcc changes; the test
shows the CSV holds the frame's values, it would not catch two constant columns swapped.
HW-088: without a time stamp the rows of the two CSVs are matched by position: the RS232 log started START_GAP
(3 s = 15 rows) before the USB log, the shift with the fewest differing rows within +/- 3 rows of that is taken, and
the rows both cover (at least 50 s) must be equal in every column.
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
    packet="EXT_GPS_PARA",
    ids=("HW-086", "HW-087", "HW-088"),
    size=49,
    decode=packet_frames.decode_ext_gps_para,
    parameters="hAcc, vAcc, sAcc, VDOP, GNSS Vn / Ve / Vd",
    numbers=(
        ("hAcc (meter)", "hpa"), ("vAcc (meter)", "vpa"), ("sAcc (m/s)", "hva"), ("VDOP", "vdop"),
        ("Gnss Vn (m/s)", "vn"), ("Gnss Ve (m/s)", "ve"), ("Gnss Vd (m/s)", "vd"),
    ),  # fmt: skip
    timed=False,
)


def main():
    return run(SPEC)


if __name__ == "__main__":
    raise SystemExit(main())
