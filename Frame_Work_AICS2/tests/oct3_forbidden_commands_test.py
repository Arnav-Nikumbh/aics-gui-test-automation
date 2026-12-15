"""OCT-006: AICS never sends commands this firmware must not get (simulator behind a recorder).

Setup: simulator for OCT3-NS7700T at 1 Hz on TCP port 47002; a recorder (helpers/recorder.py, workbook Read me
"Recorder") on 127.0.0.1:47001 forwards both ways and keeps every byte each client sends; AICS connects to "Device
simulator (127.0.0.1:47001)" as usual and opens Configuration. AICS's connection is the session still open when
Configuration is shown (the test's own direct reads of the stored settings are short sessions before it).
Steps (workbook OCT-006):
  1. open every view of the sidebar, one at a time (each closed before the next);
  2. open Configuration again and Retrieve every tab with settings;
  3. Save one change per tab: Output - NMEA talker ID to its other choice; Platform - ZUPT disable speed + 1; every
     other tab with number boxes - its first box to its minimum (its maximum if the device holds the minimum), with
     config_view.try_limit (Save, then Retrieve);
  4. run Clear heading offset (Yes);
  5. Disconnect; stop the recorder.
Expected:
  - the recording holds AICS's session, every byte it sent splits into whole frames, and it holds the write of every
    Save and of Clear heading offset (so the recorder saw what AICS sent);
  - no frame AICS sent has one of these ids, written or read (0x00A1 with the id as payload): 0x0065, 0x001B,
    0x001C, 0x2113, 0x1113, 0x1213 (no handler or NAV debug mode, D-02 to D-07), 0x0113 (IO mode, Q-11), 0x0015 and
    0x0120 (Q-10), 0x00A5 and 0x01A5 (reboot, D-09 / Q-02), 0x1163 (harmonisation, D-01);
  - 0x0075 (WMM) is never read (D-08; it is only written, by the WMM Calculator's Send, which these steps do not use:
    writes of it are counted and logged);
  - every step was done: every view opened, every tab read, every Save confirmed, "Clear heading offset done",
    "Disconnected".
Side effects: the simulator's settings change (stopped at the end); the recorder is stopped.
"""

import sys
import time
import traceback
from collections import Counter
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_model as cm
from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.app_exit import press_in_dialog
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import disconnect
from Frame_Work_AICS2.helpers.log_files import split_frames
from Frame_Work_AICS2.helpers.recorder import TARGET_PORT, Recorder, frame_id, read_target
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.view_catalog import VIEW_TITLES
from Frame_Work_AICS2.helpers.views import close_all_views, open_view

PRODUCT = "OCT3-NS7700T"
FORBIDDEN = {0x0065: "D-02..07", 0x001B: "D-02..07", 0x001C: "D-02..07", 0x2113: "NAV debug, D-02..07",
             0x1113: "NAV debug, D-02..07", 0x1213: "NAV debug, D-02..07", 0x0113: "IO mode, Q-11",
             0x0015: "Q-10", 0x0120: "Q-10", 0x00A5: "reboot, D-09 / Q-02", 0x01A5: "reboot, D-09 / Q-02",
             0x1163: "harmonisation, D-01"}
WMM = 0x0075
COMMAND = "Clear heading offset"
DONE = f"{COMMAND} done"
SENDING = "Sending..."
TALKER, ZUPT_SPEED = "nmea.talkerId", "zupt.disableSpeed"
DONE_TIMEOUT = 10  # s from Yes to "Clear heading offset done"
CLOSE_WAIT = 2  # s for the recorder to see AICS's session end after "Disconnected"


def run_command(run, log):
    """Clear heading offset with Yes; return (its property id, the last message beside its button)."""
    command = next(prop for prop in cm.properties(run.product) if cm.is_command(prop) and prop.name == COMMAND)
    tab = next(tab for tab in cm.tabs(run.product, run.software) if any(prop.key == command.key
                                                                        for prop in tab.properties))
    run.config.select_tab(tab.name, wait_read=bool(cm.settings_of(tab, run.product, run.software)))
    dialog = cv.ask_command(run, COMMAND)
    if dialog is None:
        log.append(f"{COMMAND} ({tab.name}): no question opened.")
        return command.id, ""
    start = time.monotonic()
    press_in_dialog(dialog, "Yes")
    text = ""
    while time.monotonic() - start < DONE_TIMEOUT:
        items = run.config.items()
        button = cv.command_button(items, COMMAND)
        text = cv.command_message(items, button) if button else ""
        if text and text != SENDING:
            break
    log.append(f"{COMMAND} ({tab.name}, id 0x{command.id:04X}): Yes; message \"{text}\" after "
               f"{time.monotonic() - start:.2f} s.")
    return command.id, text


def save_one_change(run, tab, log):
    """Change one setting of the tab and Save; return (property id written, confirmed?)."""
    saved_one = None
    if any(prop.key == TALKER for prop in cm.settings_of(tab, run.product, run.software)):
        prop = cm.property_by_key(run.product, TALKER)
        inputs, _ = cv.control_inputs(run.config.items(), run.product, tab, run.software, TALKER)
        other = next(item for item in inputs or [] if item.kind == "Button" and item.toggled is False)
        cv.toggle(other)
        what = f"NMEA talker ID \"{other.name}\""
    elif any(prop.key == ZUPT_SPEED for prop in cm.settings_of(tab, run.product, run.software)):
        prop = cm.property_by_key(run.product, ZUPT_SPEED)
        item = cm.shown_fields(prop)[0]
        text = cm.text_of(item, run.values[ZUPT_SPEED][item.name] + 1)
        cv.set_text(cv.setting_edits(run, tab, ZUPT_SPEED)[0], text)
        what = f"ZUPT disable speed \"{text}\""
    else:
        boxes = cm.number_boxes(run.product, tab, run.software)[0]
        if not boxes:
            log.append(f"  {tab.name}: no setting to change.")
            return None, False
        prop, item, element, tooltip, number = boxes[0]
        device = run.values[prop.key][item.name]
        device = device[element] if element is not None else device
        value = item.min if cm.stored_value(item, item.min) != device else item.max
        read_message = cm.read_message(sum(p.readable for p in cm.settings_of(tab, run.product, run.software)))
        problems, _, line, _ = cv.try_limit(run, prop, item, tooltip, number, value, device, read_message)
        log.append(f"  {tab.name}: {prop.name} ({tooltip}):\n{line}")
        return prop.id, not problems
    saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
    marks = cv.mark_summary(run.config.marks())
    saved_one = cm.save_message([prop])
    log.append(f"  {tab.name}: {what}: Save \"{saved}\"" + (f" after {seconds:.2f} s" if seconds else "")
               + f"; marks {marks or 'none'}.")
    return prop.id, saved == saved_one and marks == {("tick", cm.SAVED_MARK): 1}


def main():
    row = Row(
        "OCT-006",
        "AICS never sends commands this firmware must not get",
        "Over connect, every view, Retrieve and one Save per tab, Clear heading offset and disconnect, the recording "
        "holds no frame with a forbidden id (0x0065, 0x001B, 0x001C, 0x2113, 0x1113, 0x1213, 0x0113, 0x0015, 0x0120, "
        "0x00A5, 0x01A5, 0x1163) and no read of 0x0075.",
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
        first = recorder.sessions.index(open_now[0]) if open_now else len(recorder.sessions)
        log.append(f"Sessions before AICS (the test's direct reads): {first}; AICS's session open: {bool(open_now)}.")

        # 1. every view
        close_all_views(run.window)
        not_opened = []
        for title in VIEW_TITLES:
            if open_view(run.window, title) is None:
                not_opened.append(title)
            close_all_views(run.window)
        log.append(f"Views opened one at a time: {len(VIEW_TITLES) - len(not_opened)} of {len(VIEW_TITLES)}"
                   + (f"; not opened: {not_opened}" if not_opened else "") + ".")

        # 2. Retrieve every tab
        if cv.open_configuration(run.window) is None:
            raise RuntimeError("Configuration did not open again")
        run.config = cv.ConfigWindow(run.window)
        tabs = [tab for tab in cm.tabs(run.product, run.software) if cm.settings_of(tab, run.product, run.software)]
        not_read = []
        for tab in tabs:
            run.config.select_tab(tab.name)
            retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
            if not retrieved.startswith("Read "):
                not_read.append(f"{tab.name}: \"{retrieved}\"")
        log.append(f"Retrieve on {len(tabs)} tabs: " + ("all read." if not not_read else f"not read: {not_read}."))

        # 3. one change per tab
        log.append("One change per tab:")
        written, not_confirmed = [], []
        for tab in tabs:
            run.config.select_tab(tab.name)
            property_id, confirmed = save_one_change(run, tab, log)
            if property_id is not None:
                written.append(property_id)
            if not confirmed:
                not_confirmed.append(tab.name)

        # 4. Clear heading offset
        command_id, command_text = run_command(run, log)
        written.append(command_id)

        # 5. Disconnect
        seconds, _ = disconnect(run.window)
        deadline = time.monotonic() + CLOSE_WAIT
        while recorder.open_sessions() and time.monotonic() < deadline:
            time.sleep(0.1)
        recorder.stop()
        log.append(f"Disconnect: \"Disconnected\" after {seconds:.2f} s." if seconds is not None
                   else "Disconnect: \"Disconnected\" not seen.")

        sessions = recorder.sessions[first:]
        frames, stray = [], 0
        for session in sessions:
            found, discarded, left = split_frames(bytes(session.sent))
            frames += found
            stray += discarded + left
        reads = Counter(read_target(frame) for frame in frames if read_target(frame) is not None)
        writes = Counter(frame_id(frame) for frame in frames if read_target(frame) is None)
        log.append(f"AICS sessions: {len(sessions)}; bytes sent {sum(len(s.sent) for s in sessions)}, received "
                   f"{sum(s.received for s in sessions)}; frames {len(frames)} ({sum(reads.values())} reads of "
                   f"{len(reads)} ids, {sum(writes.values())} writes of {len(writes)} ids); bytes outside frames "
                   f"{stray}.")
        log.append("Reads: " + ", ".join(f"0x{key:04X} x{count}" for key, count in sorted(reads.items())) + ".")
        log.append("Writes: " + ", ".join(f"0x{key:04X} x{count}" for key, count in sorted(writes.items())) + ".")
        forbidden = [f"{kind} 0x{key:04X} x{count} ({FORBIDDEN[key]})" for kind, counter in (("write", writes),
                                                                                         ("read", reads))
                     for key, count in sorted(counter.items()) if key in FORBIDDEN]
        missing = [f"0x{key:04X}" for key in written if writes[key] == 0]
        if forbidden:
            log.append("Forbidden ids sent:\n  " + "\n  ".join(forbidden))
        log.append(f"0x0075 (WMM): read {reads[WMM]} times, written {writes[WMM]} times (no WMM Send in these "
                   "steps).")
        checks = {
            "the recording holds AICS's session and every byte it sent splits into whole frames": (
                bool(sessions) and bool(frames) and stray == 0),
            "the recording holds the write of every Save and of Clear heading offset ("
            + ", ".join(f"0x{key:04X}" for key in written) + ")": not missing,
            "no frame AICS sent has a forbidden id, written or read (0x0065, 0x001B, 0x001C, 0x2113, 0x1113, 0x1213, "
            "0x0113, 0x0015, 0x0120, 0x00A5, 0x01A5, 0x1163)": bool(frames) and not forbidden,
            "0x0075 (WMM) is never read": bool(frames) and reads[WMM] == 0,
            f"every step was done: {len(VIEW_TITLES)} views opened, {len(tabs)} tabs read, a confirmed Save per tab, "
            f"\"{DONE}\", \"Disconnected\"": (
                not not_opened and not not_read and not not_confirmed and command_text == DONE
                and seconds is not None),
        }
        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if not passed:
            row.remarks = "Failed: " + "; ".join(name for name, ok in checks.items() if not ok)
            if not_opened or not_read or not_confirmed:
                row.remarks += f" (views not opened {not_opened}, tabs not read {not_read}, not confirmed " \
                               f"{not_confirmed})"
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        row.fail("Test did not complete.", "\n\n".join(log + [fatal_error, traceback.format_exc()]))
    finally:
        try:
            write_rows({row.test_case_id: row}, fatal_error)
        finally:
            recorder.stop()
            if run is not None:
                run.close()
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
