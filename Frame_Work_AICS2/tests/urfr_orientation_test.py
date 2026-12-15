"""GEN-065: URFR (Orientation) - turn, Submit, Reset, Retrieve (simulator).

Setup: simulator for PRODUCT (OCT3-NS7700T) at 1 Hz; before AICS connects, the orientation STORED (the identity turned
+90° about Y, as AICS's Orientation would send it) is written to the simulator's URFR matrix (0x0063); AICS connects,
opens URFR (Orientation), which reads the stored orientation, and Raw Data, tiled.
The model is drawn in 3D, so the orientation shown is checked through what Submit sends: the simulator stores the
written matrix and answers with it (echo), and Raw Data lists that answer (a 0x0063 frame of 9 f32 values). The
expected matrices come from a Python copy of AICS's Orientation (turns applied after the turns before them, v1.3's
axis rule in toDevice), in helpers/urfr.py (shared with OCT-029).
Steps (Submit clicked with the mouse: it asks with showAndWait; the other buttons by UIA Invoke):
  1. the window's texts and buttons;
  2. "+90° about X", Submit, No; then Submit, Yes;
  3. "+90° about Y", Reset, Submit, Yes;
  4. "-90° about Z", Retrieve, Submit, Yes;
  5. close AICS and read the simulator's stored matrix.
Expected (workbook GEN-065; OrientationPanel, AICS-HLR-ORI-001..004):
  - 1: the hint "How the unit is mounted in the vehicle, in 90° steps.", VEHICLE AXES ("X  vehicle forward",
    "Y  vehicle right", "Z  vehicle down"), TURN THE MODEL with the three turn buttons and its hint, Reset /
    Retrieve / Submit;
  - 2: the question has the header "INS URFR orientation" (the setting's name), "Are you sure, you want to save
    orientation?", Yes and No; No sends nothing; Yes shows "Orientation saved. Restart the device. Calibrate the
    magnetometer with the updated orientation." and sends STORED turned +90° about X (so the orientation read when
    the window opened was the start);
  - 3: Reset goes back to the orientation last saved: the matrix sent is the one of step 2;
  - 4: Retrieve reads the stored matrix (its reply in Raw Data) and shows it: the matrix sent is again the one of
    step 2, not turned about Z; the message is empty after Retrieve;
  - 5: the simulator holds the matrix of step 2.
Side effects: the simulator's URFR matrix is changed; the simulator is stopped.
"""

import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers import raw_data
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.device_link import read_property, write_property
from Frame_Work_AICS2.helpers.launch_app import close_app
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import wait_until
from Frame_Work_AICS2.helpers.urfr import (
    AFTER_SUBMIT, BUTTONS, CONFIRM, ECHO_TIMEOUT, HINT, IDENTITY, IDLE_TIMEOUT, LEGEND, SETTING_NAME, TURN_HINT, TURN_X,
    TURN_Y, TURN_Z, URFR_ID, VIEW, Urfr, matrix_payload, matrix_text, payload_matrix, to_device, turned,
)
from Frame_Work_AICS2.helpers.view_vs_raw import open_tiled

PRODUCT = "OCT3-NS7700T"
QUIET = 2  # s: watched after No for a 0x0063 frame that must not come

STORED = to_device(turned(IDENTITY, TURN_Y))
AFTER_X = to_device(turned(turned(IDENTITY, TURN_Y), TURN_X))


def write_stored(run, log):
    reply = write_property(URFR_ID, matrix_payload(STORED))
    log.append(f"Setup: {matrix_text(STORED)} (the identity turned {TURN_Y}) written to the simulator's URFR matrix; "
               f"its answer {matrix_text(payload_matrix(reply))}.")


def main():
    row = Row(
        "GEN-065",
        "URFR orientation: turn, Submit, Retrieve",
        "Submit asks \"Are you sure, you want to save orientation?\"; Yes shows \"Orientation saved. Restart the "
        "device. Calibrate the magnetometer with the updated orientation.\" and sends the turned orientation; Reset "
        "and Retrieve go back to the saved orientation.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log, view=VIEW, prepare=write_stored)
            if not open_tiled(run.window, [VIEW, raw_data.RAW_DATA], log):
                raise RuntimeError(f"{VIEW} and Raw Data are not both open side by side")
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or the views did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        urfr = Urfr(run)
        idle = wait_until(urfr.idle, IDLE_TIMEOUT)
        texts = [item.name for item in cv.once(urfr.items()) if item.kind == "Text" and item.name]
        buttons = [item.name for item in urfr.items() if item.kind == "Button"]
        message, enabled = urfr.state()
        log.append(f"1. URFR idle: {bool(idle)}; message \"{message}\"; buttons {buttons}; texts {texts}.")

        # 2. +90 X, Submit: No, then Yes
        urfr.press(TURN_X)
        urfr.clear()
        asked = urfr.ask()
        question_texts, question_buttons = (asked[1], asked[2]) if asked else ([], [])
        closed = urfr.answer(asked, "No") if asked else False
        time.sleep(QUIET)
        after_no = urfr.replies()
        message_after_no = urfr.state()[0]
        log.append(f"2. {TURN_X}, Submit: question texts {question_texts}, buttons {question_buttons}; No: closed "
                   f"{closed}; 0x0063 frames in the next {QUIET} s {len(after_no)}; message \"{message_after_no}\".")
        sent_2, message_2, _ = urfr.submit_yes(log, "   then")

        # 3. +90 Y, Reset, Submit Yes
        urfr.press(TURN_Y)
        urfr.press("Reset")
        sent_3, message_3, _ = urfr.submit_yes(log, f"3. {TURN_Y}, Reset")

        # 4. -90 Z, Retrieve, Submit Yes
        urfr.press(TURN_Z)
        urfr.clear()
        urfr.press("Retrieve")
        read_back = wait_until(lambda: urfr.replies(), ECHO_TIMEOUT)
        wait_until(urfr.idle, IDLE_TIMEOUT)
        message_retrieve = urfr.state()[0]
        log.append(f"4. {TURN_Z}, Retrieve: the device's answer {matrix_text(read_back[-1] if read_back else None)}; "
                   f"message \"{message_retrieve}\".")
        sent_4, message_4, _ = urfr.submit_yes(log, "   then")

        # 5. Stored after AICS closed
        close_app(run.running)
        run.running = None
        stored = payload_matrix(read_property(URFR_ID))
        log.append(f"5. AICS closed: the simulator holds {matrix_text(stored)}. Expected after step 2: "
                   f"{matrix_text(AFTER_X)} (stored before connecting: {matrix_text(STORED)}).")

        checks = {
            "the window shows its hint, VEHICLE AXES with X / Y / Z, TURN THE MODEL with three turn buttons and its "
            "hint, and Reset / Retrieve / Submit": (
                bool(idle) and all(text in texts for text in (HINT, TURN_HINT, "TURN THE MODEL") + LEGEND)
                and all(name in buttons for name in (TURN_X, TURN_Y, TURN_Z) + BUTTONS)),
            f"Submit asks: header \"{SETTING_NAME}\", \"{CONFIRM}\", buttons Yes and No": (
                SETTING_NAME in question_texts and CONFIRM in question_texts
                and sorted(question_buttons) == ["No", "Yes"]),
            "No closes the question and sends nothing (no 0x0063 frame, no message)": (
                closed and not after_no and message_after_no == ""),
            f"Yes shows \"{AFTER_SUBMIT}\"": message_2 == AFTER_SUBMIT,
            f"Yes sends the orientation read when the window opened, turned {TURN_X}: {matrix_text(AFTER_X)}": (
                sent_2 == AFTER_X),
            f"Reset goes back to the orientation last saved ({TURN_Y} undone): Submit sends {matrix_text(AFTER_X)}": (
                sent_3 == AFTER_X and message_3 == AFTER_SUBMIT),
            f"Retrieve reads the stored orientation and shows it ({TURN_Z} undone, message empty): Submit sends "
            f"{matrix_text(AFTER_X)}": (
                bool(read_back) and read_back[-1] == AFTER_X and message_retrieve == "" and sent_4 == AFTER_X
                and message_4 == AFTER_SUBMIT),
            f"the simulator holds {matrix_text(AFTER_X)} after AICS closed": stored == AFTER_X,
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
