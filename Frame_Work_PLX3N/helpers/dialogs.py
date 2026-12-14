"""Find and dismiss the GUI's dialogs (JavaFX alerts are top-level windows of the GUI's process)."""

import time


def _open_dialogs(app, main_window):
    found = []
    for window in app.windows():
        try:
            if window.handle != main_window.handle and window.is_visible():
                found.append(window)
        except Exception:
            continue
    return found


def _message(dialog):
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


def dismiss_dialog(app, main_window, title_parts, timeout=5, button="OK"):
    """Wait for a dialog whose title contains one of ``title_parts``, press its button.

    Returns ``(title, message)``, or None if no such dialog appeared in ``timeout`` seconds.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for dialog in _open_dialogs(app, main_window):
            title = (dialog.window_text() or "").strip()
            if not any(part.casefold() in title.casefold() for part in title_parts):
                continue
            message = _message(dialog)
            pressed = next(
                (
                    item
                    for item in dialog.descendants(control_type="Button")
                    if (item.window_text() or "").strip().casefold() == button.casefold()
                    and item.is_visible()
                    and item.is_enabled()
                ),
                None,
            )
            if pressed is None:
                raise RuntimeError(f"The dialog '{title}' has no enabled '{button}' button.")
            try:
                dialog.set_focus()
            except Exception:
                pass
            pressed.click_input()
            time.sleep(0.3)
            return title, message
        time.sleep(0.1)
    return None
