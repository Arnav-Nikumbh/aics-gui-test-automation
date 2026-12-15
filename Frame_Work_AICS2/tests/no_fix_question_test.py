"""GEN-073: Use current position without a GNSS fix (virtual port).

Setup: simulator (OCT3-NS7700T) at RATE (5 Hz; at 1 Hz the position is sometimes just over the 1 s age limit between
frames) behind the fake device on COM11 (virtual_device.py), which clears the GNSS fix in every frame (gpsStatus bit 10
"gps.fix", the item CurrentPosition reads, and its repeat hwStatus bit 16) and keeps each NAV_PARA1 position it
forwards (decoded as AICS does); AICS v2 connected on COM10.
Steps, first in the Distance Calculator, then in the WMM calculator (Configuration, Magnetometer tab); "Use current
position" is clicked with the mouse (its question is shown with showAndWait, so UIA Invoke would not return):
  1. type a start place (TYPED), click "Use current position", answer No;
  2. click it again, answer Yes;
  3. the fake device stops sending NAV_PARA1 (the only message with nav.lat / nav.lon on OCT3-NS7700T); after
     NO_POSITION_WAIT (over the 1 s age limit) click it again; then NAV_PARA1 is sent again.
Expected (NoFixQuestion, DistanceCalculatorView.useCurrentPosition, WmmCalculatorRow.useCurrentPosition,
CurrentPosition.read):
  - steps 1 and 2: a question with the header "No GNSS fix", the text "The GNSS has no fix, so the position may not be
    accurate. Use it anyway?" and the buttons Yes and No; it closes on the answer;
  - No leaves the typed inputs unchanged;
  - Yes fills them with a position the device sent in the last POSITION_WINDOW s: Distance latitude / longitude "%.8f",
    WMM latitude / longitude "%.7f" and altitude "%.1f" (ellipsoidal) of one NAV_PARA1 frame; no message;
  - step 3: no question; Distance shows "The device sends no position", WMM "The device sends no position." (with a
    full stop, as the source); the inputs keep the values of step 2.
Side effects: none (the simulator keeps nothing).
"""

import struct
import sys
import threading
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.app_exit import press_in_dialog
from Frame_Work_AICS2.helpers.binary_frames import decode, streamed_messages
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.dialogs import DIALOG_CLOSE_TIMEOUT, DIALOG_OPEN_TIMEOUT, dialogs
from Frame_Work_AICS2.helpers.distance_view import LATITUDE_TOOLTIP, LONGITUDE_TOOLTIP, USE_POSITION, read_state
from Frame_Work_AICS2.helpers.distance_view import VIEW as DISTANCE
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.status_model import ProductStatus
from Frame_Work_AICS2.helpers.tool_view import buttons_named, click, message_beside, question_with
from Frame_Work_AICS2.helpers.ui_find import wait_until
from Frame_Work_AICS2.helpers.views import close_all_views, open_view
from Frame_Work_AICS2.helpers.virtual_device import StatusRewriter, frame_id, start_run

PRODUCT = "OCT3-NS7700T"
RATE = 5  # Hz
NAV_PARA1 = 0xAAA1
HEADER = "No GNSS fix"
QUESTION = "The GNSS has no fix, so the position may not be accurate. Use it anyway?"
DISTANCE_NO_POSITION = "The device sends no position"
WMM_NO_POSITION = "The device sends no position."
TAB = "Magnetometer settings"
WMM_LATITUDE = "Latitude, -90 to 90 degrees"  # WmmCalculatorRow tooltips
WMM_LONGITUDE = "Longitude, -180 to 180 degrees"
WMM_ALTITUDE = "Altitude above the ellipsoid, -500 to 10000 m"
SEND = "Calculate and Save"
TYPED = ("12.5", "45.25", "100")  # latitude, longitude, altitude typed first
NO_POSITION_WAIT = 2.0  # s without NAV_PARA1 before the click (LiveValue.STALE_AFTER_MS = 1000)
NO_QUESTION_WAIT = 1.5  # s: no question may open in this time
POSITION_WINDOW = 2.0  # s: the filled position is one the device sent this long before the answer
SETTLE = 0.5  # s after an answer, for the inputs to be filled


class FixlessDevice:
    """The transform: GNSS fix bits cleared (StatusRewriter); NAV_PARA1 dropped while ``drop`` is set; each NAV_PARA1
    position forwarded kept with its time."""

    def __init__(self, product):
        status = ProductStatus(product)
        items = {item.key: item for items in status.words.values() for item in items}
        self.cleared = [(items[key].word, items[key].bit) for key in ("gps.fix", "hw.gpsFix") if key in items]
        self.rewriter = StatusRewriter(product, extra=self.after)
        for word, bit in self.cleared:
            self.rewriter.change_bits(word, clear_bits=1 << bit)
        self.definition = streamed_messages(product)[NAV_PARA1]
        self.drop = False
        self.dropped = 0
        self.positions = []  # [(time, lat, lon, altEll)]
        self.lock = threading.Lock()

    def after(self, frame):
        if frame_id(frame) != NAV_PARA1:
            return frame
        if self.drop:
            self.dropped += 1
            return b""
        values = decode(frame, self.definition)
        with self.lock:
            self.positions.append((time.monotonic(), values["nav.lat"], values["nav.lon"], values["nav.altEll"]))
        return frame

    def recent(self, end, seconds):
        with self.lock:
            return [entry for entry in self.positions if end - seconds <= entry[0] <= end + 0.1]


def ask(window, process_id, button_item, answer, log, where):
    """Click "Use current position", read the question, press ``answer``; return (texts, buttons, closed)."""
    click(window, button_item)
    found = wait_until(lambda: question_with(window, process_id, QUESTION), DIALOG_OPEN_TIMEOUT)
    if not found:
        log.append(f"{where}: no question within {DIALOG_OPEN_TIMEOUT} s.")
        return [], [], False
    dialog, texts, buttons = found
    press_in_dialog(dialog, answer)
    closed = bool(wait_until(lambda: question_with(window, process_id, QUESTION) is None, DIALOG_CLOSE_TIMEOUT))
    log.append(f"{where}: question texts {texts}, buttons {buttons}; \"{answer}\" pressed; "
               + ("closed." if closed else f"still open after {DIALOG_CLOSE_TIMEOUT} s."))
    return texts, buttons, closed


def no_question(window, process_id, button_item):
    """Click and check no dialog opens within NO_QUESTION_WAIT; return the dialogs that opened."""
    before = {item.element_info.runtime_id for item in dialogs(window, process_id)}
    click(window, button_item)
    deadline = time.monotonic() + NO_QUESTION_WAIT
    opened = []
    while time.monotonic() < deadline and not opened:
        opened = [item for item in dialogs(window, process_id) if item.element_info.runtime_id not in before]
        time.sleep(0.1)
    for item in opened:  # do not leave a question open
        try:
            press_in_dialog(item, "No")
        except Exception:
            pass
    return opened


def question_ok(texts, buttons, closed):
    return HEADER in texts and QUESTION in texts and sorted(buttons) == ["No", "Yes"] and closed


def matches(texts, positions, formats):
    """True if ``texts`` equal one position's values in ``formats`` (one per value, None = not compared)."""
    for _, *values in positions:
        if all(fmt is None or text == fmt % value for text, value, fmt in zip(texts, values, formats)):
            return True
    return False


def distance_step(run, device, log, checks):
    window, pid = run.window, run.running.process_id
    if open_view(window, DISTANCE) is None:
        raise RuntimeError(f"{DISTANCE} did not open")
    state = read_state(window)
    edits = {item.help: item for item in state.edits()}
    cv.set_text(edits[LATITUDE_TOOLTIP], TYPED[0])
    cv.set_text(edits[LONGITUDE_TOOLTIP], TYPED[1])
    before = read_state(window).inputs
    log.append(f"{DISTANCE}: start point typed {before}.")

    texts_no, buttons_no, closed_no = ask(window, pid, read_state(window).button(USE_POSITION), "No", log,
                                          f"{DISTANCE}, first click")
    time.sleep(SETTLE)
    after_no = read_state(window)
    texts_yes, buttons_yes, closed_yes = ask(window, pid, after_no.button(USE_POSITION), "Yes", log,
                                             f"{DISTANCE}, second click")
    answered = time.monotonic()
    time.sleep(SETTLE)
    after_yes = read_state(window)
    recent = device.recent(answered, POSITION_WINDOW)
    filled = matches(after_yes.inputs, recent, ("%.8f", "%.8f"))
    log.append(f"{DISTANCE}: after No inputs {after_no.inputs}, message \"{after_no.message}\"; after Yes inputs "
               f"{after_yes.inputs}, message \"{after_yes.message}\"; NAV_PARA1 positions sent in the "
               f"{POSITION_WINDOW:g} s before: " + ", ".join(f"{lat:.8f} / {lon:.8f}" for _, lat, lon, _ in recent) + ".")

    device.drop = True
    time.sleep(NO_POSITION_WAIT)
    opened = no_question(window, pid, read_state(window).button(USE_POSITION))
    time.sleep(SETTLE)
    without = read_state(window)
    device.drop = False
    log.append(f"{DISTANCE}: NAV_PARA1 stopped for {NO_POSITION_WAIT:g} s, then clicked: dialogs opened "
               f"{len(opened)}, message \"{without.message}\", inputs {without.inputs}.")

    checks[f"{DISTANCE}: the question \"{HEADER}\" / \"{QUESTION}\" with Yes and No, closing on the answer (both "
           "clicks)"] = question_ok(texts_no, buttons_no, closed_no) and question_ok(texts_yes, buttons_yes, closed_yes)
    checks[f"{DISTANCE}: No leaves the start point as typed"] = after_no.inputs == before
    checks[f"{DISTANCE}: Yes fills latitude and longitude with a position the device sent (\"%.8f\"), no message"] = (
        filled and not after_yes.message)
    checks[f"{DISTANCE}: without a position, no question, \"{DISTANCE_NO_POSITION}\", inputs kept"] = (
        not opened and without.message == DISTANCE_NO_POSITION and without.inputs == after_yes.inputs)


def wmm_inputs(config):
    items = config.items()
    edits = [cv.edits_with_tooltip(items, tip) for tip in (WMM_LATITUDE, WMM_LONGITUDE, WMM_ALTITUDE)]
    if any(len(found) != 1 for found in edits):
        raise RuntimeError(f"WMM inputs found: {[len(found) for found in edits]}")
    send = buttons_named(items, SEND)
    use = buttons_named(items, USE_POSITION)
    if len(send) != 1 or len(use) != 1:
        raise RuntimeError(f"{len(send)} \"{SEND}\" and {len(use)} \"{USE_POSITION}\" buttons in Configuration")
    return [found[0] for found in edits], use[0], message_beside(items, send[0])


def wmm_step(run, device, log, checks):
    window, pid = run.window, run.running.process_id
    close_all_views(window)
    if open_view(window, cv.VIEW) is None:
        raise RuntimeError("Configuration did not open")
    config = cv.ConfigWindow(window)
    message, seconds = config.select_tab(TAB)
    log.append(f"Configuration, {TAB}: \"{message}\" after {seconds} s.")
    edits, _, _ = wmm_inputs(config)
    for edit, text in zip(edits, TYPED):
        cv.set_text(edit, text)
    edits, use, _ = wmm_inputs(config)
    before = tuple(edit.value for edit in edits)
    log.append(f"WMM calculator: typed {before}.")

    texts_no, buttons_no, closed_no = ask(window, pid, use, "No", log, "WMM calculator, first click")
    time.sleep(SETTLE)
    edits, use, message_no = wmm_inputs(config)
    after_no = tuple(edit.value for edit in edits)
    texts_yes, buttons_yes, closed_yes = ask(window, pid, use, "Yes", log, "WMM calculator, second click")
    answered = time.monotonic()
    time.sleep(SETTLE)
    edits, use, message_yes = wmm_inputs(config)
    after_yes = tuple(edit.value for edit in edits)
    recent = device.recent(answered, POSITION_WINDOW)
    filled = matches(after_yes, recent, ("%.7f", "%.7f", "%.1f"))
    log.append(f"WMM calculator: after No {after_no}, message \"{message_no}\"; after Yes {after_yes}, message "
               f"\"{message_yes}\"; NAV_PARA1 positions sent in the {POSITION_WINDOW:g} s before: "
               + ", ".join(f"{lat:.7f} / {lon:.7f} / {alt:.1f}" for _, lat, lon, alt in recent) + ".")

    device.drop = True
    time.sleep(NO_POSITION_WAIT)
    opened = no_question(window, pid, use)
    time.sleep(SETTLE)
    edits, use, message_without = wmm_inputs(config)
    without = tuple(edit.value for edit in edits)
    device.drop = False
    log.append(f"WMM calculator: NAV_PARA1 stopped for {NO_POSITION_WAIT:g} s, then clicked: dialogs opened "
               f"{len(opened)}, message \"{message_without}\", inputs {without}.")

    checks[f"WMM calculator: the question \"{HEADER}\" / \"{QUESTION}\" with Yes and No, closing on the answer (both "
           "clicks)"] = question_ok(texts_no, buttons_no, closed_no) and question_ok(texts_yes, buttons_yes, closed_yes)
    checks["WMM calculator: No leaves latitude, longitude and altitude as typed"] = after_no == before
    checks["WMM calculator: Yes fills latitude / longitude (\"%.7f\") and altitude (\"%.1f\") with a position the "
           "device sent, no message"] = filled and not message_yes
    checks[f"WMM calculator: without a position, no question, \"{WMM_NO_POSITION}\", inputs kept"] = (
        not opened and message_without == WMM_NO_POSITION and without == after_yes)


def main():
    row = Row(
        "GEN-073",
        "Use current position without a GNSS fix",
        "Distance Calculator and WMM calculator: \"Use current position\" asks \"No GNSS fix\": \"The GNSS has no fix, "
        "so the position may not be accurate. Use it anyway?\"; No leaves the inputs unchanged; Yes fills them with "
        "the device's position; without any position: \"The device sends no position\".",
    )
    run, log, fatal_error, checks = None, [], None, {}
    device = FixlessDevice(PRODUCT)
    try:
        try:
            run = start_run(PRODUCT, RATE, device.rewriter, log)
        except Exception as error:
            run = getattr(error, "run", None)
            raise
        log.append("Fix bits cleared in every frame: " + ", ".join(f"{word} bit {bit}" for word, bit in device.cleared)
                   + ".")
        distance_step(run, device, log, checks)
        wmm_step(run, device, log, checks)
        log.append(f"Fake device: {device.rewriter.rewritten} status words changed, {device.dropped} NAV_PARA1 frames "
                   f"dropped, {run.device.dropped_writes} writes dropped.")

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
            if run is not None:
                run.close()
        finally:
            write_rows({row.test_case_id: row}, fatal_error)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
