"""The Hardware Health Status Flag (HW_STS of $AOSTS, also in NAV_PARA1 / NAV_PARA2): what every bit says.

The table is the one the user gave (the protocol document; picture in docs/hw_status_flag.png), stored in the same form as
helpers/ins_status.py. A health, over-range or calibration bit set means "not OK": the Diagnostic View shows its LED red,
a clear bit green (helpers/diagnostic_hw_status.py). The picture's example: Hardware Health Status Flag Value 0x001F0000
(binary 0000 0000 0001 1111 0000 0000 0000 0000) has bits 16..20 set: GNSS Fix, GNSS Fix Type 1111, every health bit
clear, so every health LED is green.

Bits that are not one LED each are stored apart: bit 14, the Reset Flag (1 Watchdog Reset, 0 Power Reset), which the
Diagnostic View shows as a text (RESET_FLAG_TEXTS); bits 17..20, the GNSS Fix Type, a 4-bit code (GNSS_FIX_TYPES).

Where the table and the GUI differ (the GUI read from its jar, DiagnosticViewController_PLX3): the GUI paints bit 22 on
its "Ext Magnetometer" LED and bit 23 on its "Ext Air Speed" LED (grey when no such sensor is configured), the table
calls them Ethernet link status and IP known; the GUI paints bit 31 on its "Hardware Version Detection" LED, the table
calls it Reserved. Those three LEDs are left out (LED None) until it is settled which is right. The Diagnostic View has
no LED for bit 16 (GNSS Fix: the GNSS View shows it, HW-069) nor for bit 30 (Dual Antenna Fix).
"""

# One bit each: (bit, parameter, significance, Diagnostic View LED help text or None for a bit without its own LED)
TABLE = (
    (0, "GPS", "Hardware Health Indication", "failure0"),
    (1, "Accelerometer", "Hardware Health Indication", "failure1"),
    (2, "Gyro", "Hardware Health Indication", "failure2"),
    (3, "Magnetometer", "Hardware Health Indication", "failure3"),
    (4, "Barometer", "Hardware Health Indication", "failure4"),
    (5, "Sensor Supply Voltage", "Over Range Indication", "failure5"),
    (6, "Temperature", "Over Range Indication", "failure6"),
    (7, "Accelerometer Saturation", "Over Range Indication", "failure7"),
    (8, "Gyro Saturation", "Over Range Indication", "failure8"),
    (9, "Reserved", "-", None),
    (10, "ComPort Rx overrun (RS232 / RS422 CH1 / RS422 CH2)", "0 Normal, 1 Overrun", "failure10"),
    (11, "RAM", "Hardware Health Indication", "failure11"),
    (12, "Firmware", "Hardware Health Indication", "failure12"),
    (13, "Config Memory", "Hardware Health Indication", "failure13"),
    (14, "Reset Flag", "1 Watchdog Reset, 0 Power Reset", None),  # a text, not a LED: RESET_FLAG_TEXTS
    (15, "Reserved", "-", None),
    (16, "GNSS Fix", "1 Fix, 0 No Fix", None),  # shown in the GNSS View (HW-069)
    (21, "Reserved", "-", None),
    (22, "Ethernet link status", "Ethernet Indication", None),  # the GUI: its Ext Magnetometer LED
    (23, "IP known", "Ethernet Indication", None),  # the GUI: its Ext Air Speed LED
    (24, "Accelerometer Temperature Calibration", "Calibration Health Indication", "failure24"),
    (25, "Gyro Temperature Calibration", "Calibration Health Indication", "failure25"),
    (26, "Reserved", "-", None),
    (27, "Accelerometer Calibration", "Calibration Health Indication", "failure27"),
    (28, "Gyro Calibration", "Calibration Health Indication", "failure28"),
    (29, "Magnetometer Calibration", "Calibration Health Indication", "failure29"),
    (30, "Dual Antenna Fix", "Green: Fix, Red: No Fix", None),  # no Diagnostic View LED
    (31, "Reserved", "-", None),  # the GUI: its Hardware Version Detection LED
)  # fmt: skip
HEALTH_BITS = {led: bit for bit, _, _, led in TABLE if led}  # LED help text -> the bit that makes it red

# Bit 14: the Reset Flag, which the Diagnostic View shows as a text (the texts read from the GUI jar)
RESET_FLAG_BIT = 14
RESET_FLAG_TEXTS = {"PWR Reset": 0, "WDT Reset": 1}  # the reset flag text -> bit 14

# Bits 17..20: the GNSS Fix Type, a 4-bit code
GNSS_FIX_TYPE_SHIFT = 17
GNSS_FIX_TYPES = {0: "NO FIX", 1: "GNSS FIX", 2: "DGNSS FIX", 4: "RTK FIX", 5: "RTK FLOAT", 6: "SBAS FIX"}


def gnss_fix_type_code(hw_status):
    """The 4-bit GNSS Fix Type code in bits 20..17."""
    return (hw_status >> GNSS_FIX_TYPE_SHIFT) & 0xF


def gnss_fix_type(hw_status):
    """The GNSS Fix Type the code in bits 20..17 names."""
    return GNSS_FIX_TYPES.get(gnss_fix_type_code(hw_status), "not in the table")


def describe(hw_status):
    """The status as text: its binary form, every set bit of the table, and the GNSS Fix Type (bits 17..20)."""
    names = [f"bit {bit} {parameter}" for bit, parameter, _, _ in TABLE if (hw_status >> bit) & 1]
    names.append(f"bits 20..17 = {gnss_fix_type_code(hw_status):04b}: GNSS Fix Type {gnss_fix_type(hw_status)}")
    return f"HW_STS 0x{hw_status:08X} = {hw_status:032b}: " + "; ".join(names)
