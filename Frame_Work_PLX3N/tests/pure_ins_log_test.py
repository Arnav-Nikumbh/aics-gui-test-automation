"""HW-083..HW-085: Binary sentence parameter test, PURE_INS - a 60 s log and its CSV on RS232 and USB.

Same test as nav_para2_log_test.py (HW-074..076) for PURE_INS; the flow is helpers/two_gui_packet_log.py.
Two GUIs run side by side on the PLX3-N (left RS232, right USB). The left GUI saves Output Type Binary on both ports
with only PURE_INS at 5 Hz and every other packet OFF (values before the change in the output of HW-083; nothing is
restored); the Raw Data Packet View is opened in both. Both GUIs log for 60 s (File > Start Log 3 s apart, each stopped
60 s after its own click) and export their .log to a CSV.
HW-083 (RS232) and HW-084 (USB): the .log (PURE_INS header, 61 bytes, CRC, 60 s +/- 1 s, 5 Hz x the logged time
+/- 1 frame, no other packet), the CSV (one row per frame, 0.2 s apart, the columns and values of every PURE_INS
parameter - Epoch time, Microseconds, INS Status, Hw Status, Pure Roll / Pitch / Heading, Pure Vx / Vy / Vz, Pure
Position X / Y / Z - no blank cell, nothing from other packets), the File menu states and that the Raw Data view lists
only PURE_INS. HW-085: the two CSVs hold the same rows with the same values in the time both cover.
Read from a real log (tools/probe_packet_log.py): the CSV prints everything with 2 decimals, the angles in degrees (the
frame holds radians), INS Status / Hardware Status as 0x hex. PURE_INS also fills the INS Status and Hardware Status
columns, which the other packets' column list (nav_para1.PACKET_COLUMNS) gives to NAV_PARA1.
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
    packet="PURE_INS",
    ids=("HW-083", "HW-084", "HW-085"),
    size=61,
    decode=packet_frames.decode_pure_ins,
    parameters=(
        "Epoch time, Microseconds, INS Status, Hw Status, Pure Roll / Pitch / Heading, Pure Vx / Vy / Vz, "
        "Pure Position X / Y / Z"
    ),
    numbers=(
        ("Pure Roll (degree)", "roll"), ("Pure Pitch (degree)", "pitch"), ("Pure Heading (degree)", "heading"),
        ("Pure Vx (m/s)", "vx"), ("Pure Vy (m/s)", "vy"), ("Pure Vz (m/s)", "vz"),
        ("Pure Position X (m)", "pos_x"), ("Pure Position Y (m)", "pos_y"), ("Pure Position Z (m)", "pos_z"),
    ),  # fmt: skip
    hexes=(
        ("INS Status", "ins_status", 0xFFFFFFFF),
        ("Hardware Status", "hw_status", 0xFFFFFFFF),
    ),
)


def main():
    return run(SPEC)


if __name__ == "__main__":
    raise SystemExit(main())
