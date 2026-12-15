"""A recorder between AICS v2 and the simulator: what the app sends, frame by frame (workbook Read me "Recorder").

The simulator listens on another TCP port (start_simulator(port=TARGET_PORT)); the Recorder listens on the port AICS
connects to (127.0.0.1:47001, "Device simulator (127.0.0.1:47001)" in the port list) and, for each client, opens its
own connection to the simulator and forwards bytes both ways, keeping every byte the client sent. The simulator serves
one client at a time, so each client gets a session of its own: device_link's direct reads are short sessions that
end at once; AICS's connection stays open while it is connected.

Frames: 05 05 05 05, length (u16 big-endian, bytes before the check byte), id (u16 big-endian), payload, XOR check
byte (FrameCodec, log_files.split_frames). A read is the id READ_COMMAND (0x00A1) with the property id read as its
payload (u16 big-endian); any other frame from the app writes the property (or runs the command) with its id.
"""

import socket
import struct
import threading
import time
from dataclasses import dataclass, field

from Frame_Work_AICS2.helpers.device_link import READ_COMMAND
from Frame_Work_AICS2.helpers.log_files import split_frames
from Frame_Work_AICS2.helpers.simulator import SIM_HOST, SIM_PORT

TARGET_PORT = 47002  # the simulator's port while the recorder sits on SIM_PORT
CHUNK = 65536


@dataclass
class Session:
    opened: float  # time.monotonic()
    sent: bytearray = field(default_factory=bytearray)  # every byte the client sent
    received: int = 0  # bytes the simulator sent back
    closed: float = None

    def frames(self):
        """The whole frames the client sent (log_files.split_frames), oldest first."""
        return split_frames(bytes(self.sent))[0]


def frame_id(frame):
    return struct.unpack(">H", frame[6:8])[0]


def read_target(frame):
    """The property id a read frame asks for, or None for a write."""
    if frame_id(frame) != READ_COMMAND or len(frame) < 11:
        return None
    return struct.unpack(">H", frame[8:10])[0]


class Recorder:
    """Listen on ``listen_port``, forward each client to ``target_port`` and record what it sends (``start`` /
    ``stop``)."""

    def __init__(self, listen_port=SIM_PORT, target_port=TARGET_PORT):
        self.listen_port, self.target_port = listen_port, target_port
        self.sessions = []
        self._server, self._sockets, self._running = None, [], False
        self._lock = threading.Lock()

    def start(self):
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.bind((SIM_HOST, self.listen_port))
        self._server.listen(4)
        self._running = True
        threading.Thread(target=self._accept, daemon=True).start()

    def stop(self):
        self._running = False
        for sock in [self._server] + self._sockets:
            try:
                sock.close()
            except OSError:
                pass

    def open_sessions(self):
        with self._lock:
            return [session for session in self.sessions if session.closed is None]

    def _accept(self):
        while self._running:
            try:
                client, _ = self._server.accept()
            except OSError:
                return
            try:
                upstream = socket.create_connection((SIM_HOST, self.target_port), timeout=5)
                upstream.settimeout(None)
            except OSError:
                client.close()
                continue
            session = Session(time.monotonic())
            with self._lock:
                self.sessions.append(session)
                self._sockets += [client, upstream]
            threading.Thread(target=self._pump, args=(client, upstream, session, True), daemon=True).start()
            threading.Thread(target=self._pump, args=(upstream, client, session, False), daemon=True).start()

    def _pump(self, source, sink, session, from_client):
        try:
            while True:
                data = source.recv(CHUNK)
                if not data:
                    break
                if from_client:
                    session.sent += data
                else:
                    session.received += len(data)
                sink.sendall(data)
        except OSError:
            pass
        finally:
            if from_client and session.closed is None:
                session.closed = time.monotonic()
            for sock in (source, sink):
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
