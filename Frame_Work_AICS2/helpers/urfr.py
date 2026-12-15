"""URFR (Orientation) window: turns, Submit / Reset / Retrieve, and the 0x0063 matrices (GEN-065, OCT-029).

The model is drawn in 3D, so the orientation shown is checked through what Submit sends: the simulator stores the
written matrix and answers with it (echo), and Raw Data lists that answer (a 0x0063 frame of 9 f32 values). The
expected matrices come from a Python copy of AICS's Orientation (turns applied after the turns before them, v1.3's axis
rule in toDevice). Submit asks with showAndWait, so it is clicked with the mouse; the other buttons by UIA Invoke.
The 3D model is the descriptor's capabilities.urfr.params.model, loaded from "<model>.mesh" in the application
(MeshModel); while loading the message reads "Loading the 3D model...", on failure "3D model not shown: ...".
"""

import struct
import time

from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers import raw_data
from Frame_Work_AICS2.helpers import tool_view as tv
from Frame_Work_AICS2.helpers.app_exit import press_in_dialog
from Frame_Work_AICS2.helpers.binary_frames import message_id, parse_line
from Frame_Work_AICS2.helpers.dialogs import DIALOG_CLOSE_TIMEOUT, DIALOG_OPEN_TIMEOUT
from Frame_Work_AICS2.helpers.ui_find import wait_until

VIEW = "URFR (Orientation)"
URFR_ID = 0x0063  # urfr.matrix: 9 x f32, row-major
SETTING_NAME = "INS URFR orientation"  # the question's header (the descriptor's name of 0x0063)
CONFIRM = "Are you sure, you want to save orientation?"
AFTER_SUBMIT = ("Orientation saved. Restart the device. Calibrate the magnetometer with the updated orientation.")
HINT = "How the unit is mounted in the vehicle, in 90° steps."
TURN_HINT = "Turn until the model sits as in the vehicle, then Submit."
LEGEND = ("VEHICLE AXES", "X  vehicle forward", "Y  vehicle right", "Z  vehicle down")
TURN_X, TURN_Y, TURN_Z = "+90° about X", "+90° about Y", "-90° about Z"
BUTTONS = ("Reset", "Retrieve", "Submit")
MODEL_FAILED = "3D model not shown: "  # OrientationPanel.runLoad
IDLE_TIMEOUT = 10  # s: the window's read of the stored orientation (and loading the 3D model)
ECHO_TIMEOUT = 5  # s: from Yes (or Retrieve) to the 0x0063 frame in Raw Data

# Orientation.java (view axes x right, y down, z into the screen)
X, Y, Z = 0, 1, 2
TURNS = {TURN_X: ((1, 0, 0), (0, 0, -1), (0, 1, 0)), TURN_Y: ((0, 0, 1), (0, 1, 0), (-1, 0, 0)),
         TURN_Z: ((0, 1, 0), (-1, 0, 0), (0, 0, 1))}
IDENTITY = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


def turned(view, name):
    turn = TURNS[name]
    return tuple(tuple(sum(view[r][k] * turn[k][c] for k in range(3)) for c in range(3)) for r in range(3))


def to_device(h):
    return tuple(value + 0.0 for value in
                 (h[X][X], -h[X][Z], h[X][Y], -h[Z][X], h[Z][Z], -h[Z][Y], h[Y][X], -h[Y][Z], h[Y][Y]))


def matrix_payload(device):
    return struct.pack("<9f", *device)


def payload_matrix(payload):
    if payload is None or len(payload) != 36:
        return None
    return tuple(round(value, 6) + 0.0 for value in struct.unpack("<9f", payload))


def matrix_text(device):
    return "None" if device is None else "[" + " ".join(f"{value:g}" for value in device) + "]"


class Urfr:
    """The open URFR window, with Raw Data open (for the 0x0063 answers)."""

    def __init__(self, run):
        self.run = run
        self.lines = raw_data.list_element(run.window)

    def items(self):
        return tv.view_items(self.run.window, VIEW)

    def state(self):
        """(message, {button: enabled})."""
        items = self.items()
        reset = tv.button_named(items, "Reset")
        return tv.action_message(items, reset), {name: tv.button_named(items, name).enabled for name in BUTTONS}

    def idle(self):
        message, enabled = self.state()
        return all(enabled.values()) and not message.startswith(("Reading", "Saving", "Loading"))

    def press(self, name):
        tv.button_named(self.items(), name).wrapper().invoke()
        time.sleep(cv.SETTLE)

    def replies(self):
        """The 0x0063 frames Raw Data lists, as matrices."""
        found = []
        for line in raw_data.list_lines(self.lines):
            frame = parse_line(line)
            if frame is not None and len(frame) > 8 and message_id(frame) == URFR_ID:
                found.append(payload_matrix(frame[8:-1]))
        return found

    def clear(self):
        raw_data.clear_lines(self.run.window)
        time.sleep(cv.SETTLE)

    def ask(self):
        tv.click(self.run.window, tv.button_named(self.items(), "Submit"))
        return wait_until(lambda: tv.question_with(self.run.window, self.run.running.process_id, CONFIRM),
                          DIALOG_OPEN_TIMEOUT)

    def answer(self, asked, name):
        press_in_dialog(asked[0], name)
        return bool(wait_until(
            lambda: tv.question_with(self.run.window, self.run.running.process_id, CONFIRM) is None,
            DIALOG_CLOSE_TIMEOUT))

    def submit_yes(self, log, step):
        """Clear Raw Data, Submit, Yes; return (matrix of the echo or None, message after, seconds)."""
        self.clear()
        asked = self.ask()
        if not asked:
            log.append(f"{step}: no question after Submit.")
            return None, self.state()[0], None
        start = time.monotonic()
        self.answer(asked, "Yes")
        closed = time.monotonic() - start  # includes the reads of the dialog (UIA snapshots)
        echoes = wait_until(lambda: self.replies(), ECHO_TIMEOUT)
        seconds = time.monotonic() - start if echoes else None
        wait_until(self.idle, IDLE_TIMEOUT)
        message = self.state()[0]
        sent = echoes[-1] if echoes else None
        log.append(f"{step}: Submit, Yes (question seen closed {closed:.2f} s after Yes): echo {matrix_text(sent)}"
                   + (f" seen {seconds:.2f} s after Yes" if seconds is not None else " not seen")
                   + f" ({len(echoes) if echoes else 0} 0x0063 frames); message \"{message}\".")
        return sent, message, seconds

    def retrieve(self):
        """Clear Raw Data, Retrieve; return (the device's answer as a matrix or None, message after)."""
        self.clear()
        self.press("Retrieve")
        read_back = wait_until(lambda: self.replies(), ECHO_TIMEOUT)
        wait_until(self.idle, IDLE_TIMEOUT)
        return (read_back[-1] if read_back else None), self.state()[0]
