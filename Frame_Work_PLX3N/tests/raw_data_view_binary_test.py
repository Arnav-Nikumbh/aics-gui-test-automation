"""HW-022: Raw Data View Test Binary - the same six binary packets reach RS232 and USB.

Two GUIs side by side, the left on the RS232 port and the right on the USB port.
In the left GUI's Configuration View > Output settings, Binary is selected as the
Output Type of both ports (even if one was not Binary), NAV_PARA1, NAV_PARA2,
SENS_PARA, GPS_PARA, PURE_INS and EXTD_GPS_PARA are set to 1 Hz on both ports and
saved. Raw Data Packet View in both GUIs must list all six packet types, told
apart by their headers, and for 5 seconds every new packet in one view must also
be in the other, byte for byte. See helpers/two_gui_raw_view.py.
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import raw_data
from Frame_Work_PLX3N.helpers.scenario_runner import Row
from Frame_Work_PLX3N.helpers.two_gui_raw_view import RawViewCase, run


# Each binary packet has its own 8-byte header: 05 05 05 05, the length, two command bytes
# (the PREFIX of each profile in Frame_Work/serial_packets/profiles).
BINARY_HEADERS = {
    "NAV_PARA1": "05 05 05 05 00 48 AA A1",
    "NAV_PARA2": "05 05 05 05 00 50 A2 A2",
    "SENS_PARA": "05 05 05 05 00 50 A2 A3",
    "GPS_PARA": "05 05 05 05 00 38 A2 A4",
    "PURE_INS": "05 05 05 05 00 3C A2 A7",
    "EXT_GPS_PARA": "05 05 05 05 00 30 A2 A8",
}
PACKETS = raw_data.PacketSet(
    "binary", line_start="05 05 05 05", headers=BINARY_HEADERS, separator=" ", header_width=23
)

# The Output settings drop-downs of the six packets, for RS232 and UART.
BINARY_PACKETS = ("NavPara1", "NavPara2", "SensPara", "GpsPara", "PureIns", "ExtdGpsPara")

CASE = RawViewCase(
    row=Row(
        "HW-022",
        "Raw Data View Test Binary - RS232 (left GUI) and USB (right GUI), same six binary packets at 1 Hz",
        "Power on the PLX3N and connect both its RS232 and USB ports to the PC. Launch two GUIs side "
        "by side and connect the left one to the RS232 port and the right one to the USB port. In the "
        "left GUI open Configuration View > Output settings, select Binary as the Output Type of "
        "RS232 and of UART (even if one was not Binary) and set NAV_PARA1, NAV_PARA2, SENS_PARA, "
        "GPS_PARA, PURE_INS and EXTD_GPS_PARA to 1 Hz on both, and Save ('Setting serial output "
        "configuration done.'). Open the Raw Data Packet View in both GUIs: each lists all six packet "
        "types, told apart by their headers. For 5 seconds, every new packet shown in one view is "
        "also shown, byte for byte, in the other view.",
    ),
    output_type="Binary",
    rate_boxes=tuple(f"{port}{packet}Cb" for port in ("rs232", "uart") for packet in BINARY_PACKETS),
    packets=PACKETS,
)


if __name__ == "__main__":
    raise SystemExit(run(CASE))
