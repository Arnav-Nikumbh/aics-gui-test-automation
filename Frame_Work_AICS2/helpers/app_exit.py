"""Closing AICS v2 the way a user does: the window's close request, the exit question, OK (GEN-080, GEN-004, GEN-006).

Closing the main window (its title bar X) makes AICS ask "Do you want to close application?" in an Alert titled
"Aeron INS Connect Suite" (AicsApplication.confirmExit), a top-level window without an owner. AICS asks inside the
close request with showAndWait, so a synchronous close call would not return while the question is open: the close is
a posted WM_CLOSE. UIA Invoke on the question's OK / Cancel works. After OK java ends in about 0.7 s (2026-12-11).
"""

import ctypes
import time

import win32con
import win32gui

from Frame_Work_AICS2.helpers.dialogs import DIALOG_OPEN_TIMEOUT, find_dialog, in_title_bar
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.ui_find import find, snapshot, wait_until

EXIT_TITLE = "Aeron INS Connect Suite"
EXIT_QUESTION = "Do you want to close application?"
EXIT_TIMEOUT = 10  # s: from pressing OK to the java process having ended
SYNCHRONIZE = 0x00100000


def request_close(window):
    """Post WM_CLOSE to the main window, as its title bar X does (returns at once)."""
    win32gui.PostMessage(window.handle, win32con.WM_CLOSE, 0, 0)


def wait_for_exit_question(window, process_id, timeout=DIALOG_OPEN_TIMEOUT):
    """The open exit question dialog, or None if it does not appear within ``timeout`` s."""
    return wait_until(lambda: find_dialog(window, process_id, EXIT_TITLE), timeout)


def press_in_dialog(dialog, name):
    """Invoke the dialog's own button ``name`` (not its title bar's Close)."""
    buttons = [item for item in find(snapshot(dialog), control_type="Button", name=name)
               if not in_title_bar(item.control)]
    if len(buttons) != 1:
        raise RuntimeError(f"{len(buttons)} \"{name}\" buttons in the dialog")
    buttons[0].control.invoke()


def process_ended(process_id, timeout):
    """Seconds until the process ended (0 if it was already gone), or None if it still runs after ``timeout`` s."""
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(SYNCHRONIZE, False, process_id)
    if not handle:
        return 0.0
    try:
        start = time.monotonic()
        if kernel32.WaitForSingleObject(handle, int(timeout * 1000)) == 0:  # WAIT_OBJECT_0
            return time.monotonic() - start
        return None
    finally:
        kernel32.CloseHandle(handle)


def exit_with_ok(running):
    """Close the window, answer the exit question with OK and wait for java to end. Return the seconds from OK to the
    end; RuntimeError if the question does not appear or java does not end within EXIT_TIMEOUT."""
    window, process_id = running.window, running.process_id
    request_close(window)
    dialog = wait_for_exit_question(window, process_id)
    if dialog is None:
        raise RuntimeError(f"No \"{EXIT_TITLE}\" question within {DIALOG_OPEN_TIMEOUT} s of closing the window")
    press_in_dialog(dialog, "OK")
    ended_in = process_ended(process_id, EXIT_TIMEOUT)
    if ended_in is None:
        raise RuntimeError(f"java still runs {EXIT_TIMEOUT} s after OK on the exit question")
    return ended_in


def restart_app(running, log):
    """Exit AICS with OK (exit_with_ok), clean up its launcher, start it again; return the new RunningApp."""
    ended_in = exit_with_ok(running)
    close_app(running)  # the run-app.ps1 PowerShell, if it is still there
    restarted = launch_app()
    log.append(f"Restart: java ended {ended_in:.1f} s after OK on the exit question; the new window was ready "
               f"{restarted.start_seconds:.1f} s after launch.")
    return restarted
