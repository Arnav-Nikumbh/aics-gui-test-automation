"""HW-069..HW-071: The GNSS View's fix and the Diagnostic View's LEDs follow $AOSTS - one GUI, RS232 NMEA, only AOSTS at 1 Hz.

The same test as the binary packet ones (nav_para1_views_vs_raw_data_test.py ...), for the NMEA sentence $AOSTS. One
GUI is connected to the RS232 port. Setup (not a row): from its Configuration View > Output settings it selects Output
Type NMEA for RS232, AOSTS at 1 Hz and every other RS232 NMEA sentence OFF, Save; the values before the change are
written to the output of HW-069. UART is not touched and nothing is restored, so the unit ends with RS232 NMEA, only
AOSTS at 1 Hz. All of it runs in the same GUI session (connect, save, test). The Raw Data Packet View is opened,
dragged to the right edge of the GUI window and stays open. The shared flow is in helpers/packet_views.py, which field
AOSTS feeds is in helpers/view_fields.py, how a sentence is decoded (as the GUI's own parser does) in
helpers/nmea_sentences.py.
AOSTS carries the time and the INS / hardware status. The only text field it sets is the GNSS View's fix (hardware
status bit 16); it also sets the fix type (bits 17-20, a text: not compared) and the Diagnostic View's LEDs: the
Filter Source LEDs from INS_STS (HW-070) and the health LEDs and reset flag from HW_STS (HW-071).
HW-069: the GNSS View's fix. The view is opened, its field is found by help text, and for FRAMES consecutive new
sentences the Raw Data View lists (about 5 s) the sentence is decoded and the field is read until it shows that
sentence's value, for at most VIEW_TIMEOUT s. Then the view is closed. The row checks:
- the field was found by its help text;
- the Raw Data View listed FRAMES new sentences, each a whole $AOSTS sentence with a valid checksum;
- the sentences' times (TIME, hex epoch seconds, and MSEC, microseconds) are 1 s +/- PERIOD_TOLERANCE s apart, so they
  are consecutive (none lost);
- every sentence was held against the view (none arrived together with a newer one);
- the field showed the value of every one of the FRAMES sentences within VIEW_TIMEOUT s;
- the GUI is still connected (Disconnect button enabled, status LED green) and no dialog is open.
Without a GNSS fix the fix is 0 all the time: the row then shows that the view follows the sentence, not that a fix is
shown. The views and fields that AOSTS does not feed are not read.
HW-070 and HW-071 each open the Diagnostic View, find their LEDs once by help text, and for FRAMES consecutive new
sentences the Raw Data View lists read the LEDs' colours from the screen until they show that sentence's status, for at
most VIEW_TIMEOUT s; then the view is closed. The alignment flags come from NAV_PARA2, not from AOSTS: not compared.
HW-070: the INS status (INS_STS, hex field 3). helpers/diagnostic_ins_status.py finds the Filter Source LEDs whose help
texts helpers/ins_status.py lists (the table of docs/ins_status_flag.png) and returns their colours as one 32-bit INS_STS:
bits 0..27 one LED per bit (green = 1, grey = 0), bits 28..31 the Vertical Speed (bits 28, 29 reserved; the one green
Vertical Speed LED = the code in bits 31..30: Inertial 00, GNSS 01, Barometer 10, External 11). The test compares it with
the sentence's INS_STS, in the 20 bits the view has LEDs for (no LED for bits 3, 4, 8, 9, 15, 19, 20, 21, 26..29). A LED
that is neither green nor grey, or not exactly one green Vertical Speed LED, also fails. The row checks:
- every Filter Source LED was found by its help text;
- the Raw Data View listed FRAMES new whole sentences with a valid checksum, 1 s apart, each held against the view (as
  HW-069);
- the INS_STS read from the view equals the sentence's for every one of the FRAMES sentences within VIEW_TIMEOUT s;
- the GUI is still connected and no dialog is open.
Its output prints, per sentence, only the INS_STS received in the Raw Data View and the one read from the Diagnostic
View (hex and binary) and MATCH / NOT MATCH with the bits that differ.
HW-071: the hardware status (HW_STS, hex field 4), the same way. helpers/diagnostic_hw_status.py finds the health LEDs
whose help texts helpers/hw_status.py lists (the table of docs/hw_status_flag.png) and the reset flag, and returns them as
one 32-bit HW_STS: a health LED red = its bit set, green = clear; the reset flag "WDT Reset" = bit 14 set, "PWR Reset" =
clear. The test compares it with the sentence's HW_STS, in the 19 bits the view shows (no indicator for bits 9, 15..23,
26, 30, 31: GNSS Fix and Fix Type are in the GNSS View; the GUI's Ext Magnetometer, Ext Air Speed and Hardware Version
Detection LEDs sit on bits 22, 23 and 31, which the table names Ethernet link status, IP known and Reserved, so they are
left out until that is settled). A health LED that is neither red nor green (grey: not driven), or another reset flag text,
also fails. The row checks: every health LED was found by its help text; the same sentence checks as HW-070; the HW_STS
read from the view equals the sentence's for every one of the FRAMES sentences within VIEW_TIMEOUT s; the GUI is still
connected and no dialog is open. Its output prints, per sentence, only the HW_STS received in the Raw Data View and the
one read from the Diagnostic View, and MATCH / NOT MATCH with the bits that differ.
A device in good health reports the same status in every sentence, so the rows show that the LEDs follow the status it
reports, not that every bit changes its LED.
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


PACKET = "AOSTS"
SPEC = Spec(
    packet=PACKET,
    first_number=69,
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
