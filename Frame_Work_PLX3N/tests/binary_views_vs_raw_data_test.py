"""HW-043..HW-054: Every view that shows a binary packet follows the Raw Data View - one GUI, one connection, all six packets.

The tests of nav_para1_ / nav_para2_ / sens_para_ / gps_para_ / pure_ins_ / ext_gps_para_views_vs_raw_data_test.py in
one session: the GUI is launched and connected to the RS232 port once, and then, packet after packet (NAV_PARA1,
NAV_PARA2, SENS_PARA, GPS_PARA, PURE_INS, EXT_GPS_PARA), the same steps run without reconnecting. The GUI is closed
after the last packet. Per packet:
- from the Configuration View > Output settings it selects Output Type Binary for RS232, that packet at 1 Hz and every
  other RS232 packet OFF, Save (the Raw Data View is closed while it saves); the values before the change are written
  to the output of the packet's rows (for the first packet these are the unit's own settings, for the others the
  previous packet's). UART is not touched and nothing is restored, so the unit ends with only EXT_GPS_PARA at 1 Hz on
  RS232;
- the Raw Data Packet View is opened and dragged to the right edge of the GUI window;
- one row per view the packet feeds (helpers/view_fields.py): the view is opened, its fields are found by help text,
  and for FRAMES consecutive new frames the Raw Data View lists (about 5 s) the frame is decoded and the fields are
  read until each shows that frame's value (to the last digit the view shows, a 32-bit float when the GUI keeps it
  as one), for at most VIEW_TIMEOUT s. Then the view is closed. The shared flow is in helpers/packet_views.py;
- the Raw Data View is closed.
Rows, in this order (the ids are the ones the single-packet files had):
HW-043..048 NAV_PARA1 (Heading, Cockpit, Altitude, Position, Maps Position, Velocity View), HW-049..050 NAV_PARA2
(ECEF Position and Quaternion, Velocity View), HW-051 SENS_PARA (IMU View), HW-052 GPS_PARA (GNSS View), HW-053 PURE_INS
(Pure Inertial Output View), HW-054 EXT_GPS_PARA (GNSS View). Each row checks:
- every field of the view was found by its help text;
- the Raw Data View listed FRAMES new frames, each a whole frame of the packet with a valid CRC;
- the frames' time stamps are 1 s +/- PERIOD_TOLERANCE s apart (EXT_GPS_PARA has none: the spacing is judged by
  arrival, +/- ARRIVAL_TOLERANCE s), so they are consecutive (none lost);
- every frame was held against the view (none arrived together with a newer one);
- every field showed the value of every one of the FRAMES frames within VIEW_TIMEOUT s;
- the GUI is still connected (Disconnect button enabled, status LED green) and no dialog is open.
The views and fields a packet does not feed are not read. The layouts of NAV_PARA2, SENS_PARA, GPS_PARA, PURE_INS and
EXT_GPS_PARA are from the virtual device's profiles, not yet checked on the real PLX3-N.
If the GUI cannot connect every row fails with "Setup failed: <reason>"; if one packet cannot be set up (Save refused,
no frame in the Raw Data View) only its rows fail with that text and the next packet is tried; if one view cannot be
read its row fails with "Sampling failed: <reason>" and the next view is tried. A missing or unselected RS232 port
fails every row with "RS232 port not connected."
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import nav_para1, nav_para2, packet_frames
from Frame_Work_PLX3N.helpers.packet_views import Spec, run_all
from Frame_Work_PLX3N.helpers.view_fields import views_for


FIRST_ROW = 43

# packet -> (the Raw Data View's packet set, the frame decoder, has a time stamp)
PACKETS = (
    ("NAV_PARA1", nav_para1.RAW_PACKETS, nav_para1.decode, True),
    ("NAV_PARA2", nav_para2.RAW_PACKETS, nav_para2.decode, True),
    ("SENS_PARA", packet_frames.SENS_PARA_RAW, packet_frames.decode_sens_para, True),
    ("GPS_PARA", packet_frames.GPS_PARA_RAW, packet_frames.decode_gps_para, True),
    ("PURE_INS", packet_frames.PURE_INS_RAW, packet_frames.decode_pure_ins, True),
    ("EXT_GPS_PARA", packet_frames.EXT_GPS_PARA_RAW, packet_frames.decode_ext_gps_para, False),
)


def specs():
    """One Spec per packet; the row numbers follow on from each other."""
    result, first = [], FIRST_ROW
    for packet, raw_packets, decode, time_stamped in PACKETS:
        views = views_for(packet)
        result.append(Spec(packet=packet, first_number=first, raw_packets=raw_packets, decode=decode, views=views, time_stamped=time_stamped))
        first += len(views)
    return result


def main():
    return run_all(specs())


if __name__ == "__main__":
    raise SystemExit(main())
