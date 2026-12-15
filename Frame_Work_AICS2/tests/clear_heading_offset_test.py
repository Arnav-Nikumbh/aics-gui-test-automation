"""GEN-064: Clear heading offset - the question, No and Yes on every product (simulator).

Setup: one AICS session; for each of the 5 products in turn a simulator at 1 Hz, connect, Configuration open (the
previous product is disconnected and its simulator stopped first).
Steps per product: show the tab that holds the "Clear heading offset" command (from the descriptor's configTabs: the
Magnetometer tab on every product), click the button (with the mouse: AICS asks inside the click with showAndWait, so
UIA Invoke would not return) and read the question; answer "No"; click again and answer "Yes"; read the message beside
the button until it settles.
Expected (workbook GEN-064; CommandRow; the descriptor's command):
  - the question is a dialog titled "Clear heading offset" with the header "Clear heading offset", the text "Are you
    sure, you want to clear the heading offset?" (the descriptor's "confirm", = the workbook's) and the buttons Yes and
    No only;
  - No closes it and sends nothing: no message beside the button, Configuration stays open, still connected;
  - Yes: the message shows "Sending..." (logged if too short to read) and ends with "Clear heading offset done"
    within DONE_TIMEOUT; no command of this kind restarts the connection (afterWrite is not "reconnect" on any
    product), so Configuration stays open and AICS stays connected.
The simulator echoes the command, so a refused or unanswered command would show "Not done: ..." instead. Whether the
device really clears its offset is not visible on the simulator (hardware only). Question texts the screen shows cut
off are logged, not failed.
Side effects: none kept (the simulator only answers the command); each simulator is stopped.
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
from Frame_Work_AICS2.helpers.build_files import products
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import StatusBar, connected_text
from Frame_Work_AICS2.helpers.dialogs import DIALOG_CLOSE_TIMEOUT, find_dialog
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import wait_until
from Frame_Work_AICS2.helpers.views import view_window_titles

NAME = "Clear heading offset"
QUESTION = "Are you sure, you want to clear the heading offset?"
SENDING = "Sending..."
DONE = f"{NAME} done"
RECONNECT = "reconnect"
NO_SEND_WAIT = 1  # s after No: anything sent would show "Sending..." within this time
DONE_TIMEOUT = 10  # s from Yes to "Clear heading offset done"


def the_command(product):
    """The descriptor's command named NAME, or None."""
    return next((prop for prop in cm.properties(product) if cm.is_command(prop) and prop.name == NAME), None)


def tab_of(run, key):
    """The Configuration tab that holds the property ``key``, or None."""
    return next((tab for tab in cm.tabs(run.product, run.software)
                 if any(prop.key == key for prop in tab.properties)), None)


def check_product(run, log):
    """Ask, No, Yes on the current product; return its named checks."""
    name = run.product_name
    command = the_command(run.product)
    if command is None:
        return {f"{name}: the descriptor has a \"{NAME}\" command": False}
    tab = tab_of(run, command.key)
    if tab is None:
        return {f"{name}: a Configuration tab holds \"{NAME}\" ({command.key})": False}
    run.config.select_tab(tab.name, wait_read=bool(cm.settings_of(tab, run.product, run.software)))
    confirm = command.node.get("confirm", "")

    # No
    dialog = cv.ask_command(run, NAME)
    if dialog is None:
        return {f"{name}: a question opens within the time limit after the click": False}
    texts, buttons, cut = cv.read_question(dialog)
    log.append(f"  {tab.name}, command {command.key} (afterWrite {command.node.get('afterWrite')!r}): question "
               f"title \"{dialog.element_info.name}\", texts {texts}, buttons {buttons}.")
    if cut:
        log.append("  Observation: the question shows " + "; ".join(f"\"{shown}\" for \"{whole}\""
                                                                   for whole, shown in cut.items()) + ".")
    title = dialog.element_info.name
    press_in_dialog(dialog, "No")
    closed = wait_until(lambda: find_dialog(run.window, run.running.process_id, NAME) is None, DIALOG_CLOSE_TIMEOUT)
    time.sleep(NO_SEND_WAIT)
    items = run.config.items()
    button = cv.command_button(items, NAME)
    after_no = cv.command_message(items, button) if button else None
    link_after_no = StatusBar(run.window).link_text()
    titles_after_no = view_window_titles(run.window)
    log.append(f"  No: dialog closed {bool(closed)}; message beside the button \"{after_no}\"; link "
               f"\"{link_after_no}\"; view windows {titles_after_no}.")

    # Yes
    dialog = cv.ask_command(run, NAME)
    if dialog is None:
        return {f"{name}: a question opens again after the second click": False}
    start = time.monotonic()
    press_in_dialog(dialog, "Yes")
    messages = []
    while time.monotonic() - start < DONE_TIMEOUT:
        items = run.config.items()
        button = cv.command_button(items, NAME)
        text = cv.command_message(items, button) if button else ""
        if text and (not messages or messages[-1][1] != text):
            messages.append((round(time.monotonic() - start, 2), text))
        if text and text != SENDING:
            break
    link_after_yes = StatusBar(run.window).link_text()
    titles_after_yes = view_window_titles(run.window)
    log.append(f"  Yes: messages beside the button (s after Yes) {messages or 'none read'}; link "
               f"\"{link_after_yes}\"; view windows {titles_after_yes}.")
    if not any(text == SENDING for _, text in messages):
        log.append(f"  \"{SENDING}\" was not read: shown too briefly for the reads (0.1-0.3 s each).")
    if command.node.get("afterWrite") == "restart":
        log.append(f"  Observation: the descriptor says this command needs a restart (afterWrite \"restart\"; help "
                   f"{command.node.get('help')!r}), but the message only says \"{DONE}\": CommandRow tells the user "
                   "to restart only for \"reconnect\" commands (a Save adds \"Restart the device to use the new "
                   "settings.\"). Not failed; raise with the team.")
    last = messages[-1][1] if messages else ""
    connected = connected_text(name)
    return {
        f"{name}: the question's title and header are \"{NAME}\"": title == NAME and texts[:1] == [NAME],
        f"{name}: the question says \"{QUESTION}\" (the descriptor's confirm text)": (
            confirm == QUESTION and QUESTION in texts),
        f"{name}: the question's buttons are Yes and No only": sorted(buttons) == ["No", "Yes"],
        f"{name}: No closes the question and sends nothing (no message, Configuration open, still connected)": (
            bool(closed) and after_no == "" and link_after_no == connected and cv.VIEW in titles_after_no),
        f"{name}: Yes ends with \"{DONE}\" within {DONE_TIMEOUT} s, with nothing but \"{SENDING}\" before": (
            last == DONE and all(text == SENDING for _, text in messages[:-1])),
        f"{name}: after Yes AICS stays connected with Configuration open (the command does not restart the link)": (
            command.node.get("afterWrite") != RECONNECT and link_after_yes == connected
            and cv.VIEW in titles_after_yes),
    }


def main():
    row = Row(
        "GEN-064",
        "Clear heading offset",
        "On every product the dialog asks \"Are you sure, you want to clear the heading offset?\" with Yes and No; No "
        "sends nothing; Yes ends with \"Clear heading offset done\".",
    )
    run, log, fatal_error, checks = None, [], None, {}
    try:
        names = list(products())
        try:
            run = cv.start_run(names[0], log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        for index, name in enumerate(names):
            if index:
                cv.switch_product(run, name, log)
            checks.update(check_product(run, log))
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
