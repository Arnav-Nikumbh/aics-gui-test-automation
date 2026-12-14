"""Reusable helpers for inspecting UI Automation controls."""

import ctypes
import time
from ctypes import wintypes


def find_toolbar_button_by_help_text(window, help_text):
    """Return the first toolbar button with the requested UIA help text."""
    for toolbar in window.descendants(control_type="ToolBar"):
        for button in toolbar.descendants(control_type="Button"):
            try:
                button_help_text = button.element_info.element.CurrentHelpText or ""
            except Exception:
                continue
            if button_help_text.strip() == help_text:
                return button
    return None


def help_text(control):
    """Return a control's UIA help text, or an empty string."""
    try:
        return (control.element_info.element.CurrentHelpText or "").strip()
    except Exception:
        return ""


def dialogs(app, main_window):
    """Visible GUI windows other than the main window (JavaFX alerts are top-level)."""
    found = []
    for window in app.windows():
        try:
            if window.handle != main_window.handle and window.is_visible():
                found.append(window)
        except Exception:
            continue
    return found


def dialog_text(dialog):
    """The dialog's message: its labels, without the copies nested in labels and buttons."""
    texts = []
    for control in dialog.descendants(control_type="Text"):
        try:
            if control.parent().element_info.control_type in ("Text", "Button"):
                continue
            text = (control.window_text() or "").strip()
        except Exception:
            continue
        if text:
            texts.append(text)
    return " ".join(texts)


def wait_for_dialog(app, main_window, title, timeout=5):
    """Wait for a dialog whose title contains ``title``; return (dialog, title, text)."""
    deadline = time.monotonic() + timeout
    titles = []
    while time.monotonic() < deadline:
        titles = []
        for dialog in dialogs(app, main_window):
            name = (dialog.window_text() or "").strip()
            titles.append(name)
            if title.casefold() in name.casefold():
                return dialog, name, dialog_text(dialog)
        time.sleep(0.1)
    raise TimeoutError(f"No dialog titled {title!r} appeared (open windows: {titles}).")


def dialog_buttons(dialog):
    """Return ``{label: enabled}`` for the dialog's labelled buttons."""
    buttons = {}
    for button in dialog.descendants(control_type="Button"):
        try:
            label = (button.window_text() or "").strip()
            if label:
                buttons[label] = button.is_enabled()
        except Exception:
            continue
    return buttons


def press_dialog_button(dialog, label="OK"):
    for button in dialog.descendants(control_type="Button"):
        if (button.window_text() or "").strip().casefold() == label.casefold():
            try:
                dialog.set_focus()
            except Exception:
                pass
            button.click_input()
            return
    raise LookupError(f"The dialog has no {label!r} button.")


def work_area():
    """The screen area free of the taskbar as ``(left, top, right, bottom)``."""
    rect = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)  # SPI_GETWORKAREA
    return rect.left, rect.top, rect.right, rect.bottom


def visible_frame(window):
    """A window's visible bounds ``(left, top, right, bottom)``.

    Windows 11 windows have invisible resize borders, so ``window.rectangle()``
    is a few pixels larger than what is drawn.
    """
    rect = wintypes.RECT()
    result = ctypes.windll.dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(window.handle), 9, ctypes.byref(rect), ctypes.sizeof(rect)  # DWMWA_EXTENDED_FRAME_BOUNDS
    )
    if result != 0:
        fallback = window.rectangle()
        return fallback.left, fallback.top, fallback.right, fallback.bottom
    return rect.left, rect.top, rect.right, rect.bottom


_user32 = ctypes.windll.user32
_user32.MoveWindow.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.BOOL]
_user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]


def _move_window(window, left, top, width, height):
    _user32.MoveWindow(wintypes.HWND(window.handle), left, top, width, height, True)


def place_window(window, left, top, right, bottom):
    """Move and size a window so its visible frame fills the given box."""
    _user32.ShowWindow(wintypes.HWND(window.handle), 9)  # SW_RESTORE: a maximized window cannot be placed
    _move_window(window, left, top, right - left, bottom - top)
    time.sleep(0.3)
    # Grow the window by its invisible borders so the drawn part fills the box.
    rect = window.rectangle()
    frame_left, frame_top, frame_right, frame_bottom = visible_frame(window)
    new_left = left - (frame_left - rect.left)
    new_top = top - (frame_top - rect.top)
    new_right = right + (rect.right - frame_right)
    new_bottom = bottom + (rect.bottom - frame_bottom)
    _move_window(window, new_left, new_top, new_right - new_left, new_bottom - new_top)
    time.sleep(0.3)


def tile_side_by_side(left_window, right_window):
    """Put one window on the left half of the screen and the other on the right half.

    Returns ``(work_area, middle_x)``.
    """
    area = work_area()
    middle = (area[0] + area[2]) // 2
    place_window(left_window, area[0], area[1], middle, area[3])
    place_window(right_window, middle, area[1], area[2], area[3])
    return area, middle
