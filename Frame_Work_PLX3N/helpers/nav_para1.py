"""NAV_PARA1 (binary) frames in a GUI's .log file and the CSV exported from it.

The frame layout was found by decoding a logged frame against its CSV row (all 80 rows of that
log matched); it is not taken from the ICD. Offsets are from the start of the 73-byte frame, values
are little endian:

    0  header 05 05 05 05 00 48 AA A1    24 roll, 28 pitch, 32 yaw, 36 heading (float32, radians)
    8  epoch time (uint32, UTC seconds)  40 VN, 44 VE, 48 VD (float32, m/s)
   12  microseconds (uint32)             52 latitude, 60 longitude (float64, degrees)
   16  INS status (uint32)               68 altitude (float32, m)
   20  hardware status (uint32)          72 CRC (XOR of the bytes before it)

The exported CSV has a column for every packet type; the columns NAV_PARA1 does not carry stay 0.
"""

import csv
import io
import math
import struct
import time
from functools import reduce
from operator import xor
from pathlib import Path

from Frame_Work_PLX3N.helpers import raw_data


HEADER = bytes.fromhex("05 05 05 05 00 48 AA A1")
FRAME_SIZE = 73  # the length field (0x48 = 72) is the frame size - 1
RAW_PACKETS = raw_data.PacketSet(
    "binary", line_start="05 05 05 05", headers={"NAV_PARA1": "05 05 05 05 00 48 AA A1"}, separator=" ", header_width=23
)

# The NAV_PARA1 parameters of the test case and the CSV columns that carry them. The frame has a yaw
# and a heading; the CSV has one "Heading" column and no yaw column.
PARAMETER_COLUMNS = {
    "Epoch time": ("INS Date", "INS Time"),
    "Microseconds": ("Micro seconds",),
    "INS Status": ("INS Status",),
    "Hw Status": ("Hardware Status",),
    "Euler angles": ("Roll (degree)", "Pitch (degree)"),
    "Heading": ("Heading (degree)",),
    "Vned": ("VN (m/s)", "VE (m/s)", "VD (m/s)"),
    "Position": ("Latitude (degree)", "Longitude (degree)", "Ellipsoidal Altitude (meter)"),
}
DERIVED_COLUMNS = ("Speed (m/s)",)  # the GUI computes it from VN and VE
# The CSV columns each binary packet fills, read from a log in which one more packet was turned on every 10 s: a
# column belongs to the packet that was turned on in the slot it first held data. Columns that stayed 0 on a unit
# without GNSS fix (the GNSS position, fix and velocity columns) are not listed.
PACKET_COLUMNS = {
    "NAV_PARA1": (
        "Latitude (degree)", "Longitude (degree)", "Ellipsoidal Altitude (meter)", "Roll (degree)", "Pitch (degree)",
        "Heading (degree)", "VN (m/s)", "VE (m/s)", "VD (m/s)", "INS Status", "Hardware Status",
    ),
    "NAV_PARA2": (
        "VX (m/s)", "VY (m/s)", "VZ (ms)", "Q0", "Q1", "Q2", "Q3", "ECEF X (meter)", "ECEF Y (meter)", "ECEF Z (meter)",
        "Alignment Status",
    ),
    "SENS_PARA": (
        "Rate X (degree/s)", "Rate Y (degree/s)", "Rate Z (degree/s)", "Acc X (m/s²)", "Acc Y (m/s²)", "Acc Z (m/s²)",
        "Mag X (mGauss)", "Mag Y (mGauss)", "Mag Z (mGauss)", "Euler Rate R (degree/s)", "Euler Rate P (degree/s)",
        "Euler Rate Y (degree/s)", "Barometric Pressure (pascals)", "Temperature (pressure sensor) (°C)",
        "Barometric Altitude (meter)", "Temperature (°C)",
    ),
    "GPS_PARA": ("PDOP", "HDOP", "GDOP", "GNSS Alt (MSL) (meter)", "Undulation (m)", "GNSS Status"),
    "PURE_INS": (
        "Pure Roll (degree)", "Pure Pitch (degree)", "Pure Heading (degree)", "Pure Vx (m/s)", "Pure Vy (m/s)",
        "Pure Vz (m/s)", "Pure Position X (m)", "Pure Position Y (m)", "Pure Position Z (m)",
    ),
    "EXT_GPS_PARA": ("VDOP", "hAcc (meter)", "vAcc (meter)", "sAcc (m/s)"),
}  # fmt: skip

TWO_DECIMALS = 0.0055  # the CSV prints angles, velocities and the altitude with two decimals
# (csv column, decoded value, tolerance) of the numbers compared one to one; the rest is in compare_row
NUMBER_COLUMNS = (
    ("Roll (degree)", "roll", TWO_DECIMALS),
    ("Pitch (degree)", "pitch", TWO_DECIMALS),
    ("VN (m/s)", "vn", TWO_DECIMALS),
    ("VE (m/s)", "ve", TWO_DECIMALS),
    ("VD (m/s)", "vd", TWO_DECIMALS),
    ("Latitude (degree)", "latitude", None),  # printed with eight decimals
    ("Longitude (degree)", "longitude", None),
    ("Ellipsoidal Altitude (meter)", "altitude", TWO_DECIMALS),
)
DAY_SECONDS = 86400


# --- The .log file ----------------------------------------------------------------------------
def read_frames(path):
    """``(frames, extra)``: the 73-byte frames of a .log file and the bytes left after the last whole one."""
    data = Path(path).read_bytes()
    count = len(data) // FRAME_SIZE
    return [data[i * FRAME_SIZE:(i + 1) * FRAME_SIZE] for i in range(count)], len(data) % FRAME_SIZE


def frame_problems(frames):
    """What is wrong with the frames: not a NAV_PARA1 header, or a CRC that is not the XOR of the bytes before it."""
    problems = []
    for number, frame in enumerate(frames, start=1):
        if frame[: len(HEADER)] != HEADER:
            problems.append(f"frame {number}: header is {frame[: len(HEADER)].hex(' ').upper()}")
        elif reduce(xor, frame[:-1]) != frame[-1]:
            problems.append(f"frame {number}: CRC is {frame[-1]:02X}, expected {reduce(xor, frame[:-1]):02X}")
    return problems


def decode(frame):
    """The values of one frame; angles in degrees."""
    epoch, micro, ins_status, hw_status = struct.unpack_from("<4I", frame, 8)
    roll, pitch, yaw, heading = (math.degrees(angle) for angle in struct.unpack_from("<4f", frame, 24))
    vn, ve, vd = struct.unpack_from("<3f", frame, 40)
    latitude, longitude = struct.unpack_from("<2d", frame, 52)
    (altitude,) = struct.unpack_from("<f", frame, 68)
    return {
        "epoch": epoch, "micro": micro, "ins_status": ins_status, "hw_status": hw_status,
        "roll": roll, "pitch": pitch, "yaw": yaw, "heading": heading, "vn": vn, "ve": ve, "vd": vd,
        "latitude": latitude, "longitude": longitude, "altitude": altitude,
    }  # fmt: skip


# --- The CSV ----------------------------------------------------------------------------------
class Table:
    """An exported CSV: its header and its rows, all as text."""

    def __init__(self, path):
        raw = Path(path).read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")  # the GUI writes ANSI: "°" is the byte B0
        rows = list(csv.reader(io.StringIO(text, newline="")))
        self.header = rows[0] if rows else []
        self.rows = rows[1:]

    def index(self, name):
        return self.header.index(name)

    def missing(self, names):
        return [name for name in names if name not in self.header]


def blank_or_ragged(table):
    """``(blank, ragged)``: how many cells are empty, and the numbers of the rows with the wrong column count."""
    blank = sum(1 for row in table.rows for cell in row if not cell.strip())
    ragged = [number for number, row in enumerate(table.rows, start=1) if len(row) != len(table.header)]
    return blank, ragged


def is_zero(text):
    try:
        return float(text) == 0
    except ValueError:
        pass
    try:
        return int(text, 16) == 0
    except ValueError:
        return False


def foreign_nonzero(table, rows=None, own=None):
    """``{column: rows that are not 0}`` for every column NAV_PARA1 does not carry (in ``rows``, default all).

    ``own`` is the set of columns that may be anything: the columns of another packet."""
    rows = table.rows if rows is None else rows
    if own is None:
        own = {name for names in PARAMETER_COLUMNS.values() for name in names} | set(DERIVED_COLUMNS)
    nonzero = {}
    for column, name in enumerate(table.header):
        if name in own:
            continue
        count = sum(1 for row in rows if column < len(row) and not is_zero(row[column]))
        if count:
            nonzero[name] = count
    return nonzero


def timeline(table, rows=None):
    """Seconds of the day of every row (default all), from INS Time and Micro seconds."""
    clock, micro = table.index("INS Time"), table.index("Micro seconds")
    times = []
    for row in table.rows if rows is None else rows:
        hours, minutes, seconds = (int(part) for part in row[clock].split(":"))
        times.append(hours * 3600 + minutes * 60 + seconds + int(row[micro]) / 1e6)
    return times


def frame_key(values):
    """The time stamp of a decoded frame in microseconds of the day (UTC), as ``timeline`` gives it for a CSV row."""
    return (values["epoch"] % DAY_SECONDS) * 1_000_000 + values["micro"]


def period_problems(times, period, tolerance):
    """``(smallest step, largest step, bad)``; ``bad`` is ``[(step number, step)]`` for the steps that are not ``period``."""
    steps = [(later - earlier) % DAY_SECONDS for earlier, later in zip(times, times[1:])]
    bad = [(number, step) for number, step in enumerate(steps, start=1) if abs(step - period) > tolerance]
    return (min(steps), max(steps), bad) if steps else (None, None, bad)


def _angle_difference(first, second):
    return abs((first - second + 180) % 360 - 180)


def compare_row(values, table, row):
    """Where a CSV row differs from the frame it was exported from (``values`` = ``decode(frame)``)."""
    problems = []

    def cell(name):
        return row[table.index(name)].strip()

    try:
        date = tuple(int(part) for part in cell("INS Date").split("/"))
        clock = tuple(int(part) for part in cell("INS Time").split(":"))
        moment = time.gmtime(values["epoch"])
        year = moment.tm_year % 100
        if clock != (moment.tm_hour, moment.tm_min, moment.tm_sec) or date not in (
            (moment.tm_mday, moment.tm_mon, year),
            (moment.tm_mon, moment.tm_mday, year),
        ):
            problems.append(f"epoch time: CSV {cell('INS Date')} {cell('INS Time')}, frame {values['epoch']} s (UTC)")
        if int(cell("Micro seconds")) != values["micro"]:
            problems.append(f"Micro seconds: CSV {cell('Micro seconds')}, frame {values['micro']}")
        for name, key in (("INS Status", "ins_status"), ("Hardware Status", "hw_status")):
            if int(cell(name), 16) != values[key]:
                problems.append(f"{name}: CSV {cell(name)}, frame 0x{values[key]:X}")
        heading = float(cell("Heading (degree)"))
        if min(_angle_difference(heading, values["heading"]), _angle_difference(heading, values["yaw"])) > TWO_DECIMALS:
            problems.append(f"Heading: CSV {heading}, frame heading {values['heading']:.4f}, yaw {values['yaw']:.4f}")
        for name, key, tolerance in NUMBER_COLUMNS:
            shown, expected = float(cell(name)), values[key]
            allowed = tolerance if tolerance is not None else 5e-8 + abs(expected) * 1e-12
            if not (math.isnan(shown) and math.isnan(expected)) and not abs(shown - expected) <= allowed:
                problems.append(f"{name}: CSV {cell(name)}, frame {expected:.8g}")
    except (ValueError, IndexError) as error:
        problems.append(f"a cell could not be read ({type(error).__name__}: {error})")
    return problems


def compare_tables(first, second):
    """Rows of two CSVs that fall in the time both cover: are they the same rows, with the same values?

    Returns ``{"seconds": overlap, "first_missing": [...], "second_missing": [...], "common": n,
    "different": [(time stamp, [differing columns])]}``; a row is told by its date, time and microseconds.
    """

    def keyed(table):
        date = table.index("INS Date")
        return {
            (row[date], second): row
            for row, second in zip(table.rows, (round(t * 1e6) for t in timeline(table)))
        }

    rows = (keyed(first), keyed(second))
    if not rows[0] or not rows[1]:
        return {"seconds": 0.0, "first_missing": [], "second_missing": [], "common": 0, "different": []}
    start = max(min(key[1] for key in each) for each in rows)
    end = min(max(key[1] for key in each) for each in rows)
    inside = [{key: row for key, row in each.items() if start <= key[1] <= end} for each in rows]
    common = sorted(set(inside[0]) & set(inside[1]), key=lambda key: key[1])
    different = []
    for key in common:
        columns = [
            first.header[i] for i, (a, b) in enumerate(zip(inside[0][key], inside[1][key])) if a != b
        ]
        if columns or len(inside[0][key]) != len(inside[1][key]):
            different.append((key, columns))
    return {
        "seconds": max(0.0, (end - start) / 1e6),
        "first_missing": sorted(set(inside[1]) - set(inside[0]), key=lambda key: key[1]),
        "second_missing": sorted(set(inside[0]) - set(inside[1]), key=lambda key: key[1]),
        "common": len(common),
        "different": different,
    }
