"""SENS_PARA, GPS_PARA, PURE_INS and EXT_GPS_PARA (binary) frames as the Raw Data Packet View lists them.

The layouts are taken from the virtual device's profiles (Frame_Work/serial_packets/profiles/), whose values the GUI
showed in TC-047..049; they have not been checked against frames of the real PLX3-N yet. Offsets are from the start of
the frame, values are little endian, the CRC is the XOR of the bytes before it (the last byte). Every frame starts
with 05 05 05 05, the length (frame size - 1) and the command; EXT_GPS_PARA has no time stamp.

SENS_PARA   00 50 A2 A3, 81 bytes   8 epoch, 12 microseconds (uint32); 16 device temperature, 20 / 24 / 28 angular rate
                                    X / Y / Z, 32 / 36 / 40 acceleration, 44 / 48 / 52 magnetic field, 56 / 60 / 64 roll /
                                    pitch / yaw rate, 68 pressure, 72 pressure sensor temperature, 76 barometric altitude
                                    (all float32)
GPS_PARA    00 38 A2 A4, 57 bytes   8 epoch, 12 microseconds, 16 GPS status (uint32: satellites bits 0-9, fix bit 10, fix
                                    type bits 11-14); 20 latitude, 28 longitude (float64); 36 altitude, 40 undulation,
                                    44 PDOP, 48 HDOP, 52 GDOP (float32)
PURE_INS    00 3C A2 A7, 61 bytes   8 epoch, 12 microseconds, 16 INS status, 20 hardware status (uint32); 24 roll, 28 pitch,
                                    32 heading (radians), 36 / 40 / 44 velocity, 48 / 52 / 56 position (float32)
EXT_GPS_PARA 00 30 A2 A8, 49 bytes  8 hAcc, 12 vAcc, 16 sAcc, 20 VDOP (float32); 24 / 32 / 40 GNSS VN / VE / VD (float64)
"""

import math
import struct

from Frame_Work_PLX3N.helpers import raw_data


def raw_packets(name, header):
    """The Raw Data View lines of a packet: ``header`` is its first 8 bytes."""
    return raw_data.PacketSet("binary", line_start="05 05 05 05", headers={name: header}, separator=" ", header_width=23)


SENS_PARA_RAW = raw_packets("SENS_PARA", "05 05 05 05 00 50 A2 A3")
GPS_PARA_RAW = raw_packets("GPS_PARA", "05 05 05 05 00 38 A2 A4")
PURE_INS_RAW = raw_packets("PURE_INS", "05 05 05 05 00 3C A2 A7")
EXT_GPS_PARA_RAW = raw_packets("EXT_GPS_PARA", "05 05 05 05 00 30 A2 A8")


def decode_sens_para(frame):
    epoch, micro = struct.unpack_from("<2I", frame, 8)
    (temperature, rate_x, rate_y, rate_z, acc_x, acc_y, acc_z, mag_x, mag_y, mag_z, roll_rate, pitch_rate, yaw_rate,
     pressure, pressure_temperature, baro_altitude) = struct.unpack_from("<16f", frame, 16)
    return {
        "epoch": epoch, "micro": micro, "temperature": temperature, "rate_x": rate_x, "rate_y": rate_y, "rate_z": rate_z,
        "acc_x": acc_x, "acc_y": acc_y, "acc_z": acc_z, "mag_x": mag_x, "mag_y": mag_y, "mag_z": mag_z,
        "roll_rate": roll_rate, "pitch_rate": pitch_rate, "yaw_rate": yaw_rate, "pressure": pressure,
        "pressure_temperature": pressure_temperature, "baro_altitude": baro_altitude,
    }  # fmt: skip


def decode_gps_para(frame):
    """``satellites``, ``fix`` come from the status; ``msl_altitude`` (altitude - undulation) is what the GNSS View shows."""
    epoch, micro, status = struct.unpack_from("<3I", frame, 8)
    latitude, longitude = struct.unpack_from("<2d", frame, 20)
    altitude, undulation, pdop, hdop, gdop = struct.unpack_from("<5f", frame, 36)
    return {
        "epoch": epoch, "micro": micro, "status": status, "satellites": status & 0x3FF, "fix": (status >> 10) & 1,
        "latitude": latitude, "longitude": longitude, "altitude": altitude, "undulation": undulation,
        "msl_altitude": altitude - undulation, "pdop": pdop, "hdop": hdop, "gdop": gdop,
    }  # fmt: skip


def decode_pure_ins(frame):
    """Angles in degrees, as the Pure Inertial Output View shows them."""
    epoch, micro, ins_status, hw_status = struct.unpack_from("<4I", frame, 8)
    roll, pitch, heading, vx, vy, vz, pos_x, pos_y, pos_z = struct.unpack_from("<9f", frame, 24)
    return {
        "epoch": epoch, "micro": micro, "ins_status": ins_status, "hw_status": hw_status,
        "roll": math.degrees(roll), "pitch": math.degrees(pitch), "heading": math.degrees(heading),
        "vx": vx, "vy": vy, "vz": vz, "pos_x": pos_x, "pos_y": pos_y, "pos_z": pos_z,
    }  # fmt: skip


def decode_ext_gps_para(frame):
    """No time stamp in this packet."""
    hpa, vpa, hva, vdop = struct.unpack_from("<4f", frame, 8)
    vn, ve, vd = struct.unpack_from("<3d", frame, 24)
    return {"hpa": hpa, "vpa": vpa, "hva": hva, "vdop": vdop, "vn": vn, "ve": ve, "vd": vd}
