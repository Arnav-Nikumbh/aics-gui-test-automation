"""OCT-029: URFR orientation on OCT3-NS7700T.

Setup: simulator for OCT3-NS7700T at 1 Hz; before AICS connects, the identity orientation is written to the simulator's
URFR matrix (0x0063); AICS connects, opens URFR (Orientation), which reads it and loads the 3D model, and Raw Data,
tiled (Raw Data lists the device's 0x0063 answers: the shown orientation is checked through them, helpers/urfr.py).
Steps (workbook OCT-029): wait until the window is idle; save a screenshot of the window; "-90° about Z"; Submit (mouse);
Yes; Retrieve; Submit, Yes again (sends what the window shows after Retrieve); close AICS and read the stored matrix.
Expected:
  - the OCT3-NS7700T 3D model is shown: the descriptor names the model "OCT3-NS7700T", its file OCT3-NS7700T.mesh is in
    the application AICS runs from, and the window's message leaves "Loading the 3D model..." without "3D model not
    shown: ..." (the drawing itself is a 3D scene, not in the UIA tree: the screenshot is kept for a look);
  - Yes shows "Orientation saved. Restart the device. Calibrate the magnetometer with the updated orientation." and
    sends the identity turned -90° about Z;
  - Retrieve reads that matrix back (every entry -1, 0 or 1) and shows it: the next Submit sends the same; the message
    is empty after Retrieve;
  - the simulator holds that matrix after AICS closed.
Side effects: the simulator's URFR matrix is changed; the simulator is stopped.
"""

import sys
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers import raw_data
from Frame_Work_AICS2.helpers.app_config import AICS2_ROOT
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.device_link import read_property, write_property
from Frame_Work_AICS2.helpers.launch_app import close_app
from Frame_Work_AICS2.helpers.log_files import test_folder
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import bring_to_front, wait_until
from Frame_Work_AICS2.helpers.urfr import (
    AFTER_SUBMIT, IDENTITY, IDLE_TIMEOUT, MODEL_FAILED, TURN_Z, URFR_ID, VIEW, Urfr, matrix_payload, matrix_text,
    payload_matrix, to_device, turned,
)
from Frame_Work_AICS2.helpers.view_vs_raw import open_tiled

PRODUCT = "OCT3-NS7700T"
MODEL = "OCT3-NS7700T"
START = to_device(IDENTITY)
AFTER_Z = to_device(turned(IDENTITY, TURN_Z))


def write_start(run, log):
    reply = write_property(URFR_ID, matrix_payload(START))
    log.append(f"Setup: {matrix_text(START)} (the identity) written to the simulator's URFR matrix; its answer "
               f"{matrix_text(payload_matrix(reply))}.")


def main():
    row = Row(
        "OCT-029",
        "URFR orientation on OCT3-NS7700T",
        "The OCT3-NS7700T 3D model is shown; -90° about Z, Submit, Yes shows \"Orientation saved. Restart the device. "
        "Calibrate the magnetometer with the updated orientation.\"; Retrieve shows the saved matrix (entries -1, 0, 1).",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log, view=VIEW, prepare=write_start)
            if not open_tiled(run.window, [VIEW, raw_data.RAW_DATA], log):
                raise RuntimeError(f"{VIEW} and Raw Data are not both open side by side")
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or the views did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        model_name = run.product["capabilities"]["urfr"]["params"].get("model")
        mesh_files = sorted(str(path) for path in (Path(AICS2_ROOT) / "aics-app").rglob(f"{MODEL}.mesh"))
        urfr = Urfr(run)
        idle = wait_until(urfr.idle, IDLE_TIMEOUT)
        message_loaded = urfr.state()[0]
        bring_to_front(run.window)
        picture = test_folder(row.test_case_id) / "urfr_model.png"
        run.window.capture_as_image().save(picture)
        log.append(f"Descriptor model \"{model_name}\"; {MODEL}.mesh in the application: {mesh_files or 'not found'}; "
                   f"window idle {bool(idle)}, message \"{message_loaded}\"; screenshot {picture}.")

        urfr.press(TURN_Z)
        sent, message, _ = urfr.submit_yes(log, f"{TURN_Z}")
        read_back, message_retrieve = urfr.retrieve()
        log.append(f"Retrieve: the device's answer {matrix_text(read_back)}; message \"{message_retrieve}\".")
        sent_again, message_again, _ = urfr.submit_yes(log, "Submit after Retrieve")
        close_app(run.running)
        run.running = None
        stored = payload_matrix(read_property(URFR_ID))
        log.append(f"AICS closed: the simulator holds {matrix_text(stored)} (expected {matrix_text(AFTER_Z)}).")

        checks = {
            f"the OCT3-NS7700T 3D model is shown: the descriptor names \"{MODEL}\", {MODEL}.mesh is in the application, "
            "and the window's message is not \"Loading ...\" or \"3D model not shown: ...\"": (
                model_name == MODEL and bool(mesh_files) and bool(idle)
                and not message_loaded.startswith(("Loading", MODEL_FAILED))),
            f"Yes shows \"{AFTER_SUBMIT}\"": message == AFTER_SUBMIT,
            f"Yes sends the identity turned {TURN_Z}: {matrix_text(AFTER_Z)}": sent == AFTER_Z,
            "Retrieve reads the saved matrix back, every entry -1, 0 or 1, and the message is empty": (
                read_back == AFTER_Z and all(value in (-1.0, 0.0, 1.0) for value in read_back)
                and message_retrieve == ""),
            "after Retrieve the window shows the saved matrix: the next Submit sends the same": (
                sent_again == AFTER_Z and message_again == AFTER_SUBMIT),
            f"the simulator holds {matrix_text(AFTER_Z)} after AICS closed": stored == AFTER_Z,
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
