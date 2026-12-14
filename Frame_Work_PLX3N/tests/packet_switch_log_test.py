"""HW-029..HW-035: Binary packets switched every 10 s while logging - the .log and the exported CSV.

One GUI is connected to the RS232 port. Setup (not a row): in the Configuration View > Output settings it
selects Output Type Binary for RS232 and enables only NAV_PARA1 at 5 Hz (every other RS232 packet OFF), Save;
the values before the change are written to the output of HW-029. UART is not touched; nothing is restored,
so the unit ends with EXT_GPS_PARA at 5 Hz on RS232.
Then File > Start Log, with the Configuration View kept open. Every 10 s (timed from the Start Log click; the
two drop-downs are chosen beforehand so Save is clicked on time) the packet that was on is set to OFF and the
next one to 5 Hz, Save: NAV_PARA1 (0-10 s), NAV_PARA2, SENS_PARA, GPS_PARA, PURE_INS, EXT_GPS_PARA (50-60 s).
At 60 s File > Stop Log, then File > Export Log To CSV. The .log and the .csv are written to the project
root; when every row passed they are deleted at the end, when a row failed they are kept there (their paths
are in the output of HW-035).
HW-029..HW-034 (NAV_PARA1 .. EXT_GPS_PARA) each check: the Save that enabled the packet (status bar, no dialog,
GUI connected, log still running, and the Save frame the GUI wrote into the .log); its frames per slot in the
.log (the frames between two Save frames: 10 s +/- 1 s = 50 +/- 5 frames in its own slot, none in the others);
its data in the CSV. The CSV has a row per tick of the highest packet rate (5 Hz) whatever packets are on, so row
i is tick i from Start Log and slot k is rows 50k..50k+49 (the 2 rows at each edge of a slot are not checked: the
packets change within a fraction of a second of a Save). The columns a packet fills (nav_para1.PACKET_COLUMNS,
read from a CSV of the cumulative scenario) must exist, hold data in every row of its slot and be 0 in the rows of
every other slot. For NAV_PARA1 every frame of the .log must also be in the CSV, found by its time stamp, with
the frame's values.
HW-035 checks the whole log: it ran 60 s +/- 1 s, only frames with a valid CRC (the last may be cut off by Stop Log), one Save frame per Save,
in every slot exactly the packet that was on, and that the CSV has 5 Hz x the log time rows (the measured Start
Log to Stop Log time, +/- 1 row, and 300 +/- 5), 0.2 s apart, with no blank cell. The Save frames (23 bytes,
command 02 12) are not output frames (helpers/binary_log.py).
If the setup or the logging fails, every row fails with "Setup failed: <reason>" or "Logging failed: <reason>".
A missing or unselected RS232 port fails every row with "RS232 port not connected".
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import packet_log
from Frame_Work_PLX3N.helpers.scenario_runner import Row


SCHEDULE = [{packet} for packet in packet_log.PACKETS]  # slot k: only the k-th packet is on


def build():
    rows = [
        Row(
            f"HW-{29 + number:03d}",
            f"Packet switching while logging: {packet} slot in the log and the CSV",
            f"{packet} is the only packet at 5 Hz for its 10 s slot of a 60 s log: the Save that enabled it is accepted "
            f"(status bar, no dialog, GUI connected, log still running), the .log holds about 50 {packet} frames in its "
            "slot and none in the others, and in the exported CSV (a row per 0.2 s of the log) that packet's columns hold "
            "data in every row of its slot and are 0 in the rows of every other slot.",
        )
        for number, packet in enumerate(packet_log.PACKETS)
    ]
    rows.append(
        Row(
            "HW-035",
            "Packet switching while logging: the CSV has a row for every frame logged",
            "A 60 s log in which the six binary packets were switched every 10 s holds only the packet that was on in each "
            "10 s slot, and the exported CSV has 5 Hz (the highest packet rate) x the log time rows (about 300), 0.2 s apart.",
        )
    )
    return rows


def main():
    return packet_log.run(build(), SCHEDULE)


if __name__ == "__main__":
    raise SystemExit(main())
