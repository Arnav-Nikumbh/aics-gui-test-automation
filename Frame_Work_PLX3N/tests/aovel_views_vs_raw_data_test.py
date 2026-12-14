"""HW-068: The Velocity View follows the Raw Data View - one GUI, RS232 NMEA, only AOVEL at 1 Hz.

The same test as the binary packet ones (nav_para1_views_vs_raw_data_test.py ...), for the NMEA sentence $AOVEL. One
GUI is connected to the RS232 port. Setup (not a row): from its Configuration View > Output settings it selects Output
Type NMEA for RS232, AOVEL at 1 Hz and every other RS232 NMEA sentence OFF, Save; the values before the change are
written to the output of HW-068. UART is not touched and nothing is restored, so the unit ends with RS232 NMEA, only
AOVEL at 1 Hz. All of it runs in the same GUI session (connect, save, test). The Raw Data Packet View is opened,
dragged to the right edge of the GUI window and stays open. The shared flow is in helpers/packet_views.py, which field
AOVEL feeds is in helpers/view_fields.py, how a sentence is decoded (as the GUI's own parser does) in
helpers/nmea_sentences.py.
HW-068: the Velocity View: VX, VY, VZ (fields 1-3), VN, VE, VD (fields 4-6, m/s) and speed = sqrt(VN^2 + VE^2), which
the GUI computes. The view is opened, its fields are found by help text, and for FRAMES consecutive new sentences the
Raw Data View lists (about 5 s) the sentence is decoded and the fields are read until each shows that sentence's
value (to the last digit the view shows), for at most VIEW_TIMEOUT s. Then the view is closed. The row checks:
- every field of the view was found by its help text;
- the Raw Data View listed FRAMES new sentences, each a whole $AOVEL sentence with a valid checksum;
- the sentences are 1 s +/- ARRIVAL_TOLERANCE s apart by when the test first saw them: AOVEL carries no time, so
  "consecutive, none lost" can only be judged by arrival;
- every sentence was held against the view (none arrived together with a newer one);
- every field showed the value of every one of the FRAMES sentences within VIEW_TIMEOUT s;
- the GUI is still connected (Disconnect button enabled, status LED green) and no dialog is open.
The views that AOVEL does not feed are not read.
If the setup fails the row fails with "Setup failed: <reason>"; if the view cannot be read with "Sampling failed:
<reason>". A missing or unselected RS232 port fails the row with "RS232 port not connected."
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import nmea_sentences
from Frame_Work_PLX3N.helpers.packet_views import Spec, run
from Frame_Work_PLX3N.helpers.view_fields import views_for


PACKET = "AOVEL"
SPEC = Spec(
    packet=PACKET,
    first_number=68,
    raw_packets=nmea_sentences.raw_packets(PACKET),
    decode=nmea_sentences.DECODE[PACKET],
    views=views_for(PACKET),
    time_stamped=PACKET in nmea_sentences.TIME_STAMPED,
    output_type="NMEA",
    boxes=nmea_sentences.BOXES,
)


def main():
    return run(SPEC)


if __name__ == "__main__":
    raise SystemExit(main())
