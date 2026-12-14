"""The seven NMEA sentences of the PLX3-N as the Raw Data Packet View lists them, decoded to what the views show.

Sentence formats from the PLX3-N user manual (section 7.2); what the GUI does with each field from its own parser
(nmea.NMEAProcessor in the GUI jar, read with javap) and its view controllers. Every decode function takes one line
and returns the values the views show, under the names helpers/view_fields.py uses; a line that is not a whole
sentence (checksum, too few fields, a field that is not a number) raises ValueError with what is wrong.

GPGGA  $GPGGA,HHMMSS.ss,lat,N/S,lon,E/W,fix type,satellites,HDOP,altitude,M,undulation,M,,*CS
       latitude / longitude DDmm.mmmm -> degrees (S / W negative); fix = 1 if fix type is not 0; the GNSS View shows
       its altitude as (AOGPS / GPS_PARA altitude - undulation), and GPGGA sets only the undulation, so it shows
       -undulation ("msl_altitude").
GPRMC  $GPRMC,HHMMSS.ss,A/V,lat,N/S,lon,E/W,SOG (knots),COG,DDMMYY,variation,E/W,mode*CS
       fix = 1 for A, 0 otherwise; speed = SOG x 0.514444 (m/s); heading = COG (degrees).
AOATT  $AOATT,roll,pitch,heading,Q0,Q1,Q2,Q3,...*CS       angles in degrees (the GUI's default unit)
AOVEL  $AOVEL,Vx,Vy,Vz,Vn,Ve,Vd*CS                         m/s; speed = sqrt(Vn^2 + Ve^2)
AOSTS  $AOSTS,TIME,MSEC,INS_STS,HW_STS*CS                  TIME, INS_STS, HW_STS hex; MSEC decimal microseconds;
       fix = HW_STS bit 16, fix type = bits 17-20.
AOSEN  $AOSEN,A_X,A_Y,A_Z,BR_X,BR_Y,BR_Z,ER_R,ER_P,ER_Y*CS
       the GUI shows acceleration = A x ACC_FACTOR (-9.7841: g to m/s^2, sign flipped), body rates converted from
       rad/s to degrees/s, Euler rates as they are (EULER_RATE_FACTOR = 1; the manual gives rad/s - see the note).
AOGPS  $AOGPS,fix,fix type,satellites,lat,lon,altitude,SOG,COG,PDOP*CS   lat / lon in decimal degrees; the GNSS
       View shows altitude - undulation, and with only AOGPS on the undulation is 0.

GPGGA and GPRMC carry the UTC time of day, AOSTS the epoch time: their decode gives "epoch" (seconds) and "micro"
(microseconds), as the binary packets do. AOATT, AOVEL, AOSEN and AOGPS carry no time.
"""

import math
from functools import reduce

from Frame_Work_PLX3N.helpers import raw_data


SENTENCES = ("GPGGA", "GPRMC", "AOATT", "AOVEL", "AOSTS", "AOSEN", "AOGPS")
BOXES = dict(zip(SENTENCES, ("Gpgga", "Gprmc", "Aoatt", "Aovel", "Aosts", "Aosen", "Aogps")))  # rs232<box>Cb
KNOTS = 0.514444  # m/s per knot, as the GUI converts GPRMC's SOG
ACC_FACTOR = -9.7841  # the GUI's factor from AOSEN acceleration (g) to the IMU View (m/s^2)
EULER_RATE_FACTOR = 1.0  # the GUI shows AOSEN's Euler rates unconverted, although it converts the body rates


def raw_packets(name):
    """The Raw Data View lines of one sentence."""
    return raw_data.PacketSet("NMEA", line_start="$", headers={name: f"${name}"}, separator=",")


def fields_of(line, minimum):
    """The fields of a sentence (field 0 is its name, the checksum removed) after checking its checksum."""
    if not line.startswith("$") or "*" not in line:
        raise ValueError(f"not a sentence: {line[:40]}")
    body, given = line[1:].rsplit("*", 1)
    expected = reduce(lambda value, char: value ^ ord(char), body, 0)  # XOR of the characters between $ and *
    try:
        checksum = int(given.strip(), 16)
    except ValueError:
        raise ValueError(f"checksum '{given.strip()}' is not hex") from None
    if checksum != expected:
        raise ValueError(f"checksum is {given.strip().upper()}, expected {expected:02X}")
    fields = body.split(",")
    if len(fields) < minimum:
        raise ValueError(f"{len(fields)} fields instead of at least {minimum}")
    return fields


def number(text):
    """A numeric field; an empty one is 0 (the GUI skips it and keeps 0 in a GUI that just started)."""
    return float(text) if text.strip() else 0.0


def latitude(text, hemisphere):
    """DDmm.mmmm to degrees, negative in the south."""
    if not text.strip():
        return 0.0
    value = int(text[:2]) + float(text[2:]) / 60
    return -value if hemisphere.strip().upper() == "S" else value


def longitude(text, hemisphere):
    """DDDmm.mmmm to degrees, negative in the west."""
    if not text.strip():
        return 0.0
    raw = float(text)
    degrees = int(raw / 100)
    value = degrees + (raw - degrees * 100) / 60
    return -value if hemisphere.strip().upper() == "W" else value


def time_of_day(text):
    """HHMMSS.ss to ``(seconds of the day, microseconds)``."""
    seconds = int(text[0:2]) * 3600 + int(text[2:4]) * 60 + float(text[4:])
    return int(seconds), round((seconds - int(seconds)) * 1_000_000)


def decode_gpgga(line):
    f = fields_of(line, 12)
    epoch, micro = time_of_day(f[1])
    fix_type = int(f[6]) if f[6].strip() else 0
    undulation = number(f[11])
    return {
        "epoch": epoch, "micro": micro, "latitude": latitude(f[2], f[3]), "longitude": longitude(f[4], f[5]),
        "fix_type": fix_type, "fix": 1 if fix_type else 0, "satellites": int(number(f[7])), "hdop": number(f[8]),
        "altitude": number(f[9]), "undulation": undulation, "msl_altitude": 0.0 - undulation,
    }  # fmt: skip


def decode_gprmc(line):
    f = fields_of(line, 9)
    epoch, micro = time_of_day(f[1])
    return {
        "epoch": epoch, "micro": micro, "fix": 1 if f[2].strip() == "A" else 0,
        "latitude": latitude(f[3], f[4]), "longitude": longitude(f[5], f[6]),
        "speed": number(f[7]) * KNOTS, "heading": number(f[8]),
    }  # fmt: skip


def decode_aoatt(line):
    f = fields_of(line, 8)
    roll, pitch, heading, q0, q1, q2, q3 = (number(text) for text in f[1:8])
    return {"roll": roll, "pitch": pitch, "heading": heading, "q0": q0, "q1": q1, "q2": q2, "q3": q3}


def decode_aovel(line):
    f = fields_of(line, 7)
    vx, vy, vz, vn, ve, vd = (number(text) for text in f[1:7])
    return {"vx": vx, "vy": vy, "vz": vz, "vn": vn, "ve": ve, "vd": vd, "speed": math.hypot(vn, ve)}


def decode_aosts(line):
    f = fields_of(line, 5)
    hw_status = int(f[4], 16)
    return {
        "epoch": int(f[1], 16), "micro": int(f[2]), "ins_status": int(f[3], 16), "hw_status": hw_status,
        "fix": (hw_status >> 16) & 1, "fix_type": (hw_status >> 17) & 0xF,
    }  # fmt: skip


def decode_aosen(line):
    f = fields_of(line, 10)
    acc_x, acc_y, acc_z, rate_x, rate_y, rate_z, roll_rate, pitch_rate, yaw_rate = (number(text) for text in f[1:10])
    return {
        "acc_x": acc_x * ACC_FACTOR, "acc_y": acc_y * ACC_FACTOR, "acc_z": acc_z * ACC_FACTOR,
        "rate_x": math.degrees(rate_x), "rate_y": math.degrees(rate_y), "rate_z": math.degrees(rate_z),
        "roll_rate": roll_rate * EULER_RATE_FACTOR, "pitch_rate": pitch_rate * EULER_RATE_FACTOR,
        "yaw_rate": yaw_rate * EULER_RATE_FACTOR,
    }  # fmt: skip


def decode_aogps(line):
    f = fields_of(line, 10)
    altitude = number(f[6])
    return {
        "fix": int(number(f[1])), "fix_type": int(number(f[2])), "satellites": int(number(f[3])),
        "latitude": number(f[4]), "longitude": number(f[5]), "altitude": altitude, "msl_altitude": altitude - 0.0,
        "pdop": number(f[9]),
    }  # fmt: skip


DECODE = {
    "GPGGA": decode_gpgga, "GPRMC": decode_gprmc, "AOATT": decode_aoatt, "AOVEL": decode_aovel,
    "AOSTS": decode_aosts, "AOSEN": decode_aosen, "AOGPS": decode_aogps,
}  # fmt: skip
TIME_STAMPED = ("GPGGA", "GPRMC", "AOSTS")
