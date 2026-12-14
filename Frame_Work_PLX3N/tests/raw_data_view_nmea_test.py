"""HW-023: Raw Data View Test NMEA - the same seven NMEA sentences reach RS232 and USB.

Two GUIs side by side, the left on the RS232 port and the right on the USB port.
In the left GUI's Configuration View > Output settings, NMEA is selected as the
Output Type of both ports (even if one was not NMEA), GPGGA, GPRMC, AOATT, AOVEL,
AOSTS, AOSEN and AOGPS are set to 1 Hz on both ports and saved. Raw Data Packet
View in both GUIs must list all seven sentences, told apart by their first field
($GPGGA, ...), and for 5 seconds every new sentence in one view must also be in
the other, character for character. See helpers/two_gui_raw_view.py.
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import raw_data
from Frame_Work_PLX3N.helpers.scenario_runner import Row
from Frame_Work_PLX3N.helpers.two_gui_raw_view import RawViewCase, run


# Each NMEA sentence has its own header: the first field of its line.
NMEA_HEADERS = {
    "GPGGA": "$GPGGA",
    "GPRMC": "$GPRMC",
    "AOATT": "$AOATT",
    "AOVEL": "$AOVEL",
    "AOSTS": "$AOSTS",
    "AOSEN": "$AOSEN",
    "AOGPS": "$AOGPS",
}
PACKETS = raw_data.PacketSet("NMEA", line_start="$", headers=NMEA_HEADERS, separator=",")

# The Output settings drop-downs of the seven sentences, for RS232 and UART.
NMEA_SENTENCES = ("Gpgga", "Gprmc", "Aoatt", "Aovel", "Aosts", "Aosen", "Aogps")

CASE = RawViewCase(
    row=Row(
        "HW-023",
        "Raw Data View Test NMEA - RS232 (left GUI) and USB (right GUI), same seven NMEA sentences at 1 Hz",
        "Power on the PLX3N and connect both its RS232 and USB ports to the PC. Launch two GUIs side "
        "by side and connect the left one to the RS232 port and the right one to the USB port. In the "
        "left GUI open Configuration View > Output settings, select NMEA as the Output Type of RS232 "
        "and of UART (even if one was not NMEA) and set GPGGA, GPRMC, AOATT, AOVEL, AOSTS, AOSEN and "
        "AOGPS to 1 Hz on both, and Save ('Setting serial output configuration done.'). Open the Raw "
        "Data Packet View in both GUIs: each lists all seven NMEA sentences, told apart by their "
        "first field ($GPGGA, $GPRMC, $AOATT, $AOVEL, $AOSTS, $AOSEN, $AOGPS). For 5 seconds, every "
        "new sentence shown in one view is also shown, character for character, in the other view.",
    ),
    output_type="NMEA",
    rate_boxes=tuple(f"{port}{sentence}Cb" for port in ("rs232", "uart") for sentence in NMEA_SENTENCES),
    packets=PACKETS,
)


if __name__ == "__main__":
    raise SystemExit(run(CASE))
