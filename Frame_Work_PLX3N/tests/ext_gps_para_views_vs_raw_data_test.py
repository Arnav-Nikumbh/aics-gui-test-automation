"""HW-054: The GNSS View follows the Raw Data View - one GUI, only EXT_GPS_PARA at 1 Hz.

The same test as nav_para1_views_vs_raw_data_test.py (NAV_PARA1), for EXT_GPS_PARA. One GUI is connected to the RS232 port.
Setup (not a row): from its Configuration View > Output settings it selects Output Type Binary for RS232, EXT_GPS_PARA
at 1 Hz and every other RS232 packet OFF, Save; the values before the change are written to the output of HW-054. UART
is not touched and nothing is restored, so the unit ends with only EXT_GPS_PARA at 1 Hz on RS232. All of it runs in the same GUI session (connect, save, test). The Raw Data Packet
View is opened, dragged to the right edge of the GUI window and stays open. The shared flow is in
helpers/packet_views.py, which field of which view EXT_GPS_PARA feeds is in helpers/view_fields.py, the frame layout
in helpers/packet_frames.py.
HW-054: the GNSS View's fields that EXT_GPS_PARA feeds: hAcc, vAcc, sAcc, VDOP and the GNSS velocity VN / VE / VD. The
view is opened, its fields are found by help text, and for FRAMES consecutive new frames the Raw Data View lists (about
5 s) the frame is decoded and the fields are read until each shows that frame's value (to the last digit the view
shows), for at most VIEW_TIMEOUT s. Then the view is closed. The row checks:
- every field of the view was found by its help text;
- the Raw Data View listed FRAMES new frames, each a whole EXT_GPS_PARA frame (49 bytes) with a valid CRC;
- the frames are 1 s +/- ARRIVAL_TOLERANCE s apart by when the test first saw them: this packet carries no time stamp,
  so "consecutive, none lost" can only be judged by arrival;
- every frame was held against the view (none arrived together with a newer one);
- every field showed the value of every one of the FRAMES frames within VIEW_TIMEOUT s;
- the GUI is still connected (Disconnect button enabled, status LED green) and no dialog is open.
Without a GNSS fix the packet carries zeros and the GNSS View shows zeros: the row then shows that the view follows the
frame, not that a velocity is shown. The views and fields that do not show EXT_GPS_PARA data are not read.
The EXT_GPS_PARA byte layout is from the virtual device's profile, not yet checked on the real PLX3-N: a mismatch of
every field in HW-054 may be the layout, not the GUI. If the setup fails the row fails with "Setup failed: <reason>";
if the view cannot be read with "Sampling failed: <reason>". A missing or unselected RS232 port fails the row with
"RS232 port not connected."
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import packet_frames
from Frame_Work_PLX3N.helpers.packet_views import Spec, run
from Frame_Work_PLX3N.helpers.view_fields import views_for


PACKET = "EXT_GPS_PARA"
SPEC = Spec(
    packet=PACKET,
    first_number=54,
    raw_packets=packet_frames.EXT_GPS_PARA_RAW,
    decode=packet_frames.decode_ext_gps_para,
    views=views_for(PACKET),
    time_stamped=False,
)


def main():
    return run(SPEC)


if __name__ == "__main__":
    raise SystemExit(main())
