"""Talking to the simulator directly, as a device configuration tool would, while AICS v2 is not connected.

The simulator serves one TCP client at a time and keeps one stored payload per property for as long as it runs
(DeviceSimulator.storedPayloads, starting at the descriptor defaults), so a value written here is what AICS reads at
its next connect. A read is the frame 0x00A1 with the property id (u16 big-endian) as payload; the reply is a frame
with the property's id. A write is a frame with the property's id and its payload; an "echo" property answers with
its stored payload. Output frames stream to every client from the moment it is accepted and are skipped here.
"""

import socket
import struct
import time

from Frame_Work_AICS2.helpers.binary_frames import HEADER
from Frame_Work_AICS2.helpers.simulator import SIM_HOST, SIM_PORT

READ_COMMAND = 0x00A1  # FrameCodec.READ_COMMAND
REPLY_TIMEOUT = 3  # s: for the reply after sending a frame


def encode(property_id, payload):
    """A frame: header, length (bytes before the check byte, u16 big-endian), id, payload, XOR check byte."""
    body = HEADER + struct.pack(">HH", len(HEADER) + 4 + len(payload), property_id) + bytes(payload)
    check = 0
    for byte in body:
        check ^= byte
    return body + bytes([check])


def exchange(request, reply_id, timeout=REPLY_TIMEOUT):
    """Connect, send ``request``, return the payload of the first frame with id ``reply_id`` (None if none came
    within ``timeout`` s), disconnect."""
    with socket.create_connection((SIM_HOST, SIM_PORT), timeout=timeout) as link:
        link.sendall(request)
        data, deadline = b"", time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                chunk = link.recv(4096)
            except socket.timeout:
                break
            if not chunk:
                break
            data += chunk
            while True:
                start = data.find(HEADER)
                if start < 0 or len(data) < start + 8:
                    break
                length = struct.unpack(">H", data[start + 4:start + 6])[0]
                if len(data) < start + length + 1:
                    break
                frame, data = data[start:start + length + 1], data[start + length + 1:]
                if struct.unpack(">H", frame[6:8])[0] == reply_id:
                    return frame[8:-1]
    return None


def read_property(property_id):
    """The payload the simulator replies for a read of ``property_id``, or None."""
    return exchange(encode(READ_COMMAND, struct.pack(">H", property_id)), property_id)


def write_property(property_id, payload):
    """Write ``payload`` to ``property_id``; return the reply's payload (the stored value for "echo"), or None."""
    return exchange(encode(property_id, payload), property_id)
