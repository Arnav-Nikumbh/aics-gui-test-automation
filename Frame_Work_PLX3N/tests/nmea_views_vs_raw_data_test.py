"""HW-055..HW-073: Every view that shows an NMEA sentence follows the Raw Data View - one GUI, one connection, all seven sentences.

The tests of gpgga_ / gprmc_ / aoatt_ / aovel_ / aosts_ / aosen_ / aogps_views_vs_raw_data_test.py in one session: the
GUI is launched and connected to the RS232 port once, and then, sentence after sentence (GPGGA, GPRMC, AOATT, AOVEL,
AOSTS, AOSEN, AOGPS), the same steps run without reconnecting. The GUI is closed after the last sentence. Per sentence:
- from the Configuration View > Output settings it selects Output Type NMEA for RS232, that sentence at 1 Hz and every
  other RS232 NMEA sentence OFF, Save (the Raw Data View is closed while it saves); the values before the change are
  written to the output of the sentence's rows (for the first sentence these are the unit's own settings, for the
  others the previous sentence's). UART is not touched and nothing is restored, so the unit ends with RS232 NMEA, only
  AOGPS at 1 Hz;
- the Raw Data Packet View is opened and dragged to the right edge of the GUI window;
- one row per view the sentence feeds (helpers/view_fields.py): the view is opened, its fields are found by help text,
  and for FRAMES consecutive new sentences the Raw Data View lists (about 5 s) the sentence is decoded as the GUI's own
  parser does (helpers/nmea_sentences.py) and the fields are read until each shows that sentence's value (to the last
  digit the view shows, a 32-bit float when the GUI keeps it as one), for at most VIEW_TIMEOUT s. Then the view is
  closed. The shared flow is in helpers/packet_views.py;
- the Raw Data View is closed.
Rows, in this order (the ids are the ones the single-sentence files had):
HW-055..058 GPGGA (GNSS, Altitude, Position, Maps Position View), HW-059..064 GPRMC (GNSS fix, Heading, Cockpit heading,
Position, Maps Position, Velocity speed), HW-065..067 AOATT (Quaternion, Heading, Cockpit), HW-068 AOVEL (Velocity),
HW-069..071 AOSTS (GNSS fix; Diagnostic View: INS status = Filter Source LEDs against INS_STS, hardware status = health
LEDs and reset flag against HW_STS), HW-072 AOSEN (IMU), HW-073 AOGPS (GNSS). Each row checks:
- every field of the view was found by its help text;
- the Raw Data View listed FRAMES new sentences, each a whole sentence of its type with a valid checksum;
- the sentences are 1 s apart: by their UTC time +/- PERIOD_TOLERANCE s for GPGGA, GPRMC and AOSTS, by arrival
  +/- ARRIVAL_TOLERANCE s for the others, so they are consecutive (none lost);
- every sentence was held against the view (none arrived together with a newer one);
- every field showed the value of every one of the FRAMES sentences within VIEW_TIMEOUT s;
- the GUI is still connected (Disconnect button enabled, status LED green) and no dialog is open.
The views and fields a sentence does not feed are not read.
If the GUI cannot connect every row fails with "Setup failed: <reason>"; if one sentence cannot be set up (Save
refused, no sentence in the Raw Data View) only its rows fail with that text and the next sentence is tried; if one view
cannot be read its row fails with "Sampling failed: <reason>" and the next view is tried. A missing or unselected RS232
port fails every row with "RS232 port not connected."
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import nmea_sentences
from Frame_Work_PLX3N.helpers.packet_views import Spec, run_all
from Frame_Work_PLX3N.helpers.view_fields import views_for


FIRST_ROW = 55


def specs():
    """One Spec per sentence; the row numbers follow on from each other."""
    result, first = [], FIRST_ROW
    for sentence in nmea_sentences.SENTENCES:
        views = views_for(sentence)
        result.append(Spec(
            packet=sentence,
            first_number=first,
            raw_packets=nmea_sentences.raw_packets(sentence),
            decode=nmea_sentences.DECODE[sentence],
            views=views,
            time_stamped=sentence in nmea_sentences.TIME_STAMPED,
            output_type="NMEA",
            boxes=nmea_sentences.BOXES,
        ))
        first += len(views)
    return result


def main():
    return run_all(specs())


if __name__ == "__main__":
    raise SystemExit(main())
