"""The INS Status Flag (INS_STS of $AOSTS, also in NAV_PARA1 / NAV_PARA2): which bit says which filter source is in use.

The table is the one the user gave (the protocol document; picture in docs/ins_status_flag.png). A set bit means that
source is the one in use for the parameter; the Diagnostic View shows it as a green LED, every other source's LED grey
(helpers/diagnostic_view.py). The picture's example: INS Status Flag Value 0x21040884 (binary
0010 0001 0000 0100 0000 1000 1000 0100) has bits 2, 7, 11, 18, 24 and 29 set: Position Inertial, Attitude Inertial,
Heading External, Velocity Inertial, Altitude Inertial and a reserved bit, with bits 30 / 31 clear (Vertical Velocity
Inertial), so exactly those six Inertial / External LEDs are green.

Bits 0..27 are one bit per source (TABLE: green LED = 1, grey = 0). Bits 28..31 are not: they are the Vertical Speed,
stored apart in VERTICAL_SPEED. Bits 28 and 29 are reserved; bits 31..30 together are a code: both clear Inertial, only
bit 30 GNSS, only bit 31 Barometer, both set External (the user; the GUI jar reads them the same way). So the four
Vertical Speed LEDs each stand for a code, not for a bit.
"""

# Bits 0..27: (bit, parameter, source, Diagnostic View LED help text or None for a reserved / unlabelled bit)
TABLE = (
    (0, "Position", "GNSS", "fsPositionGnss"),
    (1, "Position", "External", "fsPositionExternal"),
    (2, "Position", "Inertial", "fsPositionInertial"),
    (3, "Position", "Reserved", None),
    (4, "Position", "Reserved", None),
    (5, "Attitude", "GNSS", "fsAttitudeGnss"),
    (6, "Attitude", "External", "fsAttitudeExternal"),
    (7, "Attitude", "Inertial", "fsAttitudeInertial"),
    (8, "Attitude", "Reserved", None),
    (9, "Attitude", "Reserved", None),
    (10, "Heading", "GNSS", "fsHeadingGnss"),
    (11, "Heading", "External", "fsHeadingExternal"),
    (12, "Heading", "Inertial", "fsHeadingInertial"),
    (13, "Heading", "Internal Magnetometer", "fsHeadingMag"),
    (14, "Heading", "External Magnetometer", "fsHeadingExtMag"),
    (15, "Heading", "Reserved", None),  # the GUI has no LED for it
    (16, "Horizontal Speed", "GNSS", "fsVelocityGnss"),
    (17, "Horizontal Speed", "External", "fsVelocityExternal"),
    (18, "Horizontal Speed", "Inertial", "fsVelocityInertial"),
    (19, "Horizontal Speed", "Reserved", None),  # the GUI has no LED for it
    (20, "Horizontal Speed", "Reserved", None),
    (21, "Horizontal Speed", "Reserved", None),
    (22, "Altitude", "GNSS", "fsAltitudeGnss"),
    (23, "Altitude", "External", "fsAltitudeExternal"),
    (24, "Altitude", "Inertial", "fsAltitudeInertial"),
    (25, "Altitude", "Barometer", "fsAltitudeBaro"),
    (26, "Altitude", "Reserved", None),
    (27, "Altitude", "Reserved", None),
)  # fmt: skip
FILTER_BITS = {led: bit for bit, _, _, led in TABLE if led}  # LED help text -> the bit that makes it green

# Bits 28..31: Vertical Speed. Not one bit per source: bits 28 and 29 are reserved, bits 31..30 together are a code.
VERTICAL_SPEED_RESERVED_BITS = (28, 29)
VERTICAL_SPEED_SHIFT = 30  # the code is (INS_STS >> 30) & 0b11
# (code in bits 31..30, source, Diagnostic View LED help text)
VERTICAL_SPEED = (
    (0b00, "Inertial", "fsVerSpdInertial"),  # both bits clear
    (0b01, "GNSS", "fsVerSpdGps"),  # only bit 30 set
    (0b10, "Barometer", "fsVerSpdBaro"),  # only bit 31 set
    (0b11, "External", "fsVerSpdExt"),  # both bits set
)
VERTICAL_SPEED_LEDS = {led: code for code, _, led in VERTICAL_SPEED}  # LED help text -> the code that makes it green


def vertical_speed_code(ins_status):
    """The 2-bit Vertical Speed code in bits 31..30."""
    return (ins_status >> VERTICAL_SPEED_SHIFT) & 0b11


def vertical_speed(ins_status):
    """The Vertical Speed source that the code in bits 31..30 selects."""
    return next(source for code, source, _ in VERTICAL_SPEED if code == vertical_speed_code(ins_status))


def describe(ins_status):
    """The status as text: its binary form, what every set bit of bits 0..27 means, and the Vertical Speed (bits 28..31)."""
    names = [f"bit {bit} {parameter} {source}" for bit, parameter, source, _ in TABLE if (ins_status >> bit) & 1]
    names += [f"bit {bit} Vertical Speed Reserved" for bit in VERTICAL_SPEED_RESERVED_BITS if (ins_status >> bit) & 1]
    names.append(f"bits 31..30 = {vertical_speed_code(ins_status):02b}: Vertical Speed {vertical_speed(ins_status)}")
    return f"INS_STS 0x{ins_status:08X} = {ins_status:032b}: " + "; ".join(names)
