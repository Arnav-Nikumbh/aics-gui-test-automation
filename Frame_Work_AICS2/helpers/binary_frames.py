"""Aeron binary frames as Raw Data lists them, decoded the way AICS v2 does (TelemetryDecoder, ValueCodec).

A frame is 05 05 05 05 | N (u16 big-endian: the number of bytes before the check byte) | message id (u16
big-endian) | payload (little-endian values) | check byte = XOR of every byte before it (aeron_binary_messages.json,
"notes"). Raw Data shows each frame as one line of upper-case hexadecimal bytes separated by spaces.

The field layouts come from the descriptor files AICS loaded (build_files): the common messages, with the product's
"binaryOverrides" replacing a message of the same id. A field's value is raw x scale + offset, then put in AICS's
uniform units: rad and rad/s to degrees (Math.toDegrees), g to m/s2 (x 9.7841, the firmware's gravity), knots to
m/s (x 1852 / 3600).
"""

import math
import struct

from Frame_Work_AICS2.helpers.build_files import common, products

HEADER = bytes([5, 5, 5, 5])
FORMATS = {"u8": "<B", "i8": "<b", "u16": "<H", "i16": "<h", "u32": "<I", "i32": "<i", "u64": "<Q", "i64": "<q",
           "f32": "<f", "f64": "<d"}
FIRMWARE_GRAVITY = 9.7841  # TelemetryDecoder.FIRMWARE_GRAVITY
METRES_PER_SECOND_PER_KNOT = 1852.0 / 3600.0
DEV_INFO = 0xA2A6  # DeviceInfo.PROPERTY_ID: the identity AICS reads while connecting, not an output message


def message_definitions(product):
    """{message id (int): definition} of the product's binary output messages."""
    by_id = {int(message["id"], 16): message for message in common("aeron_binary_messages.json")["messages"]}
    messages = products()[product]["messages"]
    for override in messages.get("binaryOverrides", []):
        by_id[int(override["id"], 16)] = override
    return {int(text, 16): by_id[int(text, 16)] for text in messages["binary"]}


def streamed_messages(product):
    """{message id: definition} of the messages the simulator streams for ``product`` (OutputMessageEncoder): every
    binary message of the descriptor except DEV_INFO, which is the reply to AICS's identity read (and NavPro, the
    packet with a little-endian header, which no descriptor lists)."""
    return {key: value for key, value in message_definitions(product).items() if key != DEV_INFO}


def parse_line(text):
    """The bytes of a Raw Data line of hexadecimal bytes, or None if the line is not one."""
    parts = text.split(" ")
    if not parts or any(len(part) != 2 for part in parts):
        return None
    try:
        return bytes(int(part, 16) for part in parts)
    except ValueError:
        return None


def frame_problems(frame):
    """What is wrong with a frame's header, length or check byte (an empty list if nothing)."""
    problems = []
    if frame[:4] != HEADER:
        problems.append("does not start with 05 05 05 05")
    if len(frame) >= 6 and struct.unpack(">H", frame[4:6])[0] != len(frame) - 1:
        problems.append(f"length field {struct.unpack('>H', frame[4:6])[0]} for {len(frame)} bytes")
    check = 0
    for byte in frame[:-1]:
        check ^= byte
    if frame and check != frame[-1]:
        problems.append(f"check byte {frame[-1]:02X}, XOR of the bytes before it {check:02X}")
    return problems


def message_id(frame):
    return struct.unpack(">H", frame[6:8])[0]


def uniform(value, unit):
    """TelemetryDecoder.toUniformUnit."""
    if unit in ("rad", "rad/s"):
        return math.degrees(value)
    if unit == "g":
        return value * FIRMWARE_GRAVITY
    if unit == "kn":
        return value * METRES_PER_SECOND_PER_KNOT
    return value


def frame_time(decoded):
    """The frame's time stamp in seconds since 1970 (time.utcSec + time.micro / 1e6) from ``decode``'s result, or None
    if the message has none (EXTD_GPS_PARA, DEV_INFO). The simulator stamps frames with the PC's clock."""
    if "time.utcSec" not in decoded:
        return None
    return decoded["time.utcSec"] + decoded.get("time.micro", 0.0) / 1e6


def line_time(line, definitions):
    """The time stamp of a Raw Data line (``frame_time``), or None if the line is not a whole frame of one of
    ``definitions``' messages or that message has no time stamp."""
    frame = parse_line(line)
    if not frame or len(frame) < 9 or frame_problems(frame) or message_id(frame) not in definitions:
        return None
    return frame_time(decode(frame, definitions[message_id(frame)]))


def decode(frame, definition):
    """{quantity: value in AICS's units} of every numeric field with a quantity, plus the values TelemetryDecoder
    works out (addDerivedValues: nav.speed = sqrt(vn² + ve²) when the message has vn and ve but no speed)."""
    values = {}
    for field in definition["fields"]:
        if not field.get("quantity") or field["type"] not in FORMATS:
            continue
        raw = struct.unpack_from(FORMATS[field["type"]], frame, field["at"])[0]
        engineering = raw * field.get("scale", 1.0) + field.get("offset", 0.0)
        values[field["quantity"]] = uniform(engineering, field.get("unit"))
    if "nav.vn" in values and "nav.ve" in values and "nav.speed" not in values:
        north, east = values["nav.vn"], values["nav.ve"]
        values["nav.speed"] = math.sqrt(north * north + east * east)  # as Java: x * x, not pow
    return values
