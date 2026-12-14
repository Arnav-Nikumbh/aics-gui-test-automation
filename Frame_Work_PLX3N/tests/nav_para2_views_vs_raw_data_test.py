"""HW-049..HW-050: The views that show NAV_PARA2 follow the Raw Data View - one GUI, only NAV_PARA2 at 1 Hz.

The same test as nav_para1_views_vs_raw_data_test.py (NAV_PARA1), for NAV_PARA2. One GUI is connected to the RS232 port.
Setup (not a row): from its Configuration View > Output settings it selects Output Type Binary for RS232, NAV_PARA2
at 1 Hz and every other RS232 packet OFF (NAV_PARA1 too), Save; the values before the change are written to the output
of HW-049. UART is not touched and nothing is restored, so the unit ends with only NAV_PARA2 at 1 Hz on RS232. All of it runs in the same GUI session (connect, save, test). The Raw
Data Packet View is opened, dragged to the right edge of the GUI window and stays open. The shared flow is in
helpers/packet_views.py, which field of which view NAV_PARA2 feeds is in helpers/view_fields.py.
Rows: the views that show NAV_PARA2 data, one row each: ECEF Position and Quaternion View (HW-049: Q0..Q3, ECEF X / Y /
Z) and Velocity View (HW-050: VX / VY / VZ). The view is opened, its fields are found by help text, and for FRAMES
consecutive new frames the Raw Data View lists (about 5 s) the frame is decoded (helpers/nav_para2.py) and the fields
are read until each shows that frame's value (to the last digit the view shows), for at most VIEW_TIMEOUT s. Then the
view is closed. Each row checks:
- every field of the view was found by its help text;
- the Raw Data View listed FRAMES new frames, each a whole NAV_PARA2 frame (81 bytes) with a valid CRC;
- the frames' own time stamps are 1 s +/- PERIOD_TOLERANCE s apart, so the FRAMES frames are consecutive (none lost);
- every frame was held against the view (none arrived together with a newer one);
- every field showed the value of every one of the FRAMES frames within VIEW_TIMEOUT s;
- the GUI is still connected (Disconnect button enabled, status LED green) and no dialog is open.
The views that do not show NAV_PARA2 data are not read.
The NAV_PARA2 byte layout is from the virtual device's profile, not yet checked on the real PLX3-N: a mismatch of every
field in HW-049 / HW-050 may be the layout, not the GUI. If the setup fails every row fails with "Setup failed:
<reason>"; if one view cannot be read its row fails with "Sampling failed: <reason>" and the next is tried. A missing or
unselected RS232 port fails every row with "RS232 port not connected."
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import nav_para2
from Frame_Work_PLX3N.helpers.packet_views import Spec, run
from Frame_Work_PLX3N.helpers.view_fields import views_for


PACKET = "NAV_PARA2"
SPEC = Spec(
    packet=PACKET,
    first_number=49,
    raw_packets=nav_para2.RAW_PACKETS,
    decode=nav_para2.decode,
    views=views_for(PACKET),
)


def main():
    return run(SPEC)


if __name__ == "__main__":
    raise SystemExit(main())
