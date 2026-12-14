"""Dialogs of AICS v2: finding one, waiting for it to close, and whether it blocks the main window.

A JavaFX dialog with an owner (``Alert.initOwner``, e.g. Help > About) is a top-level window owned by the main window,
and UIA shows it as a Window control under the main window, not as a window of its own (seen 2026-12-10). A dialog
without an owner (the exit question, GEN-080) is a top-level window of the process. ``dialogs`` looks in both places.

Whether a modal dialog blocks the main window is asked from Windows (``takes_input``): while the About dialog was open,
UIA still reported the main window as enabled, and UIA Invoke on a main-window button still worked behind the dialog
(seen 2026-12-10), so only a mouse click shows what a user gets.
"""

import ctypes

from Frame_Work_AICS2.helpers.ui_find import name_of, process_windows

DIALOG_OPEN_TIMEOUT = 5  # s: from the action to the dialog being in the UI tree
DIALOG_CLOSE_TIMEOUT = 5  # s: from pressing its button to the dialog leaving the UI tree

GW_OWNER = 4  # Win32 GetWindow: the owner window


def dialogs(main_window, process_id):
    """The open dialogs: Window controls under the main window, then the process's other top-level windows."""
    owned = [child for child in main_window.children() if child.element_info.control_type == "Window"]
    others = [window for window in process_windows(process_id) if window.handle != main_window.handle]
    return owned + others


def find_dialog(main_window, process_id, title):
    """The open dialog with this exact title, or None."""
    found = [dialog for dialog in dialogs(main_window, process_id) if name_of(dialog) == title]
    return found[0] if found else None


def in_title_bar(control):
    """True if the control sits in a window's title bar (the native Close button, not a dialog button)."""
    node = control.parent()
    while node is not None:
        if node.element_info.control_type == "TitleBar":
            return True
        node = node.parent()
    return False


def is_modal(dialog):
    """The dialog's own modal flag (UIA Window pattern IsModal); None if it has no Window pattern."""
    try:
        return bool(dialog.iface_window.CurrentIsModal)
    except Exception:
        return None


def owner_handle(dialog):
    """Handle of the window that owns the dialog (Win32), 0 if it has no owner."""
    return ctypes.windll.user32.GetWindow(dialog.handle, GW_OWNER)


def is_foreground(window):
    """True if the window is the one in front (where a mouse click on it lands and keys go)."""
    return ctypes.windll.user32.GetForegroundWindow() == window.handle


def takes_input(window):
    """True if Windows lets the window take mouse and keyboard input (False while a modal dialog of it is open)."""
    return bool(ctypes.windll.user32.IsWindowEnabled(window.handle))
