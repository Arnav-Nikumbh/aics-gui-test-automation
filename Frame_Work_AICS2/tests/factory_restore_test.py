"""GEN-063: Restore factory settings: No and Yes (simulator only).

Never run this against a device: on Octantis a factory restore erases user settings (workbook: never on hardware
without approval). The test refuses to start unless the port list shows the simulator (connection.connect checks it).
Setup: simulator for PRODUCT (OCT3-NS7700T) at 1 Hz; AICS connects and opens Configuration; one setting is changed and
saved first (Sensor tab, CHANGED_SETTING = CHANGED_TEXT).
Steps: Maintenance tab: click "Restore factory settings" (with the mouse: AICS asks inside the click with
showAndWait, so UIA Invoke would not return) and read the question; answer "No"; click again and answer "Yes"; watch
the button's message, the Configuration window and the status bar until AICS is connected again.
Expected (workbook GEN-063; CommandRow, Session.reconnectAfterRestart, descriptor maint.factoryRestore):
  - the question is a dialog titled "Restore factory settings" with the header "Restore factory settings", the text
    "Are you sure, you want to restore settings? All the custom settings will be deleted and device will restart with
    factory settings." (the descriptor's "confirm") and the buttons Yes and No only;
  - No closes it and sends nothing: no message beside the button, Configuration stays open, still connected;
  - Yes: the button's message shows "Sending..." (logged if too short to read) and no other text; then the status bar
    shows "Restore factory settings done: the device restarts, connecting again..." with "Disconnected", the
    Configuration window closes, and AICS connects again by itself about RESTART_WAIT (4 s) after disconnecting
    (between RECONNECT_MIN and RECONNECT_MAX s, connect time included).
The simulator only answers the command and keeps its stored values, so the reset itself is checked on hardware
(OCT-027); the changed setting's value after reconnecting is logged, not checked. A question text the screen shows
cut off is logged with a screenshot (AICS2 TEST REPORT/Logs/GEN-063/question.png), not failed.
Side effects: the simulator's CHANGED_SETTING changes; the simulator is stopped.
"""

import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_model as cm
from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.app_exit import press_in_dialog
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import DISCONNECTED, StatusBar, connected_text, describe_changes
from Frame_Work_AICS2.helpers.dialogs import (
    DIALOG_CLOSE_TIMEOUT, DIALOG_OPEN_TIMEOUT, find_dialog, in_title_bar, is_modal, owner_handle,
)
from Frame_Work_AICS2.helpers.log_files import test_folder
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import bring_to_front, find, snapshot, wait_until
from Frame_Work_AICS2.helpers.views import view_window_titles

PRODUCT = "OCT3-NS7700T"
SENSOR = "Sensor settings"
CHANGED_SETTING = "baro.offset"
CHANGED_TEXT = "12.5"
MAINTENANCE = "Maintenance"
COMMAND = "maint.factoryRestore"
SENDING = "Sending..."
RESTART_WAIT = 4.0  # s: CommandRow.RESTART_WAIT_MS
RECONNECT_MIN, RECONNECT_MAX = 3.8, 6.0  # s from "Disconnected" to "Connected · <product>"
WATCH_TIMEOUT = 20  # s: from Yes to connected again
SENDING_WATCH = 3  # s: reads of the button's message after Yes, until the Configuration window closes
REPAINT_SETTLE = 0.3  # s: after bringing the question to the front, before its screenshot


def command_button(run, name, items=None):
    found = [item for item in (items if items is not None else run.config.items())
             if item.kind == "Button" and item.name == name]
    return found[0] if found else None


def command_message(items, button):
    """The text right of the command button on its row (CommandRow's message label); "" when empty."""
    texts = [item for item in items if item.kind == "Text" and item.rect[0] >= button.rect[2] - 1
             and item.rect[1] <= button.middle[1] <= item.rect[3] and not cv.is_glyph(item.name)]
    return texts[-1].name if texts else ""


def ask(run, name):
    """Click the command button with the mouse and return the question dialog (or None)."""
    button = command_button(run, name)
    if button is None:
        raise RuntimeError(f"no \"{name}\" button")
    bring_to_front(run.window)
    button.wrapper().click_input()
    return wait_until(lambda: find_dialog(run.window, run.running.process_id, name), DIALOG_OPEN_TIMEOUT)


def read_dialog(dialog):
    """(texts once each, the dialog's own button names, texts the screen shows cut off: {full: cut})."""
    tree = snapshot(dialog)
    texts, cut = [], {}
    for item in find(tree, control_type="Text"):
        if not item.name or cv.is_glyph(item.name) or item.name in texts:
            continue
        whole = next((text for text in texts if item.name.endswith("...")
                      and text.startswith(item.name[:-3].rstrip())), None)
        if whole is not None:
            cut[whole] = item.name  # the inner Text of a label too small for its text
        else:
            texts.append(item.name)
    buttons = [item.name for item in find(tree, control_type="Button") if not in_title_bar(item.control)]
    return texts, buttons, cut


def main():
    row = Row(
        "GEN-063",
        "Restore factory settings: No and Yes",
        "The dialog \"Restore factory settings\" says \"Are you sure, you want to restore settings? All the custom "
        "settings will be deleted and device will restart with factory settings.\"; No sends nothing; Yes shows "
        "\"Sending...\", then \"Restore factory settings done: the device restarts, connecting again...\", the "
        "Configuration window closes and the app reconnects after about 4 s.",
    )
    run, log, fatal_error, checks = None, [], None, {}
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tabs = {tab.name: tab for tab in cm.tabs(run.product, run.software)}
        command = cm.property_by_key(run.product, COMMAND)
        confirm = command.node.get("confirm", "")
        done_text = f"{command.name} done: the device restarts, connecting again..."

        # Setup: one setting changed and saved.
        run.config.select_tab(SENSOR)
        inputs, _ = cv.control_inputs(run.config.items(), run.product, tabs[SENSOR], run.software, CHANGED_SETTING)
        cv.set_text([item for item in inputs if item.kind == "Edit"][0], CHANGED_TEXT)
        setup_text, _ = run.config.press_and_wait(cv.SAVE_TOOLTIP)
        log.append(f"Setup: {cm.property_by_key(run.product, CHANGED_SETTING).name} = {CHANGED_TEXT}: Save "
                   f"\"{setup_text}\".")

        # No
        run.config.select_tab(MAINTENANCE)
        dialog = ask(run, command.name)
        if dialog is None:
            raise RuntimeError(f"no \"{command.name}\" dialog within {DIALOG_OPEN_TIMEOUT} s of the click")
        texts, buttons, cut = read_dialog(dialog)
        log.append(f"Question: title \"{dialog.element_info.name}\"; texts {texts}; buttons {buttons}; owner "
                   f"{owner_handle(dialog)}, modal flag {is_modal(dialog)}.")
        if cut:
            picture = test_folder("GEN-063") / "question.png"
            dialog.set_focus()
            time.sleep(REPAINT_SETTLE)
            dialog.capture_as_image().save(picture)
            log.append("Observation: the question shows " + "; ".join(f"\"{shown}\" for \"{whole}\""
                                                                      for whole, shown in cut.items())
                       + f" (the label is too small for its text, so the user may not see the whole warning; "
                       f"possible AICS layout defect, not failed here). Screenshot: {picture}.")
        press_in_dialog(dialog, "No")
        closed = wait_until(lambda: find_dialog(run.window, run.running.process_id, command.name) is None,
                            DIALOG_CLOSE_TIMEOUT)
        time.sleep(1)  # anything sent would show "Sending..." within this time
        items = run.config.items()
        button = command_button(run, command.name, items)
        after_no = command_message(items, button) if button else None
        bar = StatusBar(run.window)
        link_after_no = bar.link_text()
        titles_after_no = view_window_titles(run.window)
        log.append(f"No: dialog closed {bool(closed)}; message beside the button \"{after_no}\"; link "
                   f"\"{link_after_no}\"; view windows {titles_after_no}.")

        # Yes
        dialog = ask(run, command.name)
        if dialog is None:
            raise RuntimeError(f"no \"{command.name}\" dialog within {DIALOG_OPEN_TIMEOUT} s of the second click")
        start = time.monotonic()
        press_in_dialog(dialog, "Yes")
        messages = []
        while time.monotonic() - start < SENDING_WATCH:
            items = run.config.items()
            if not items:
                break
            button = command_button(run, command.name, items)
            text = command_message(items, button) if button else ""
            if text and (not messages or messages[-1][1] != text):
                messages.append((time.monotonic() - start, text))
        window_closed_at = time.monotonic() - start
        seconds, changes = bar.watch(lambda texts: connected_text(PRODUCT) in texts, WATCH_TIMEOUT)
        offset = time.monotonic() - start - (seconds if seconds is not None else WATCH_TIMEOUT)
        changes = [(at + offset, texts, searching) for at, texts, searching in changes]
        done_at = next((at for at, texts, _ in changes if done_text in texts), None)
        disconnected_at = next((at for at, texts, _ in changes if DISCONNECTED in texts), None)
        connected_at = next((at for at, texts, _ in changes if connected_text(PRODUCT) in texts), None)
        titles_after = view_window_titles(run.window)
        log.append(f"Yes: messages beside the button {messages or 'none read'}; Configuration window gone after "
                   f"{window_closed_at:.2f} s; status bar from Yes:\n{describe_changes(changes)}\nview windows after "
                   f"reconnecting: {titles_after}.")
        reconnect = (connected_at - disconnected_at) if connected_at is not None and disconnected_at is not None \
            else None
        if reconnect is not None:
            log.append(f"Connected again {reconnect:.2f} s after \"{DISCONNECTED}\" (AICS waits {RESTART_WAIT:.0f} s, "
                       "then connects).")
        if not any(text == SENDING for _, text in messages):
            log.append(f"\"{SENDING}\" was not read: shown too briefly for the reads (one read of the window takes "
                       "0.1-0.3 s).")

        # After reconnecting: the simulator keeps its values (logged only).
        if cv.open_configuration(run.window) is not None:
            run.config = cv.ConfigWindow(run.window)
            run.config.select_tab(SENSOR)
            inputs, _ = cv.control_inputs(run.config.items(), run.product, tabs[SENSOR], run.software,
                                          CHANGED_SETTING)
            edits = [item for item in inputs or [] if item.kind == "Edit"]
            log.append(f"After reconnecting, {cm.property_by_key(run.product, CHANGED_SETTING).name} reads "
                       f"\"{edits[0].value if edits else None}\" (the simulator does not reset its stored values; the "
                       "reset itself is checked on hardware, OCT-027).")

        checks = {
            f"the question's title and header are \"{command.name}\"": (
                dialog is not None and texts[:1] == [command.name]),
            f"the question says \"{confirm}\" (the descriptor's confirm text)": confirm in texts and confirm == (
                "Are you sure, you want to restore settings? All the custom settings will be deleted and device will "
                "restart with factory settings."),
            "the question's buttons are Yes and No only": sorted(buttons) == ["No", "Yes"],
            "No closes the question and sends nothing (no message, Configuration open, still connected)": (
                bool(closed) and after_no == "" and link_after_no == connected_text(PRODUCT)
                and cv.VIEW in titles_after_no),
            f"Yes: the button's message shows nothing but \"{SENDING}\" before the window closes": (
                all(text == SENDING for _, text in messages)),
            f"Yes: the status bar shows \"{done_text}\" with \"{DISCONNECTED}\"": (
                done_at is not None and disconnected_at is not None),
            "Yes: the Configuration window closes": window_closed_at < SENDING_WATCH or cv.VIEW not in titles_after,
            f"AICS connects again by itself {RECONNECT_MIN}-{RECONNECT_MAX} s after disconnecting": (
                reconnect is not None and RECONNECT_MIN <= reconnect <= RECONNECT_MAX),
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
