"""OCT-028: WMM values are written, never read.

Setup: simulator for OCT3-NS7700T at 1 Hz on port 47002 behind the recorder (helpers/recorder.py: a proxy on 47001,
which AICS connects to as "Device simulator (127.0.0.1:47001)", recording every byte AICS sends); AICS connects and
opens Configuration; the Magnetometer tab is selected (it reads).
Steps: Retrieve the tab; in the WMM calculator type latitude LAT, longitude LON, altitude ALT (the date stays today,
inside the built-in WMM2025's valid years, so no question is asked) and press "Calculate and Save"; wait for its
message; Disconnect.
Expected (workbook OCT-028; D-08, Q-09; WmmCalculatorRow: its own button, never part of the tab's Save):
  - over the whole session (connect, the tab's first read, Retrieve) AICS never reads the WMM setting 0x0075 (no
    read frame 0x00A1 asking for 0x0075), and nothing is written before "Calculate and Save";
  - "Calculate and Save" sends exactly one 0x0075 frame, and the calculator shows "Sent to the device" with the values
    sent ("Declination ...° Inclination ...° Total ... nT / Horizontal ... North ... East ... Down ... nT");
  - the frame's seven f32 values (declination, inclination, total, horizontal, north, east, vertical, in descriptor
    order) are the values shown, to the shown decimals.
Not checked: the device's reply to the write (the workbook calls it empty, firmware D-08; the recorder keeps only the
bytes AICS sends, and the simulator echoes the payload).
Side effects: the simulator stores the WMM values; the simulator and the recorder are stopped.
"""

import re
import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_model as cm
from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import disconnect
from Frame_Work_AICS2.helpers.recorder import TARGET_PORT, Recorder, frame_id, read_target
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import wait_until

PRODUCT = "OCT3-NS7700T"
MAGNETOMETER = "Magnetometer settings"
WMM_ID = 0x0075
LAT, LON, ALT = "51.5", "-1.25", "100"
INPUTS = {"Latitude, -90 to 90 degrees": LAT, "Longitude, -180 to 180 degrees": LON,
          "Altitude above the ellipsoid, -500 to 10000 m": ALT}  # WmmCalculatorRow tooltips
BUTTON = "Calculate and Save"
SENT = "Sent to the device"
SEND_TIMEOUT = 10  # s from the click to "Sent to the device" (the write is an echo, under 2 s)
CLOSE_WAIT = 2  # s for the recorder to see the session end after Disconnect
SHOWN = re.compile(r"Declination (-?[\d.]+)°\s+Inclination (-?[\d.]+)°\s+Total (-?[\d.]+) nT\s+Horizontal "
                   r"(-?[\d.]+) nT\s+North (-?[\d.]+) nT\s+East (-?[\d.]+) nT\s+Down (-?[\d.]+) nT")
DECIMALS = [2, 2, 1, 1, 1, 1, 1]  # of the shown values, in device order


def main():
    row = Row(
        "OCT-028",
        "WMM values are written, never read",
        "Retrieve of the Magnetometer tab reads no WMM parameters (0x0075); \"Calculate and Save\" sends one 0x0075 frame "
        "and shows \"Sent to the device\".",
    )
    run, recorder, log, fatal_error = None, Recorder(), [], None
    try:
        def start_recorder(run, log):
            recorder.start()
            log.append(f"Recorder on 127.0.0.1:{recorder.listen_port}, forwarding to the simulator on port "
                       f"{TARGET_PORT}.")

        try:
            run = cv.start_run(PRODUCT, log, prepare=start_recorder, port=TARGET_PORT)
        except RuntimeError as error:
            row.fail("The simulator, the recorder or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        open_now = recorder.open_sessions()
        if not open_now:
            raise RuntimeError("no open recorder session for AICS")
        session = open_now[0]
        prop = cm.property_by_key(run.product, cm.wmm_key(run.product, run.software))
        read_text, _ = run.config.select_tab(MAGNETOMETER)
        retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
        before_send = len(session.frames())
        log.append(f"{MAGNETOMETER}: first read \"{read_text}\", Retrieve \"{retrieved}\"; AICS sent {before_send} "
                   "frames so far.")

        items = run.config.items()
        missing = []
        for tooltip, text in INPUTS.items():
            boxes = cv.edits_with_tooltip(items, tooltip)
            if len(boxes) == 1:
                cv.set_text(boxes[0], text)
            else:
                missing.append(tooltip)
        button = [item for item in items if item.kind == "Button" and item.name == BUTTON]
        if len(button) != 1:
            raise RuntimeError(f"{len(button)} buttons named \"{BUTTON}\"")
        start = time.monotonic()
        button[0].wrapper().invoke()
        seen = {"texts": []}

        def sent_shown():
            seen["texts"] = [item.name for item in run.config.items() if item.kind == "Text"]
            return SENT in seen["texts"]
        sent = wait_until(sent_shown, SEND_TIMEOUT)
        seconds = time.monotonic() - start
        values_text = next((text for text in seen["texts"] if text.startswith("Declination")), None)
        log.append(f"Typed latitude {LAT}, longitude {LON}, altitude {ALT}" + (f" (not found: {missing})" if missing
                                                                              else "")
                   + f"; \"{BUTTON}\": \"{SENT}\" {'shown' if sent else 'not shown'} after {seconds:.2f} s; values "
                   f"{values_text!r}.")
        disconnect(run.window)
        wait_until(lambda: not recorder.open_sessions(), CLOSE_WAIT)

        frames = session.frames()
        wmm_reads = [index for index, frame in enumerate(frames) if read_target(frame) == WMM_ID]
        writes_before = [f"0x{frame_id(frame):04X}" for frame in frames[:before_send] if read_target(frame) is None]
        wmm_writes = [frame for frame in frames if frame_id(frame) == WMM_ID]
        written_after = [frame for frame in frames[before_send:] if frame_id(frame) == WMM_ID]
        log.append(f"AICS session: {len(frames)} frames; reads of 0x0075: {len(wmm_reads)}; writes before "
                   f"\"{BUTTON}\": {writes_before or 'none'}; 0x0075 frames: {len(wmm_writes)} "
                   f"({[frame.hex(' ').upper() for frame in wmm_writes]}).")

        sent_values = cm.decode(prop.fields, wmm_writes[0][8:-1]) if len(wmm_writes) == 1 else {}
        match = SHOWN.search(values_text.replace("\n", " ")) if values_text else None
        shown_values = [float(number) for number in match.groups()] if match else []
        frame_values = [sent_values.get(item.name) for item in prop.fields]
        agree = (len(shown_values) == 7 and None not in frame_values
                 and all(abs(round(value, places) - shown) < 10 ** -places / 2 + 1e-9
                         for value, shown, places in zip(frame_values, shown_values, DECIMALS)))
        log.append(f"Values in the frame: {[round(value, 3) for value in frame_values if value is not None]}; shown "
                   f"{shown_values}.")

        checks = {
            "the three inputs were found and typed": not missing,
            "AICS never reads the WMM setting 0x0075 (connect, the tab's first read, Retrieve, Calculate and Save)": (
                not wmm_reads),
            f"nothing is written before \"{BUTTON}\"": not writes_before,
            f"\"{BUTTON}\" sends exactly one 0x0075 frame": len(wmm_writes) == 1 and len(written_after) == 1,
            f"the calculator shows \"{SENT}\" and the values sent": sent and match is not None,
            "the frame's seven values are the values shown (to the shown decimals)": agree,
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
            try:
                if run is not None:
                    run.close()
            finally:
                recorder.stop()
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
