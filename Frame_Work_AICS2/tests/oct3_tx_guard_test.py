"""OCT-005: the transmit guard blocks the maintenance code 45851 (OCT3-NS7700T, simulator).

Setup: simulator for OCT3-NS7700T at 1 Hz (it "freezes", stops answering and streaming, if the IO console code
45851 arrives, as the device does); AICS connects and opens Configuration, Lever arm tab; the stored GNSS lever arm
is read from the simulator first.
Steps:
  1. type GNSS offset X / Y / Z = X_BYTES / Y_BYTES / Z_BYTES as decimals (float32 values whose little-endian bytes put
     the ASCII text "45851" across Y and Z of the write frame; the test builds the frame itself and logs it); Save;
  2. Retrieve the tab (the device must still answer);
  3. change one byte of Z (the text becomes "45852") and Save again (the control: the same tiny values do save);
  4. close AICS and read the simulator's stored GNSS lever arm; start AICS again, connect and open Raw Data.
Expected (workbook OCT-005; TxGuard, CommandChannel.send, SettingsTab.markResult / saveSummary; the descriptor's
guards.forbiddenTx ["45851"]):
  - step 1: "Saved 0 of 1 settings; 1 not saved (see the red marks)" and exactly one mark, a cross with the tooltip
    "Command refused: it would contain the device maintenance code "45851"" (nothing was sent);
  - step 2: "Read 2 settings" with the stored GNSS lever arm shown (the device got no console code);
  - step 3: "Saved 1 of 1 settings" with one tick;
  - step 4: the simulator stores exactly the control's 12 bytes, and Raw Data's frame count rises (output still
    flowing).
The typed decimals are the exact float32 values (Python repr of the value, written without exponent), so the frame
holds exactly the planned bytes.
Side effects: the simulator's GNSS lever arm changes (X 1.5, Y about 6.7e-7, Z about 0.69 m); it is stopped at the end.
"""

import struct
import sys
import traceback
from decimal import Decimal
from functools import reduce
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_model as cm
from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect
from Frame_Work_AICS2.helpers.launch_app import launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.raw_data import RAW_DATA, frames_rising
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.views import open_view

PRODUCT = "OCT3-NS7700T"
TAB = "Lever arm settings"
KEY = "la.gnss"
CODE = b"45851"
X_BYTES = bytes([0x00, 0x00, 0xC0, 0x3F])  # 1.5
Y_BYTES = bytes([0x00, 0x00, 0x34, 0x35])  # "45" in its two high bytes
Z_BYTES = bytes([0x38, 0x35, 0x31, 0x3F])  # "851" in its three low bytes
Z_CONTROL = bytes([0x38, 0x35, 0x32, 0x3F])  # "852": the frame holds "45852"
REFUSED = f"Command refused: it would contain the device maintenance code \"{CODE.decode()}\""
REFUSED_SAVE = "Saved 0 of 1 settings; 1 not saved (see the red marks)"
SAVED = "Saved 1 of 1 settings"


def typed(four_bytes):
    """The exact float32 value of four little-endian bytes as a decimal text without exponent."""
    value = struct.unpack("<f", four_bytes)[0]
    return format(Decimal(repr(value)), "f")


def seconds_text(seconds):
    return "no end within the time limit" if seconds is None else f"{seconds:.2f} s"


def write_frame(property_id, payload):
    """The frame AICS sends for a write: 05 05 05 05, length (frame size - 1, big-endian), id, payload, XOR byte."""
    body = b"\x05\x05\x05\x05" + struct.pack(">H", 4 + 2 + 2 + len(payload)) + struct.pack(">H", property_id) + payload
    return body + bytes([reduce(lambda a, b: a ^ b, body, 0)])


def main():
    row = Row(
        "OCT-005",
        "Transmit guard blocks the maintenance code 45851",
        "Nothing is sent: the setting gets a red cross \"Command refused: it would contain the device maintenance "
        "code \"45851\"\", the summary says \"Saved 0 of 1 settings; 1 not saved (see the red marks)\"; the device "
        "keeps answering and Raw Data keeps receiving frames.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        prop = cm.property_by_key(run.product, KEY)
        guard = run.product.get("guards", {}).get("forbiddenTx", [])
        tab = next(tab for tab in cm.tabs(run.product, run.software) if tab.name == TAB)
        before = run.payloads.get(KEY)
        planned = write_frame(prop.id, X_BYTES + Y_BYTES + Z_BYTES)
        control = write_frame(prop.id, X_BYTES + Y_BYTES + Z_CONTROL)
        texts = [typed(X_BYTES), typed(Y_BYTES), typed(Z_BYTES)]
        log.append(f"Descriptor guard {guard}. {prop.name} stored before: {before.hex(' ').upper() if before else None}"
                   f" (shown {run.values.get(KEY)}).\nTyped X / Y / Z: {texts}; the write frame would be "
                   f"{planned.hex(' ').upper()} (\"{CODE.decode()}\" at byte {planned.find(CODE)}).")

        # 1. Save with the code in the frame
        read_text, _ = run.config.select_tab(TAB)
        inputs, _ = cv.control_inputs(run.config.items(), run.product, tab, run.software, KEY)
        edits = [item for item in inputs or [] if item.kind == "Edit"]
        if len(edits) != 3:
            raise RuntimeError(f"{len(edits)} boxes found for {prop.name}, not 3")
        for edit, text in zip(edits, texts):
            cv.set_text(edit, text)
        refused_text, refused_seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
        refused_marks = run.config.marks()
        log.append(f"1. Save: \"{refused_text}\" after {seconds_text(refused_seconds)}; marks "
                   f"{cv.mark_summary(refused_marks)}.")

        # 2. Retrieve: the device still answers
        retrieve_text, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP)
        items = run.config.items()
        inputs, _ = cv.control_inputs(items, run.product, tab, run.software, KEY)
        shown = [item.value for item in inputs or [] if item.kind == "Edit"]
        expected_shown = [cm.text_of(prop.fields[0], value) for value in run.values.get(KEY, {}).get("xyz", [])] \
            if isinstance(run.values.get(KEY), dict) else None
        log.append(f"2. Retrieve: \"{retrieve_text}\"; {prop.name} shows {shown} (expected {expected_shown}).")

        # 3. The control: one byte different, saves
        for edit, text in zip(edits, [typed(X_BYTES), typed(Y_BYTES), typed(Z_CONTROL)]):
            cv.set_text(edit, text)
        control_text, control_seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
        control_marks = run.config.marks()
        log.append(f"3. Control (frame {control.hex(' ').upper()}, \"45852\"): Save \"{control_text}\" after "
                   f"{seconds_text(control_seconds)}; marks {cv.mark_summary(control_marks)}.")

        # 4. Stored bytes; output still flowing
        stored = run.stored_now().get(KEY)
        log.append(f"4. Stored after closing AICS: {stored.hex(' ').upper() if stored else None} (expected "
                   f"{(X_BYTES + Y_BYTES + Z_CONTROL).hex(' ').upper()}).")
        run.running = launch_app()
        run.window = run.running.window
        wait_for_start_screen(run.window, log)
        seconds, _ = connect(run.window, PRODUCT)
        first = higher = None
        if seconds is not None and open_view(run.window, RAW_DATA) is not None:
            first, higher = frames_rising(run.window)
        log.append(f"AICS started again: connected after {seconds_text(seconds)}; Raw Data frame count {first} then "
                   f"{higher}.")

        checks = {
            f"setup: the descriptor guards \"{CODE.decode()}\" and the typed values put it into the write frame": (
                CODE.decode() in guard and CODE in planned and CODE not in control),
            f"Save shows \"{REFUSED_SAVE}\"": refused_text == REFUSED_SAVE,
            f"exactly one mark, a cross \"{REFUSED}\"": (
                len(refused_marks) == 1 and not refused_marks[0].tick and refused_marks[0].help == REFUSED),
            "Retrieve afterwards: \"Read 2 settings\" with the stored GNSS lever arm (the device got no code)": (
                retrieve_text == cm.read_message(2) and (expected_shown is None or shown == expected_shown)),
            f"the control with \"45852\" saves: \"{SAVED}\" and one tick": (
                control_text == SAVED and len(control_marks) == 1 and control_marks[0].tick),
            "the simulator stores exactly the control's bytes": stored == X_BYTES + Y_BYTES + Z_CONTROL,
            "Raw Data's frame count rises afterwards (the device keeps streaming)": (
                first is not None and higher is not None),
        }
        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if not passed:
            row.remarks = "Failed: " + "; ".join(name for name, ok in checks.items() if not ok)
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        row.fail("Test did not complete.", "\n\n".join(log + [fatal_error, traceback.format_exc()]))
    finally:
        try:
            write_rows({row.test_case_id: row}, fatal_error)
        finally:
            if run is not None:
                run.close()
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
