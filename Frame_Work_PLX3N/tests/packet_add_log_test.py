"""HW-036..HW-042: Binary packets turned on one by one every 10 s while logging - the .log and the exported CSV.

One GUI is connected to the RS232 port. Setup (not a row): in the Configuration View > Output settings it
selects Output Type Binary for RS232 and enables only NAV_PARA1 at 5 Hz (every other RS232 packet OFF), Save;
the values before the change are written to the output of HW-036. UART is not touched; nothing is restored,
so the unit ends with all six RS232 packets at 5 Hz.
Then File > Start Log, with the Configuration View kept open. Every 10 s (timed from the Start Log click; the
drop-down is chosen beforehand so Save is clicked on time) the next packet is set to 5 Hz and the ones already on
stay on, Save: NAV_PARA1 (0-10 s), + NAV_PARA2 (10-20 s), + SENS_PARA, + GPS_PARA, + PURE_INS, + EXT_GPS_PARA
(50-60 s, all six). At 60 s File > Stop Log, then File > Export Log To CSV. The .log and the .csv are written to the
project root; when every row passed they are deleted at the end, when a row failed they are kept there (their
paths are in the output of HW-042).
HW-036..HW-041 (NAV_PARA1 .. EXT_GPS_PARA) each check: the Save that turned the packet on (status bar, no dialog,
GUI connected, log still running, and the Save frame the GUI wrote into the .log, whose RS232 rates are the
packets on in that slot); its frames per slot in the .log (the frames between two Save frames: 50 +/- 5 frames =
10 s +/- 1 s in every slot from the one it was turned on in, none in the slots before); its data in the CSV.
The CSV has a row per tick of the highest packet rate (5 Hz) whatever packets are on, so row i is tick i from
Start Log and slot k is rows 50k..50k+49 (the 2 rows at each edge of a slot are not checked: the packets change
within a fraction of a second of a Save). The columns a packet fills (nav_para1.PACKET_COLUMNS, read from a CSV of
this scenario) must exist, hold data in every row of the slots the packet is on, and be 0 in the slots before.
For NAV_PARA1 every frame of the .log must also be in the CSV, found by its time stamp, with the frame's values.
HW-042 checks the whole log: it ran 60 s +/- 1 s, only frames with a valid CRC (the last may be cut off by Stop Log), one Save frame per Save, in
every slot exactly the packets that were on, 1050 output frames (50 per packet per slot that it is on, +/- 30 =
1 s of each of the six packets), and that the CSV has 5 Hz x the log time rows (the measured Start Log to Stop
Log time, +/- 1 row, and 300 +/- 5), 0.2 s apart, with no blank cell. The Save frames (23 bytes, command 02 12)
are not output frames (helpers/binary_log.py).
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


SCHEDULE = [set(packet_log.PACKETS[: slot + 1]) for slot in range(len(packet_log.PACKETS))]  # slot k: the first k + 1 packets


def build():
    rows = [
        Row(
            f"HW-{36 + number:03d}",
            f"Packets added while logging: {packet} turned on after {10 * number} s",
            f"{packet} is turned on at 5 Hz after {10 * number} s and stays on: the Save that turned it on is accepted "
            "(status bar, no dialog, GUI connected, log still running), the .log holds about 50 "
            f"{packet} frames in each of the {len(packet_log.PACKETS) - number} slots from then on and none before, and "
            "in the exported CSV (a row per 0.2 s of the log) that packet's columns hold data in every row from its "
            "slot on and are 0 in the rows before it.",
        )
        for number, packet in enumerate(packet_log.PACKETS)
    ]
    rows.append(
        Row(
            "HW-042",
            "Packets added while logging: the CSV has a row for every frame logged",
            "A 60 s log in which one more binary packet was turned on every 10 s holds exactly the packets that were on "
            "in each 10 s slot (1050 output frames in all), and the exported CSV has 5 Hz (the highest packet rate) x the "
            "log time rows (about 300), 0.2 s apart.",
        )
    )
    return rows


def main():
    return packet_log.run(build(), SCHEDULE)


if __name__ == "__main__":
    raise SystemExit(main())
