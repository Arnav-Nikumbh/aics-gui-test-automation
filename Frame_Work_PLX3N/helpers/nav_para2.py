"""NAV_PARA2 (binary) frames as the Raw Data Packet View lists them.

The frame layout is taken from the virtual device's profile (Frame_Work/serial_packets/profiles/nav_para2.py, whose
quaternion and ECEF values the GUI showed in TC-046); it has not been checked against a frame of the real PLX3-N yet.
Offsets are from the start of the 81-byte frame, values are little endian:

    0  header 05 05 05 05 00 50 A2 A2     24 Q0, 28 Q1, 32 Q2, 36 Q3 (float32)
    8  epoch time (uint32, UTC seconds)    40 VX, 44 VY, 48 VZ (float32, m/s)
   12  microseconds (uint32)               52 ECEF X, 60 ECEF Y, 68 ECEF Z (float64, m)
   16  INS status (uint32)                 76 reserved (uint32; "Alignment Status" in the CSV)
   20  hardware status (uint32)            80 CRC (XOR of the bytes before it)
"""

import struct

from Frame_Work_PLX3N.helpers import raw_data


HEADER = "05 05 05 05 00 50 A2 A2"
RAW_PACKETS = raw_data.PacketSet("binary", line_start="05 05 05 05", headers={"NAV_PARA2": HEADER}, separator=" ", header_width=23)


def decode(frame):
    """The values of one frame."""
    epoch, micro, ins_status, hw_status = struct.unpack_from("<4I", frame, 8)
    q0, q1, q2, q3, vx, vy, vz = struct.unpack_from("<7f", frame, 24)
    ecef_x, ecef_y, ecef_z = struct.unpack_from("<3d", frame, 52)
    (reserved,) = struct.unpack_from("<I", frame, 76)
    return {
        "epoch": epoch, "micro": micro, "ins_status": ins_status, "hw_status": hw_status,
        "q0": q0, "q1": q1, "q2": q2, "q3": q3, "vx": vx, "vy": vy, "vz": vz,
        "ecef_x": ecef_x, "ecef_y": ecef_y, "ecef_z": ecef_z, "reserved": reserved,
    }  # fmt: skip
