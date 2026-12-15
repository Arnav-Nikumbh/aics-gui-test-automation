"""A fake device on a com0com pair: the simulator behind the far end of the pair (workbook Read me "Virtual port").

The pair COM10 <-> COM11 (SETUP_WINDOWS.md item 8): AICS opens APP_PORT (COM10, "COM10" in its port list); the test
holds DEVICE_PORT (COM11). ``VirtualDevice`` connects to the simulator on TARGET_PORT (start_simulator(port=
TARGET_PORT)) and forwards both ways, so the simulator answers AICS's identity read, settings reads and writes as it
does over TCP, while the test can change what reaches AICS and see what AICS sends:
  - ``transform(frame)`` (the test's function) gets each whole frame from the simulator and returns the bytes to send
    in its place (the frame unchanged, a rewritten frame, extra bytes before or after it, or b"" to drop it);
  - ``inject(data)`` sends extra bytes (NMEA sentences, garbage) between two frames;
  - ``sent`` keeps every chunk AICS sent with its arrival time, ``app_frames()`` splits them into frames.
com0com blocks a write while nobody has the other end open (and drops it on the write timeout; probed 2026-12-15), so
nothing is written while COM11's DSR is clear: DSR follows COM10's DTR, which an open port sets. The same holds the
other way: with COM11 closed, AICS's first identity read on COM10 never returns and the search hangs at "(1 of 6)"
(seen 2026-12-15; a real adapter without a device takes the bytes). So "nothing answers" is ``VirtualDevice(
target_port=None)``: COM11 held open, everything AICS sends read and kept, nothing answered. The pair does not care
about baud rates: AICS finds the device at the first one it tries.

Frames: 05 05 05 05, length (u16 big-endian, bytes before the check byte), id (u16 big-endian), payload, check byte =
XOR of every byte before it (binary_frames).
"""

import socket
import struct
import threading
import time
from dataclasses import dataclass, field

import serial

from Frame_Work_AICS2.helpers.binary_frames import HEADER
from Frame_Work_AICS2.helpers.connection import choose_port, connect, connected_text
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.log_files import split_frames
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.recorder import TARGET_PORT
from Frame_Work_AICS2.helpers.simulator import SIM_HOST, start_simulator, stop_simulator

APP_PORT = "COM10"  # the end AICS opens
DEVICE_PORT = "COM11"  # the end the fake device holds
DEVICE_BAUD = 57600  # any value: com0com passes bytes at any baud rate
WRITE_TIMEOUT = 0.2  # s: a write still blocked after this is dropped (nobody reading COM10)
READ_TIMEOUT = 0.02  # s: COM11 read poll
CONNECT_TIMEOUT = 10  # s: for the simulator's TCP port
CHUNK = 65536


def port_free(name):
    """(True, "") if another program can open ``name`` now (it is opened and closed again), else (False, error)."""
    try:
        serial.Serial(name, DEVICE_BAUD, timeout=0.1).close()
        return True, ""
    except serial.SerialException as error:
        return False, str(error)


def check_byte(data):
    value = 0
    for byte in data:
        value ^= byte
    return value


def build_frame(message, payload):
    """A whole frame: header, length, id, payload, check byte."""
    body = HEADER + struct.pack(">HH", 8 + len(payload), message) + bytes(payload)
    return body + bytes([check_byte(body)])


def with_field(frame, offset, fmt, value):
    """The frame with one little-endian field (struct format ``fmt``, at byte ``offset``) set and the check byte
    worked out again."""
    data = bytearray(frame)
    struct.pack_into(fmt, data, offset, value)
    data[-1] = check_byte(data[:-1])
    return bytes(data)


def frame_id(frame):
    return struct.unpack(">H", frame[6:8])[0]


def nmea_checksum(body):
    """XOR of the characters between "$" and "*" (NmeaChecksum.compute)."""
    return check_byte(body.lstrip("$").encode("ascii"))


def nmea_sentence(body, wrong=False):
    """``body`` ("$AOATT,...") with "*hh" in lower case, as the OCT3 firmware writes it (descriptor nmeaNotes); with
    ``wrong`` the checksum is changed so it no longer matches."""
    value = nmea_checksum(body) ^ (0x5A if wrong else 0)
    return f"{body}*{value:02x}"


WORD_SUFFIX, STATUS_PREFIX = "Status", "status."  # StatusDecoder.quantityOf: insStatus -> status.ins


def word_of(quantity):
    """The status word id of a quantity ("status.ins" -> "insStatus")."""
    return quantity[len(STATUS_PREFIX):] + WORD_SUFFIX


def status_fields(product):
    """{message id: [(frame offset, struct format, word id)]} of the status words in the product's streamed messages
    (binary_frames: insStatus / hwStatus u32 at 16 / 20, alignStatus u8 at 76 in NAV_PARA2, gpsStatus u32 at 16 in
    GPS_PARA on OCT3-NS7700T)."""
    from Frame_Work_AICS2.helpers.binary_frames import FORMATS, streamed_messages
    found = {}
    for message, definition in streamed_messages(product).items():
        for item in definition["fields"]:
            quantity = str(item.get("quantity", ""))
            if quantity.startswith(STATUS_PREFIX) and item.get("at") is not None:
                found.setdefault(message, []).append((int(item["at"]), FORMATS[item["type"]], word_of(quantity)))
    return found


class StatusRewriter:
    """A transform that writes ``words`` ({word id: int}, changeable at any time) into every frame carrying those
    status words, with the check byte worked out again; ``changes(word_id, set_bits, clear_bits)`` instead changes
    only some bits of the word the simulator sent. Frames without status words pass unchanged. ``extra(frame)``, if
    given, runs on the result (returns the bytes to send)."""

    def __init__(self, product, extra=None):
        self.fields = status_fields(product)
        self.words = {}  # word id -> whole value
        self.masks = {}  # word id -> (bits to set, bits to clear)
        self.extra = extra
        self.lock = threading.Lock()
        self.rewritten = 0

    def __call__(self, frame):
        message = frame_id(frame)
        with self.lock:
            for offset, fmt, word in self.fields.get(message, []):
                size = struct.calcsize(fmt)
                if offset + size > len(frame) - 1:
                    continue
                width_mask = (1 << (8 * size)) - 1
                if word in self.words:
                    frame = with_field(frame, offset, fmt, self.words[word] & width_mask)
                    self.rewritten += 1
                elif word in self.masks:
                    value = struct.unpack_from(fmt, frame, offset)[0]
                    set_bits, clear_bits = self.masks[word]
                    frame = with_field(frame, offset, fmt, ((value | set_bits) & ~clear_bits) & width_mask)
                    self.rewritten += 1
        return self.extra(frame) if self.extra else frame

    def set_words(self, words):
        with self.lock:
            self.words = dict(words)

    def change_bits(self, word, set_bits=0, clear_bits=0):
        with self.lock:
            self.masks[word] = (set_bits, clear_bits)


@dataclass
class VirtualRun:
    """A simulator on TARGET_PORT, the VirtualDevice in front of it, AICS v2 connected on APP_PORT."""

    simulator: object = None
    device: object = None
    running: object = None
    connect_seconds: float = None
    notes: list = field(default_factory=list)

    @property
    def window(self):
        return self.running.window

    def close(self):
        """Close AICS (kill), stop the device and the simulator; each even if another fails."""
        for step in (lambda: close_app(self.running), lambda: self.device and self.device.stop(),
                     lambda: stop_simulator(self.simulator)):
            try:
                step()
            except Exception as error:  # still stop the others
                self.notes.append(f"Closing: {type(error).__name__}: {error}")


def start_run(product, rate, transform=None, log=None):
    """Start the simulator for ``product`` at ``rate`` Hz on TARGET_PORT, the VirtualDevice with ``transform`` on
    DEVICE_PORT, AICS v2, choose APP_PORT and connect. Return the VirtualRun (call ``.close()`` in ``finally``, also
    when this raises: the run is passed in the exception's ``run`` attribute)."""
    run = VirtualRun()
    log = log if log is not None else []
    try:
        for name in (APP_PORT, DEVICE_PORT):
            free, problem = port_free(name)
            if not free:
                raise RuntimeError(f"{name} is in use or missing (com0com pair, SETUP_WINDOWS.md item 8): {problem}")
        run.simulator = start_simulator(product, rate=rate, port=TARGET_PORT)
        run.device = VirtualDevice(transform).start()
        run.running = launch_app()
        wait_for_start_screen(run.window, log)
        choose_port(run.window, APP_PORT)
        seconds, _ = connect(run.window, product, entry=APP_PORT)
        if seconds is None:
            raise RuntimeError(f"\"{connected_text(product)}\" not shown after pressing Connect on {APP_PORT}")
        run.connect_seconds = seconds
        log.append(f"Simulator for {product} at {rate} Hz on port {TARGET_PORT}, the fake device on {DEVICE_PORT} in "
                   f"front of it; AICS connected on {APP_PORT} in {seconds:.2f} s.")
        return run
    except Exception as error:
        error.run = run
        raise


class VirtualDevice:
    """The simulator on TARGET_PORT behind DEVICE_PORT; see the module text."""

    def __init__(self, transform=None, port=DEVICE_PORT, target_port=TARGET_PORT):
        self.transform = transform
        self.port_name = port
        self.target_port = target_port
        self.sent = []  # [(time.monotonic(), bytes)] from AICS
        self.forwarded = 0  # frames from the simulator handed to transform
        self.dropped_writes = 0  # writes dropped because nobody read COM10
        self.app_open_seen = False  # DSR was set at least once
        self._pending = []
        self._lock = threading.Lock()
        self._running = False
        self._serial = None
        self._socket = None
        self._threads = []

    def start(self):
        self._serial = serial.Serial(self.port_name, DEVICE_BAUD, timeout=READ_TIMEOUT, write_timeout=WRITE_TIMEOUT)
        if self.target_port is None:  # a silent device: reads (and keeps) what AICS sends, answers nothing
            self._running = True
            thread = threading.Thread(target=self._from_app, daemon=True)
            thread.start()
            self._threads.append(thread)
            return self
        deadline = time.monotonic() + CONNECT_TIMEOUT
        while True:
            try:
                self._socket = socket.create_connection((SIM_HOST, self.target_port), timeout=2)
                break
            except OSError:
                if time.monotonic() > deadline:
                    self._serial.close()
                    raise RuntimeError(f"no simulator on port {self.target_port}")
                time.sleep(0.3)
        self._socket.settimeout(0.2)
        self._running = True
        for target in (self._from_device, self._from_app):
            thread = threading.Thread(target=target, daemon=True)
            thread.start()
            self._threads.append(thread)
        return self

    def stop(self):
        self._running = False
        for thread in self._threads:
            thread.join(timeout=2)
        for closer in (self._socket, self._serial):
            try:
                if closer is not None:
                    closer.close()
            except OSError:
                pass

    def inject(self, data):
        """Send ``data`` to AICS before the next frame (only while AICS has the port open)."""
        with self._lock:
            self._pending.append(bytes(data))

    def app_open(self):
        """True while AICS has APP_PORT open (COM11's DSR)."""
        try:
            return bool(self._serial.dsr)
        except (serial.SerialException, OSError):
            return False

    def app_frames(self):
        """[(time of the chunk it ended in, frame)] of every whole frame AICS sent."""
        frames, buffer = [], b""
        for moment, chunk in list(self.sent):
            buffer += chunk
            found, _, left = split_frames(buffer)
            frames.extend((moment, frame) for frame in found)
            buffer = buffer[len(buffer) - left:] if left else b""
        return frames

    def _write(self, data):
        if not data:
            return
        if not self.app_open():
            return
        self.app_open_seen = True
        try:
            self._serial.write(data)
        except serial.SerialTimeoutException:
            self.dropped_writes += 1

    def _send_pending(self):
        with self._lock:
            pending, self._pending = self._pending, []
        for data in pending:
            self._write(data)

    def _from_device(self):
        buffer = b""
        while self._running:
            self._send_pending()
            try:
                chunk = self._socket.recv(CHUNK)
            except socket.timeout:
                continue
            except OSError:
                break
            if not chunk:
                break
            buffer += chunk
            while True:
                start = buffer.find(HEADER)
                if start < 0:
                    buffer = buffer[-3:]
                    break
                buffer = buffer[start:]
                if len(buffer) < 8:
                    break
                size = struct.unpack(">H", buffer[4:6])[0] + 1
                if len(buffer) < size:
                    break
                frame, buffer = buffer[:size], buffer[size:]
                self.forwarded += 1
                self._send_pending()
                self._write(self.transform(frame) if self.transform else frame)

    def _from_app(self):
        while self._running:
            try:
                chunk = self._serial.read(CHUNK)
            except (serial.SerialException, OSError):
                break
            if not chunk:
                continue
            self.sent.append((time.monotonic(), chunk))
            if self._socket is None:
                continue
            try:
                self._socket.sendall(chunk)
            except OSError:
                break
