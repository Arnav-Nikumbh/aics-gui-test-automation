"""GEN-067: Harmonisation - device error status, refused references, Clear, apply, Retrieve (simulator).

Setup: simulator for PRODUCT (PLX3-N, software 1.1: Harmonisation from 1.1) at 1 Hz; before AICS connects, a
reference out of the device's range (roll OUT_OF_RANGE_ROLL) is written to the simulator's harmonisation (0x1163,
command 2), which answers status Cleared with error 6 and keeps that error until the next command
(CalibrationBehaviour). AICS connects and opens Harmonisation, which reads the status.
AICS checks a reference against its descriptor range and against the INS attitude (at most 45 deg apart) before it
sends anything, and the simulator's range is the descriptor's, so a reference out of range never reaches the device
from AICS: the device's error status is checked through the setup write instead.
Steps (Clear clicked with the mouse: it asks with showAndWait; Harmonize and Retrieve by UIA Invoke):
  1. the window: status and the live INS roll / pitch;
  2. Harmonize with an empty roll, roll 180.5, pitch 90.5, and a roll 60 deg from the INS roll;
  3. Clear, No; Clear, Yes;
  4. Harmonize with the INS roll and pitch shown (in range);
  5. Retrieve; close AICS and read the simulator's status.
Expected (workbook GEN-067; HarmonisationView, AICS-HLR-HAR-001..006):
  - 1: status "Failed: Reference out of range" (the error label of the device's answer); the INS (live) roll and
    pitch shown as "<n.nn> deg"; the hint "Align the INS with the vehicle.";
  - 2: "Reference roll: enter a value", "Reference roll must be between -180 and 180 deg", "Reference pitch must be
    between -90 and 90 deg", "The reference differs from the INS attitude by more than 45 deg."; the status unchanged
    each time (nothing sent);
  - 3: the question "Clear harmonization" / "Are you sure, you want to clear the harmonization?" with Yes and No; No
    changes nothing; Yes shows status "Cleared" and "Cleared. Restart the device before a new harmonization can be
    applied.";
  - 4: status "Done - restart to apply" (the workbook's "Done (restart to apply)"; descriptor label) and "Restart the
    device. Click on Retrieve to get the current harmonization status.";
  - 5: Retrieve shows "Done - restart to apply" and an empty message; the simulator holds status 3, error 0.
Side effects: the simulator's harmonisation status is changed; the simulator is stopped.
"""

import re
import struct
import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_model as cm
from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers import tool_view as tv
from Frame_Work_AICS2.helpers.app_exit import press_in_dialog
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.device_link import read_property, write_property
from Frame_Work_AICS2.helpers.dialogs import DIALOG_CLOSE_TIMEOUT, DIALOG_OPEN_TIMEOUT
from Frame_Work_AICS2.helpers.launch_app import close_app
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import wait_until

PRODUCT = "PLX3-N"
VIEW = "Harmonisation"
HARMONISATION_ID = 0x1163
OUT_OF_RANGE_ROLL = 200.0  # deg: the simulator refuses |roll| > 180 with error 6
HINT = "Align the INS with the vehicle."
BUTTONS = ("Retrieve", "Clear", "Harmonize")
CLEAR_HEADER = "Clear harmonization"
CLEAR_QUESTION = "Are you sure, you want to clear the harmonization?"
CLEARED_MESSAGE = "Cleared. Restart the device before a new harmonization can be applied."
DONE_MESSAGE = "Restart the device. Click on Retrieve to get the current harmonization status."
TOO_FAR = "The reference differs from the INS attitude by more than 45 deg."
TOO_FAR_DEG = 60  # deg added to the INS roll for the 45-degree check
LIVE = re.compile(r"^(-?\d+\.\d\d) deg$")
IDLE_TIMEOUT = 8  # s: the window's status read, and a send's answer (the descriptor allows 5 s)
LIVE_TIMEOUT = 3  # s: the INS roll / pitch shown (NAV_PARA1 at 1 Hz)


def write_out_of_range(run, log):
    reply = write_property(HARMONISATION_ID, bytes([2]) + struct.pack("<ff", OUT_OF_RANGE_ROLL, 0.0))
    log.append(f"Setup: command 2 with roll {OUT_OF_RANGE_ROLL:g} and pitch 0 written to the simulator's "
               f"harmonisation; its answer {reply.hex(' ').upper() if reply else None} (status, error).")


class Harmonisation:
    def __init__(self, run):
        self.run = run

    def items(self):
        return tv.view_items(self.run.window, VIEW)

    def read(self):
        """{"status", "message", "roll", "pitch", "enabled", "edits", "texts"}."""
        items = self.items()
        return {
            "status": tv.text_after(items, "Status"),
            "message": tv.action_message(items, tv.button_named(items, "Retrieve")),
            "roll": tv.text_after(items, "INS (live)", 1), "pitch": tv.text_after(items, "INS (live)", 2),
            "enabled": all(tv.button_named(items, name).enabled for name in BUTTONS),
            "edits": [item for item in items if item.kind == "Edit"],
            "texts": [item.name for item in cv.once(items) if item.kind == "Text" and item.name],
        }

    def idle(self):
        state = self.read()
        return state["enabled"] and not state["message"].endswith("...") and state

    def live(self):
        state = self.read()
        return LIVE.match(state["roll"] or "") and LIVE.match(state["pitch"] or "") and state

    def type_reference(self, roll, pitch):
        edits = self.read()["edits"]
        cv.set_text(edits[0], roll)
        cv.set_text(edits[1], pitch)

    def harmonize(self, roll, pitch):
        """Type the reference, press Harmonize, wait until idle; return the state."""
        self.type_reference(roll, pitch)
        tv.button_named(self.items(), "Harmonize").wrapper().invoke()
        time.sleep(cv.SETTLE)
        return wait_until(self.idle, IDLE_TIMEOUT) or self.read()

    def ask_clear(self):
        tv.click(self.run.window, tv.button_named(self.items(), "Clear"))
        return wait_until(lambda: tv.question_with(self.run.window, self.run.running.process_id, CLEAR_QUESTION),
                          DIALOG_OPEN_TIMEOUT)

    def answer(self, asked, name):
        press_in_dialog(asked[0], name)
        closed = bool(wait_until(
            lambda: tv.question_with(self.run.window, self.run.running.process_id, CLEAR_QUESTION) is None,
            DIALOG_CLOSE_TIMEOUT))
        time.sleep(cv.SETTLE)
        return closed, (wait_until(self.idle, IDLE_TIMEOUT) or self.read())


def wrapped(angle):
    return (angle + 180) % 360 - 180


def main():
    row = Row(
        "GEN-067",
        "Harmonisation: clear and apply",
        "The device's error is shown as a failed status; references out of range or more than 45 deg from the INS "
        "are refused; Clear (confirmed) gives \"Cleared\"; a reference in range gives \"Done - restart to apply\".",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log, view=VIEW, prepare=write_out_of_range)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or the view did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        prop = cm.property_by_key(run.product, "harmonisation")
        fields = {item.name: item for item in cm.shown_fields(prop)}
        roll_field, pitch_field = fields["refRoll"], fields["refPitch"]
        error_label = next(option["label"] for field in prop.node["replyFields"] if field["name"] == "error"
                           for option in field["enum"] if option["value"] == 6)
        status_labels = {option["value"]: option["label"] for field in prop.node["replyFields"]
                         if field["name"] == "status" for option in field["enum"]}
        failed_status = f"Failed: {error_label}"
        harmonisation = Harmonisation(run)

        # 1. The window
        first = wait_until(harmonisation.idle, IDLE_TIMEOUT) or harmonisation.read()
        live = wait_until(harmonisation.live, LIVE_TIMEOUT) or harmonisation.read()
        tooltips = [edit.help for edit in first["edits"]]
        log.append(f"1. Window: status \"{first['status']}\", message \"{first['message']}\", INS (live) "
                   f"{live['roll']} / {live['pitch']}, inputs {len(first['edits'])} with tooltips {tooltips}; texts "
                   f"{first['texts']}.")

        # 2. Refused references
        roll_now = float(LIVE.match(live["roll"]).group(1)) if LIVE.match(live["roll"] or "") else 0.0
        pitch_now = float(LIVE.match(live["pitch"]).group(1)) if LIVE.match(live["pitch"] or "") else 0.0
        refused = [
            ("", "0", cm.empty_message(roll_field)),
            ("180.5", "0", cm.out_of_range_message(roll_field)),
            ("0", "90.5", cm.out_of_range_message(pitch_field)),
            (f"{wrapped(roll_now + TOO_FAR_DEG):.2f}", f"{pitch_now:.2f}", TOO_FAR),
        ]
        refusals = []
        for roll, pitch, expected in refused:
            state = harmonisation.harmonize(roll, pitch)
            refusals.append((expected, state["message"], state["status"]))
            log.append(f"2. Harmonize with roll \"{roll}\", pitch \"{pitch}\": message \"{state['message']}\" "
                       f"(expected \"{expected}\"); status \"{state['status']}\".")

        # 3. Clear: No, then Yes
        asked = harmonisation.ask_clear()
        question_texts, question_buttons = (asked[1], asked[2]) if asked else ([], [])
        closed_no, after_no = harmonisation.answer(asked, "No") if asked else (False, harmonisation.read())
        log.append(f"3. Clear: question texts {question_texts}, buttons {question_buttons}; No: closed {closed_no}, "
                   f"status \"{after_no['status']}\", message \"{after_no['message']}\".")
        asked = harmonisation.ask_clear()
        closed_yes, cleared = harmonisation.answer(asked, "Yes") if asked else (False, harmonisation.read())
        log.append(f"   Clear, Yes: closed {closed_yes}, status \"{cleared['status']}\", message "
                   f"\"{cleared['message']}\".")

        # 4. Apply in range
        live = wait_until(harmonisation.live, LIVE_TIMEOUT) or harmonisation.read()
        roll_in = live["roll"].split()[0] if LIVE.match(live["roll"] or "") else "0"
        pitch_in = live["pitch"].split()[0] if LIVE.match(live["pitch"] or "") else "0"
        done = harmonisation.harmonize(roll_in, pitch_in)
        log.append(f"4. Harmonize with the INS attitude, roll {roll_in}, pitch {pitch_in}: status \"{done['status']}\", "
                   f"message \"{done['message']}\".")

        # 5. Retrieve, then the simulator's status
        tv.button_named(harmonisation.items(), "Retrieve").wrapper().invoke()
        time.sleep(cv.SETTLE)
        retrieved = wait_until(harmonisation.idle, IDLE_TIMEOUT) or harmonisation.read()
        close_app(run.running)
        run.running = None
        stored = read_property(HARMONISATION_ID)
        log.append(f"5. Retrieve: status \"{retrieved['status']}\", message \"{retrieved['message']}\". AICS closed: "
                   f"the simulator answers {stored.hex(' ').upper() if stored else None} (status, error).")

        checks = {
            f"the device's error 6 is shown as the status \"{failed_status}\"": first["status"] == failed_status,
            f"the INS (live) roll and pitch are shown as \"<n.nn> deg\", and the hint \"{HINT}\"": (
                bool(LIVE.match(live["roll"] or "")) and bool(LIVE.match(live["pitch"] or ""))
                and HINT in first["texts"]),
        }
        for (expected, message, status), (roll, pitch, _) in zip(refusals, refused):
            checks[f"roll \"{roll}\", pitch \"{pitch}\": \"{expected}\", status unchanged (nothing sent)"] = (
                message == expected and status == failed_status)
        checks.update({
            f"Clear asks: \"{CLEAR_HEADER}\", \"{CLEAR_QUESTION}\", buttons Yes and No": (
                CLEAR_HEADER in question_texts and CLEAR_QUESTION in question_texts
                and sorted(question_buttons) == ["No", "Yes"]),
            "No closes the question and changes nothing": closed_no and after_no["status"] == failed_status,
            f"Yes: status \"{status_labels[1]}\" and \"{CLEARED_MESSAGE}\"": (
                closed_yes and cleared["status"] == status_labels[1] and cleared["message"] == CLEARED_MESSAGE),
            f"a reference in range: status \"{status_labels[3]}\" and \"{DONE_MESSAGE}\"": (
                done["status"] == status_labels[3] and done["message"] == DONE_MESSAGE),
            f"Retrieve: status \"{status_labels[3]}\", message empty": (
                retrieved["status"] == status_labels[3] and retrieved["message"] == ""),
            "the simulator holds status 3, error 0": stored == bytes([3, 0]),
        })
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
