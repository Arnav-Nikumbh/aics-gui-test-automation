"""The native Windows "Open" dialog that a JavaFX FileChooser shows (Logging & CSV Export's Choose...).

The dialog is a Win32 window of class #32770 owned by the AICS process; UIA shows it poorly, so it is driven with the
Win32 backend as in v1 (Frame_Work_PLX3N/helpers/log_csv.py): the path is typed into the File name box and the dialog
is told IDOK, which opens that file whatever folder the dialog shows. The button that opens it is clicked with the
mouse, window in front: FileChooser.showOpenDialog runs a nested event loop, so a UIA Invoke on the button would not
return until the dialog closes (as About, GEN-003).
"""

import time

import win32con
import win32gui
from pywinauto import Desktop

from Frame_Work_AICS2.helpers.ui_find import bring_to_front

DIALOG_TIMEOUT = 10  # s: from the click to the dialog being shown (1.1 s measured)
CLOSE_TIMEOUT = 5  # s: from IDOK to the dialog being gone (0.5 s measured)


def find_dialog(process_id, title):
    """The handle of the process's #32770 dialog titled ``title``, or None."""
    for candidate in Desktop(backend="win32").windows(class_name="#32770", process=process_id):
        if candidate.window_text() == title:
            return candidate.handle
    return None


def open_dialog(window, process_id, button, title, timeout=DIALOG_TIMEOUT):
    """Click ``button`` (window in front) and wait for the dialog; return its handle, or None."""
    bring_to_front(window)
    button.click_input()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        handle = find_dialog(process_id, title)
        if handle:
            return handle
        time.sleep(0.2)
    return None


def choose_file(handle, path, timeout=CLOSE_TIMEOUT):
    """Type ``path`` into the dialog's File name box and press Open (IDOK); True once the dialog is gone."""
    dialog = Desktop(backend="win32").window(handle=handle)
    dialog.child_window(class_name="ComboBoxEx32").child_window(class_name="Edit").set_edit_text(str(path))
    win32gui.PostMessage(handle, win32con.WM_COMMAND, win32con.IDOK, 0)
    deadline = time.monotonic() + timeout
    while win32gui.IsWindow(handle) and time.monotonic() < deadline:
        time.sleep(0.1)
    return not win32gui.IsWindow(handle)


def cancel_dialog(handle):
    """Close the dialog without choosing (IDCANCEL), e.g. in a test's clean-up."""
    if handle and win32gui.IsWindow(handle):
        win32gui.PostMessage(handle, win32con.WM_COMMAND, win32con.IDCANCEL, 0)
