"""Which packet or NMEA sentence feeds which text field of which view: the lists the per-packet view tests are built from.

``CATALOG`` has every view with a text field a packet feeds (fx:id = UIA help text), and for each field ``feeds``: the
binary packets and NMEA sentences that set it, each with the decoded values the field shows (``keys``, as that packet's
or sentence's decode function names them). ``views_for(packet)`` is the views (with only the fields the packet feeds) a
packet's test compares with the Raw Data View.

The field lists come from the GUI's view definitions; which binary packet feeds a field is from the virtual-device
tests (Frame_Work/tests/*_view_data_test.py), which NMEA sentence from the GUI's parser and view controllers (see
helpers/nmea_sentences.py). Fields the Position and Maps Position View's "fix type" show are left out. A field a packet
feeds with text, not with a value of the frame (the GNSS View's fix type), or with a value the GUI computes from other
packets too (the Velocity View's speed from NAV_PARA1), has no keys for it: not compared.
"""

from dataclasses import dataclass, replace

from Frame_Work_PLX3N.helpers import diagnostic_view
from Frame_Work_PLX3N.helpers.nav_para1_views import Field, View


@dataclass(frozen=True)
class Item:
    help_text: str  # fx:id (UIA help text) of the text field
    name: str  # what the field is, for messages
    feeds: tuple = ()  # ((packet or sentence, keys), ...): what sets the field and the decoded values it shows
    wrap: int = 0  # 360 for an angle

    def keys(self, packet):
        """The decoded values of ``packet`` the field shows; () if it does not show one; None if ``packet`` does not feed it."""
        return dict(self.feeds).get(packet)


@dataclass(frozen=True)
class Entry:
    view: View  # without fields
    items: tuple


def item(help_text, name, wrap=0, **feeds):
    """A field and what feeds it: ``item("VNData", "VN", NAV_PARA1=("vn",), AOVEL=("vn",))``."""
    return Item(help_text, name, tuple(feeds.items()), wrap)


CATALOG = (
    Entry(View("GNSS View", "GPSViewButton", "GPSWindow"), (
        item("lat", "latitude", GPS_PARA=("latitude",), AOGPS=("latitude",)),
        item("lon", "longitude", GPS_PARA=("longitude",), AOGPS=("longitude",)),
        # PLX3-N: altitude - undulation; GPGGA sets only the undulation, so with GPGGA alone it shows -undulation
        item("alt", "altitude (MSL)", GPS_PARA=("msl_altitude",), AOGPS=("msl_altitude",), GPGGA=("msl_altitude",)),
        item("PDOPData", "PDOP", GPS_PARA=("pdop",), AOGPS=("pdop",)),
        item("HDOPData", "HDOP", GPS_PARA=("hdop",), GPGGA=("hdop",)),
        item("GDOPData", "GDOP", GPS_PARA=("gdop",)),
        item("noOfSat", "satellites", GPS_PARA=("satellites",), GPGGA=("satellites",), AOGPS=("satellites",)),
        item("fixType", "fix type", GPS_PARA=(), GPGGA=(), AOGPS=(), AOSTS=()),  # text: not compared
        item("gpsfix", "fix", GPS_PARA=("fix",), GPGGA=("fix",), GPRMC=("fix",), AOGPS=("fix",), AOSTS=("fix",)),
        item("hAccTf", "hAcc", EXT_GPS_PARA=("hpa",)),
        item("vAccTf", "vAcc", EXT_GPS_PARA=("vpa",)),
        item("sAccTf", "sAcc", EXT_GPS_PARA=("hva",)),
        item("gnssVnTf", "GNSS VN", EXT_GPS_PARA=("vn",)),
        item("gnssVeTf", "GNSS VE", EXT_GPS_PARA=("ve",)),
        item("gnssVdTf", "GNSS VD", EXT_GPS_PARA=("vd",)),
        item("vdopTf", "VDOP", EXT_GPS_PARA=("vdop",)),
        item("undulationTf", "undulation", GPS_PARA=("undulation",), GPGGA=("undulation",)),
    )),
    Entry(View("ECEF Position and Quaternion View", "dataViewButton", "dataWindow"), (
        item("q0tf", "Q0", NAV_PARA2=("q0",), AOATT=("q0",)),
        item("q1tf", "Q1", NAV_PARA2=("q1",), AOATT=("q1",)),
        item("q2tf", "Q2", NAV_PARA2=("q2",), AOATT=("q2",)),
        item("q3tf", "Q3", NAV_PARA2=("q3",), AOATT=("q3",)),
        item("ecefxtf", "ECEF X", NAV_PARA2=("ecef_x",)),
        item("ecefytf", "ECEF Y", NAV_PARA2=("ecef_y",)),
        item("ecefztf", "ECEF Z", NAV_PARA2=("ecef_z",)),
    )),
    Entry(View("IMU View", "imuViewButton", "imuWindow"), (
        item("tempTf", "device temperature", SENS_PARA=("temperature",)),
        item("pTf", "angular rate X", SENS_PARA=("rate_x",), AOSEN=("rate_x",)),
        item("qTf", "angular rate Y", SENS_PARA=("rate_y",), AOSEN=("rate_y",)),
        item("rTf", "angular rate Z", SENS_PARA=("rate_z",), AOSEN=("rate_z",)),
        item("mag1Tf", "magnetic field X", SENS_PARA=("mag_x",)),
        item("mag2Tf", "magnetic field Y", SENS_PARA=("mag_y",)),
        item("mag3Tf", "magnetic field Z", SENS_PARA=("mag_z",)),
        item("accX", "acceleration X", SENS_PARA=("acc_x",), AOSEN=("acc_x",)),
        item("accY", "acceleration Y", SENS_PARA=("acc_y",), AOSEN=("acc_y",)),
        item("accZ", "acceleration Z", SENS_PARA=("acc_z",), AOSEN=("acc_z",)),
        item("barPressureTf", "pressure", SENS_PARA=("pressure",)),
        item("barTemperatureTf", "pressure sensor temperature", SENS_PARA=("pressure_temperature",)),
        item("mslAltTfimu", "barometric altitude", SENS_PARA=("baro_altitude",)),
        item("eulerRateRimu", "roll rate", SENS_PARA=("roll_rate",), AOSEN=("roll_rate",)),
        item("eulerRatePimu", "pitch rate", SENS_PARA=("pitch_rate",), AOSEN=("pitch_rate",)),
        item("eulerRateYimu", "yaw rate", SENS_PARA=("yaw_rate",), AOSEN=("yaw_rate",)),
    )),
    Entry(View("Pure Inertial Output View", "pureInsButton", "pureInsWindow"), (
        item("purePosXTf", "position X", PURE_INS=("pos_x",)),
        item("purePosYTf", "position Y", PURE_INS=("pos_y",)),
        item("purePosZTf", "position Z", PURE_INS=("pos_z",)),
        item("pureVxTf", "VX", PURE_INS=("vx",)),
        item("pureVyTf", "VY", PURE_INS=("vy",)),
        item("pureVzTf", "VZ", PURE_INS=("vz",)),
        item("pureHeadingTf", "heading", 360, PURE_INS=("heading",)),
        item("purePitchTf", "pitch", 360, PURE_INS=("pitch",)),
        item("pureRollTf", "roll", 360, PURE_INS=("roll",)),
    )),
    Entry(View("Heading View", "headingViewButton", "headingWindow"), (
        item("headingData", "heading", 360, NAV_PARA1=("heading", "yaw"), AOATT=("heading",), GPRMC=("heading",)),
    )),
    Entry(View("Cockpit View", "cockpitViewButton", "cockpitWindow"), (
        item("rollData", "roll", 360, NAV_PARA1=("roll",), AOATT=("roll",)),
        item("pitchData", "pitch", 360, NAV_PARA1=("pitch",), AOATT=("pitch",)),
        item("headingData", "heading", 360, NAV_PARA1=("heading", "yaw"), AOATT=("heading",), GPRMC=("heading",)),
    )),
    Entry(View("Altitude View", "altitudeViewButton", "altitudeWindow"), (
        item("altitudeTextView", "altitude", NAV_PARA1=("altitude",), GPGGA=("altitude",)),
    )),
    Entry(View("Position View", "chartViewButton", "chartWindow"), (
        item("xValues1", "latitude", NAV_PARA1=("latitude",), GPGGA=("latitude",), GPRMC=("latitude",)),
        item("yValues1", "longitude", NAV_PARA1=("longitude",), GPGGA=("longitude",), GPRMC=("longitude",)),
        item("altitudeValues1", "altitude", NAV_PARA1=("altitude",), GPGGA=("altitude",)),
    )),
    Entry(View("Maps Position View", "positionViewButton", "positionWindow"), (
        item("xValues", "latitude", NAV_PARA1=("latitude",), GPGGA=("latitude",), GPRMC=("latitude",)),
        item("yValues", "longitude", NAV_PARA1=("longitude",), GPGGA=("longitude",), GPRMC=("longitude",)),
        item("altitudeValues", "altitude", NAV_PARA1=("altitude",), GPGGA=("altitude",)),
    )),
    # The Velocity View redraws constantly, so it is last: opened last, it does not disturb the others.
    Entry(View("Velocity View", "velocityViewButton", "velocityWindow"), (
        item("VNData", "VN", NAV_PARA1=("vn",), AOVEL=("vn",)),
        item("VEData", "VE", NAV_PARA1=("ve",), AOVEL=("ve",)),
        item("VDData", "VD", NAV_PARA1=("vd",), AOVEL=("vd",)),
        item("VXData", "VX", NAV_PARA2=("vx",), AOVEL=("vx",)),
        item("VYData", "VY", NAV_PARA2=("vy",), AOVEL=("vy",)),
        item("VZData", "VZ", NAV_PARA2=("vz",), AOVEL=("vz",)),
        item("speedData", "speed", NAV_PARA1=(), AOVEL=("speed",), GPRMC=("speed",)),  # NAV_PARA1: the GUI computes it
    )),
)  # fmt: skip


STATUS_PACKETS = ("AOSTS",)  # carry INS_STS / HW_STS: the Diagnostic View's LEDs follow them (not in CATALOG: LEDs, no text fields)
# one row each: the INS status (Filter Source LEDs) and the hardware status (health LEDs, reset flag)
DIAGNOSTIC_VIEWS = (
    View("Diagnostic View", *diagnostic_view.DIAGNOSTIC_VIEW, status="INS_STS"),
    View("Diagnostic View", *diagnostic_view.DIAGNOSTIC_VIEW, status="HW_STS"),
)


def views_for(packet):
    """The views with the fields ``packet`` feeds (and a test compares), in catalogue order; for a status packet the two
    Diagnostic View rows last (INS status, hardware status)."""
    result = []
    for entry in CATALOG:
        fields = tuple(
            Field(entry_item.help_text, entry_item.name, entry_item.keys(packet), entry_item.wrap)
            for entry_item in entry.items if entry_item.keys(packet)
        )
        if fields:
            result.append(replace(entry.view, fields=fields))
    if packet in STATUS_PACKETS:
        result += DIAGNOSTIC_VIEWS
    return tuple(result)
