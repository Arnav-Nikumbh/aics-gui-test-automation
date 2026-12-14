"""HW-074..HW-076: Binary sentence parameter test, NAV_PARA2 - a 60 s log and its CSV on RS232 and USB.

Two GUIs run side by side on the PLX3-N: the left one is connected to the RS232 port, the right one to
the USB (UART) port.

Setup (not a row): the left GUI saves Output settings with Output Type Binary on RS232 and UART, NAV_PARA2
at 5 Hz and every other packet OFF (the device keeps the settings, so one save configures both ports; the
values before the change are written to the output of HW-074; nothing is restored). Raw Data Packet View is
opened in both GUIs and must list NAV_PARA2 frames.
Logging: File > Start Log in the left GUI, then in the right GUI 3 s later (a log file is named after the
second it starts in). While both log, the File menu (Start Log / Stop Log) and the Raw Data Packet View of each
GUI are read. Each log is stopped 60 s after its own Start Log click (the clicks are timed: there is one
mouse). Then each GUI's File > Export Log To CSV is used on its own .log file. The .log is the raw frame
stream, so the CSV is checked against the logged frames (layout: helpers/nav_para2.py).
HW-074 (RS232) and HW-075 (USB) check the log of their port: the file, its frames (NAV_PARA2 header, 81 bytes, CRC,
60 s +/- 1 s, 5 Hz x the logged time +/- 1 frame, none of another packet), the CSV (one row per frame, 0.2 s apart,
the columns and values of every NAV_PARA2 parameter - Epoch time, Microseconds, INS Status, Hw Status, VX / VY / VZ,
Q0..Q3, ECEF X / Y / Z, Alignment Status - no blank cell, nothing from other packets), the File menu states and
that the Raw Data view lists only NAV_PARA2. HW-076 compares the two CSVs: in the time both cover they hold the
same rows with the same values.
Read from a real log (tools/probe_packet_log.py): the CSV prints VX / VY / VZ with 2 decimals, Q0..Q3 and the ECEF
position with 4, INS Status / Hardware Status as 0x hex, and Alignment Status as the low byte of the 4 bytes at
offset 76 of the frame. The ECEF values the device sends are not plausible positions (they change by 1e11 m from
frame to frame, the GUI shows the same numbers); the test compares the CSV with the frame, as for every parameter.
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

from Frame_Work_PLX3N.helpers import nav_para2
from Frame_Work_PLX3N.helpers.two_gui_packet_log import Spec, run


SPEC = Spec(
    packet="NAV_PARA2",
    ids=("HW-074", "HW-075", "HW-076"),
    size=81,
    decode=nav_para2.decode,
    parameters="Epoch time, Microseconds, INS Status, Hw Status, VX / VY / VZ, Q0..Q3, ECEF X / Y / Z, Alignment Status",
    numbers=(
        ("VX (m/s)", "vx"), ("VY (m/s)", "vy"), ("VZ (ms)", "vz"),
        ("Q0", "q0"), ("Q1", "q1"), ("Q2", "q2"), ("Q3", "q3"),
        ("ECEF X (meter)", "ecef_x"), ("ECEF Y (meter)", "ecef_y"), ("ECEF Z (meter)", "ecef_z"),
    ),  # fmt: skip
    hexes=(
        ("INS Status", "ins_status", 0xFFFFFFFF),
        ("Hardware Status", "hw_status", 0xFFFFFFFF),
        ("Alignment Status", "reserved", 0xFF),
    ),
)


def main():
    return run(SPEC)


if __name__ == "__main__":
    raise SystemExit(main())
