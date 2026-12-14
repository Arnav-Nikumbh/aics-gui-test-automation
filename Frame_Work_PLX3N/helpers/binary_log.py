"""The frames of a binary .log file: which packet each one is, its size and its CRC.

A frame is ``05 05 05 05``, the length (uint16 BE = frame size - 1), two command bytes, the payload and a
CRC (XOR of all bytes before it). Besides the six output packets the GUI also writes a 23-byte frame with
command ``02 12`` into the log each time Output settings are saved while it logs. Its payload (14 bytes)
was read from five such frames of one run, not from the ICD: byte 1..6 are the RS232 rates of NAV_PARA1 ..
EXT_GPS_PARA and bytes 8..13 the UART rates, in Hz.
"""

from dataclasses import dataclass
from functools import reduce
from operator import xor
from pathlib import Path


PACKETS = ("NAV_PARA1", "NAV_PARA2", "SENS_PARA", "GPS_PARA", "PURE_INS", "EXT_GPS_PARA")
HEADERS = {  # the first 8 bytes of a frame (05 05 05 05, length, command) -> packet
    "050505050048AAA1": "NAV_PARA1",
    "050505050050A2A2": "NAV_PARA2",
    "050505050050A2A3": "SENS_PARA",
    "050505050038A2A4": "GPS_PARA",
    "05050505003CA2A7": "PURE_INS",
    "050505050030A2A8": "EXT_GPS_PARA",
    "0505050500160212": "SAVE",
}
SAVE = "SAVE"
SAVE_PAYLOAD = 14


@dataclass(frozen=True)
class Frame:
    name: str  # a packet name, SAVE, or "unknown <header>"
    data: bytes
    crc_ok: bool


def parse(path):
    """``(frames, skipped, extra)``: the frames of a .log file, the bytes skipped to find a frame start, and the
    bytes left after the last whole frame."""
    data = Path(path).read_bytes()
    frames, position, skipped = [], 0, 0
    while position + 8 <= len(data):
        if data[position : position + 4] != b"\x05\x05\x05\x05":
            position += 1
            skipped += 1
            continue
        size = int.from_bytes(data[position + 4 : position + 6], "big") + 1
        if position + size > len(data):
            break
        frame = data[position : position + size]
        name = HEADERS.get(frame[:8].hex().upper(), f"unknown {frame[:8].hex(' ').upper()}")
        frames.append(Frame(name, frame, reduce(xor, frame[:-1]) == frame[-1]))
        position += size
    return frames, skipped, len(data) - position


def save_rates(frame):
    """``{"RS232": {packet: Hz}, "UART": {packet: Hz}}`` of a SAVE frame."""
    payload = frame.data[8:-1]
    if len(payload) != SAVE_PAYLOAD:
        return None
    return {
        "RS232": dict(zip(PACKETS, payload[1:7])),
        "UART": dict(zip(PACKETS, payload[8:14])),
    }


def runs(frames):
    """``[(packet, count)]``: the packets of the output frames in order, a packet's consecutive frames as one run."""
    result = []
    for frame in frames:
        if frame.name not in PACKETS:
            continue
        if result and result[-1][0] == frame.name:
            result[-1][1] += 1
        else:
            result.append([frame.name, 1])
    return [(name, count) for name, count in result]
