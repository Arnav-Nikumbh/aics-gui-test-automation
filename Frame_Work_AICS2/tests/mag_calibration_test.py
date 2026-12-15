"""GEN-066: Magnetic Calibration - start, progress, stop, save (simulator).

Setup: simulator for PRODUCT (OCT3-NS7700T) at 1 Hz; AICS connects and opens Magnetic Calibration.
The simulator (CalibrationBehaviour) answers Start and then reports the progress on every output tick, rising from
0 to 100 % in 10 s ("Complete" at 100 %); Stop gives "Stopped" (100 % after a complete run, else 0 %); Save after a
complete run gives "Saved", otherwise it changes nothing. AICS shows each report's percent and status label
(CalibrationMonitor; buttons by UIA Invoke: they ask nothing).
Steps: read the window; Start, and at RUN_CLOSE_AT % close the window and open it again; wait for 100 %; Stop; Save.
Then Start again, Stop at about SECOND_STOP_AT %, Save.
Expected (workbook GEN-066; MagCalibrationView, AICS-HLR-MAG-001..003):
  - the window: the hint "Turn the vehicle slowly through a full circle.", Start / Stop / Save, PROGRESS with Status
    "Idle" and "0 %", the three steps and the note that the device sends all outputs at 1 Hz while calibrating;
  - Start: status "Started" and a rising percentage up to "Complete" at 100 %; the window opened again during the
    run shows the run's state (MAG-002: status Started, percent not lower than before closing);
  - Stop after the complete run: "Stopped", 100 %; Save: "Saved" and "Calibration saved. Restart the device to use it.";
  - Stop during the second run: "Stopped", 0 %; Save then: still "Stopped", no saved message.
The workbook also expects "waiting" after Start: the simulator answers Start with "Started" at once
(calibrationReply sets Started while a run is on), so Waiting cannot be shown; logged, not checked (Read me open point).
Side effects: none kept (the simulator is stopped).
"""

import re
import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers import tool_view as tv
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import wait_until
from Frame_Work_AICS2.helpers.views import (CLOSE_TOOLTIP, VIEW_CLOSE_TIMEOUT, open_view, view_window_titles,
                                            window_button)

PRODUCT = "OCT3-NS7700T"
VIEW = "Magnetic Calibration"
HINT = "Turn the vehicle slowly through a full circle."
STEPS = (
    "Place the vehicle on level ground (tilt at most 5 deg), away from metal and magnetic sources.",
    "Press Start, then turn slowly (about 1 deg per second) through a full circle until the progress reaches 100 %.",
    "Press Stop, then Save. Restart the device afterwards.",
)
RATE_NOTE = "While the calibration runs, the device sends all outputs at 1 Hz."
SAVED_MESSAGE = "Calibration saved. Restart the device to use it."
BUTTONS = ("Start", "Stop", "Save")
PERCENT = re.compile(r"^(\d+) %$")
RUN_CLOSE_AT = 30  # %: close and reopen the window once the run has passed this
SECOND_STOP_AT = 20  # %: Stop the second run once it has passed this
ANSWER_TIMEOUT = 5  # s: from a button to the device's answer shown
RUN_TIMEOUT = 20  # s: from Start to Complete (the simulator takes 10 s)
POLL = 0.25  # s between reads while the run goes on


class Calibration:
    def __init__(self, window):
        self.window = window

    def read(self):
        """(status, percent or None, message, {button: enabled}, texts once each)."""
        items = tv.view_items(self.window, VIEW)
        start = tv.button_named(items, "Start")
        texts = [item.name for item in cv.once(items) if item.kind == "Text" and item.name]
        percent = next((int(PERCENT.match(text).group(1)) for text in texts if PERCENT.match(text)), None)
        return (tv.text_after(items, "Status"), percent, tv.action_message(items, start),
                {name: tv.button_named(items, name).enabled for name in BUTTONS}, texts)

    def press(self, name):
        tv.button_named(tv.view_items(self.window, VIEW), name).wrapper().invoke()

    def press_until(self, name, condition):
        """Press a button and wait until ``condition(status, percent)`` holds with the buttons enabled again; return
        (status, percent, message, seconds or None, messages seen)."""
        start = time.monotonic()
        self.press(name)
        seen = []

        def answered():
            status, percent, message, enabled, _ = self.read()
            if message not in seen:
                seen.append(message)
            return all(enabled.values()) and condition(status, percent) and (status, percent, message)
        found = wait_until(answered, ANSWER_TIMEOUT)
        seconds = time.monotonic() - start if found else None
        status, percent, message, _, _ = self.read()
        return status, percent, message, seconds, seen


def watch_run(calibration, until, log, history):
    """Read every POLL s until ``until(status, percent)`` or RUN_TIMEOUT; append (seconds, status, percent) to
    ``history``; return the last read."""
    start = time.monotonic()
    while time.monotonic() - start < RUN_TIMEOUT:
        status, percent, _, _, _ = calibration.read()
        history.append((time.monotonic(), status, percent))
        if until(status, percent):
            return status, percent
        time.sleep(POLL)
    return calibration.read()[:2]


def main():
    row = Row(
        "GEN-066",
        "Magnetic calibration: start, progress, stop, save",
        "Start reports Started with a rising percentage up to Complete (100 %); Save after a complete run reports "
        "Saved; Stop reports Stopped; Save after a stopped run saves nothing.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log, view=VIEW)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or the view did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        calibration = Calibration(run.window)
        status0, percent0, message0, enabled0, texts0 = calibration.read()
        log.append(f"1. Window: status \"{status0}\", {percent0} %, message \"{message0}\", buttons {enabled0}; "
                   f"texts {texts0}.")

        # 2. Start, close and reopen during the run, wait for 100 %
        run_start = time.monotonic()
        status_s, percent_s, message_s, seconds_s, seen_s = calibration.press_until(
            "Start", lambda status, percent: status not in ("Idle", "0", None))
        log.append(f"2. Start: answer after {seconds_s:.2f} s: status \"{status_s}\", {percent_s} %, message "
                   f"\"{message_s}\" (messages seen {seen_s})." if seconds_s is not None else
                   f"2. Start: no answer within {ANSWER_TIMEOUT} s (status \"{status_s}\", messages {seen_s}).")
        history = [(time.monotonic(), status_s, percent_s)]
        watch_run(calibration, lambda status, percent: (percent or 0) >= RUN_CLOSE_AT, log, history)
        before_close = history[-1]
        window_button(run.window, VIEW, CLOSE_TOOLTIP).invoke()
        closed = bool(wait_until(lambda: VIEW not in view_window_titles(run.window), VIEW_CLOSE_TIMEOUT))
        time.sleep(1)
        reopened = open_view(run.window, VIEW)
        after_open = calibration.read() if reopened is not None else (None, None, None, None, None)
        log.append(f"   At {before_close[2]} % ({before_close[1]}) the window was closed ({closed}) and opened again "
                   f"after 1 s ({'in %.2f s' % reopened if reopened is not None else 'not opened'}): status "
                   f"\"{after_open[0]}\", {after_open[1]} %.")
        history.append((time.monotonic(), after_open[0], after_open[1]))
        complete = watch_run(calibration, lambda status, percent: status == "Complete" or percent == 100, log,
                             history)
        complete_seconds = history[-1][0] - run_start
        running = [(round(t - run_start, 1), s, p) for t, s, p in history]
        percents = [p for _, s, p in history if s == "Started" and p is not None]
        statuses = []
        for _, s, _ in history:
            if not statuses or statuses[-1] != s:
                statuses.append(s)
        log.append(f"   Run: {len(history)} reads, statuses in order {statuses}, percents while Started {percents}; "
                   f"\"{complete[0]}\" {complete[1]} % {complete_seconds:.1f} s after Start. Reads (s, status, %): "
                   f"{running}.")
        if "Waiting" not in statuses:
            log.append("   Observation: \"Waiting\" was not shown: the simulator answers Start with \"Started\" "
                       "(CalibrationBehaviour.calibrationReply), so the workbook's \"waiting\" cannot be seen here.")

        # 3. Stop, 4. Save
        stop1 = calibration.press_until("Stop", lambda status, percent: status == "Stopped")
        log.append(f"3. Stop: status \"{stop1[0]}\", {stop1[1]} %, message \"{stop1[2]}\" "
                   f"({'%.2f s' % stop1[3] if stop1[3] is not None else 'no answer'}).")
        save1 = calibration.press_until("Save", lambda status, percent: status == "Saved")
        log.append(f"4. Save: status \"{save1[0]}\", {save1[1]} %, message \"{save1[2]}\" "
                   f"({'%.2f s' % save1[3] if save1[3] is not None else 'no answer'}).")

        # 5. Second run: Start, Stop early, Save
        calibration.press_until("Start", lambda status, percent: status == "Started")
        second = []
        watch_run(calibration, lambda status, percent: (percent or 0) >= SECOND_STOP_AT, log, second)
        stopped_at = second[-1][2] if second else None
        stop2 = calibration.press_until("Stop", lambda status, percent: status == "Stopped")
        log.append(f"5. Start again, Stop at {stopped_at} %: status \"{stop2[0]}\", {stop2[1]} %, message "
                   f"\"{stop2[2]}\".")
        calibration.press("Save")
        time.sleep(2)  # the answer comes at once; nothing should change
        save2 = calibration.read()
        log.append(f"   Save: status \"{save2[0]}\", {save2[1]} %, message \"{save2[2]}\", buttons {save2[3]}.")

        rising = all(later >= earlier for earlier, later in zip(percents, percents[1:]))
        checks = {
            f"the window shows the hint, Start / Stop / Save, PROGRESS with Status \"Idle\" and \"0 %\", the three "
            "steps and the 1 Hz note": (
                status0 == "Idle" and percent0 == 0 and message0 == "" and all(enabled0.values())
                and all(text in texts0 for text in (HINT, "PROGRESS", RATE_NOTE) + STEPS)),
            f"Start: status \"Started\" within {ANSWER_TIMEOUT} s": status_s == "Started",
            "the percentage rises (never falls) while Started, through at least 5 values from below 20 % up to "
            "\"Complete\" at 100 %": (
                rising and len(set(percents)) >= 5 and min(percents, default=100) < 20
                and complete == ("Complete", 100)),
            f"Complete within {RUN_TIMEOUT} s of Start (the simulator takes 10 s)": (
                complete == ("Complete", 100) and complete_seconds <= RUN_TIMEOUT),
            "the window closed and opened again during the run shows the run: \"Started\", percent not lower than "
            "before closing": (
                closed and reopened is not None and after_open[0] == "Started"
                and (after_open[1] or 0) >= (before_close[2] or 0)),
            "Stop after the complete run: \"Stopped\", 100 %": stop1[0] == "Stopped" and stop1[1] == 100,
            f"Save after the complete run: \"Saved\" and \"{SAVED_MESSAGE}\"": (
                save1[0] == "Saved" and save1[2] == SAVED_MESSAGE),
            "Stop during the second run: \"Stopped\", 0 %": stop2[0] == "Stopped" and stop2[1] == 0,
            "Save after the stopped run saves nothing: still \"Stopped\", no saved message": (
                save2[0] == "Stopped" and save2[2] == ""),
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
