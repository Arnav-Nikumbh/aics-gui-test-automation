"""Find, open and close the GUI's views (title panes), toolbar buttons and
View > Show windows entries."""

import time

from pywinauto import mouse

from Frame_Work_PLX3N.helpers.ui_helpers import help_text


def _localized_type(control):
    try:
        return (control.element_info.element.CurrentLocalizedControlType or "").strip()
    except Exception:
        return ""


def title_panes(window):
    """Every open view's title pane."""
    return [
        control
        for control in window.descendants(control_type="Group")
        if _localized_type(control).casefold() == "title pane"
    ]


def open_pane_help_texts(window):
    """The pane help texts of the views that are open now."""
    return {help_text(pane) for pane in title_panes(window) if help_text(pane)}


def wait_for_new_view(window, previous_help_texts, timeout=8):
    """Wait for a view that was not open before; return ``(pane, its help text)``."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        panes = [
            pane
            for pane in title_panes(window)
            if help_text(pane) and help_text(pane) not in previous_help_texts
        ]
        if panes:
            return panes[0], help_text(panes[0])
        time.sleep(0.15)
    raise TimeoutError("No new title pane with a readable HelpText appeared.")


def wait_for_view_closed(window, pane_help_text, timeout=5):
    """Wait until no title pane has ``pane_help_text``; True if the view closed in time."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not any(help_text(pane) == pane_help_text for pane in title_panes(window)):
            return True
        time.sleep(0.15)
    return False


def open_view(window, toolbar_help_text, pane_help_text, timeout=10):
    """Open a view with its toolbar button and return its title pane."""
    for pane in title_panes(window):
        if help_text(pane) == pane_help_text:
            return pane  # already open
    button = toolbar_buttons(window).get(toolbar_help_text)
    if button is None:
        raise LookupError(f"No visible toolbar button (HelpText {toolbar_help_text!r}).")
    if not button.is_enabled():
        raise RuntimeError(f"The toolbar button {toolbar_help_text!r} is disabled.")
    try:
        window.set_focus()
    except Exception:
        pass
    button.click_input()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for pane in title_panes(window):
            if help_text(pane) == pane_help_text:
                return pane
        time.sleep(0.15)
    raise TimeoutError(
        f"The view '{pane_help_text}' did not open; views open: {sorted(open_pane_help_texts(window))}."
    )


def _close_button(pane):
    return next(
        (
            button
            for button in pane.descendants(control_type="Button")
            if help_text(button).casefold() == "close"
            and button.is_visible()
            and button.is_enabled()
        ),
        None,
    )


def close_view_pane(window, pane, pane_help_text, timeout=5):
    """Close a view with its title pane's Close button."""
    deadline = time.monotonic() + timeout
    close_button = None
    while time.monotonic() < deadline:
        close_button = _close_button(pane)
        if close_button is not None:
            break
        time.sleep(0.1)
    if close_button is None:
        raise TimeoutError(f"Title pane '{pane_help_text}' has no enabled close button.")

    def pane_still_open():
        return any(help_text(item) == pane_help_text for item in title_panes(window))

    # JavaFX title-pane buttons do not reliably respond to UIA Invoke; use a
    # real mouse click.
    close_button.click_input()
    deadline = time.monotonic() + 0.6
    while time.monotonic() < deadline:
        if not pane_still_open():
            return
        time.sleep(0.1)

    # If the first click landed before the title-pane controls were active,
    # reveal the button and click once more.
    pane = next((item for item in title_panes(window) if help_text(item) == pane_help_text), pane)
    close_button = _close_button(pane)
    if close_button is not None:
        rect = close_button.rectangle()
        close_button.move_mouse_input(
            coords=((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2),
            absolute=True,
        )
        time.sleep(0.3)
        close_button.click_input()

    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        if not pane_still_open():
            return
        time.sleep(0.1)
    raise TimeoutError(f"Title pane '{pane_help_text}' remained open after clicking Close.")


DRAG_HOLD = 1.0  # seconds the title bar is held before the drag; a busy GUI drops a quicker one
DRAG_ATTEMPTS = 4
DRAG_TOLERANCE = 3  # pixels a view may end up from where it was sent


def settled_rectangle(pane, timeout=5, interval=0.1):
    """The pane's rectangle once two readings agree (a view that just opened is still being drawn)."""

    def bounds(rect):
        return rect.left, rect.top, rect.right, rect.bottom

    deadline = time.monotonic() + timeout
    rect = pane.rectangle()
    while time.monotonic() < deadline:
        time.sleep(interval)
        latest = pane.rectangle()
        if bounds(latest) == bounds(rect) and rect.width() > 0 and rect.height() > 0:
            return latest
        rect = latest
    return rect


def move_view_to(pane, left, top):
    """Drag a view by its title bar until its top-left corner is at ``(left, top)``; return its rectangle.

    The GUI must be in front. A drag the GUI dropped is repeated from where the view is now, holding longer.
    """
    rect = settled_rectangle(pane)
    for attempt in range(1, DRAG_ATTEMPTS + 1):
        if abs(rect.left - left) <= DRAG_TOLERANCE and abs(rect.top - top) <= DRAG_TOLERANCE:
            break
        start = ((rect.left + rect.right) // 2, rect.top + min(12, max(1, rect.height() // 4)))
        end = (start[0] + left - rect.left, start[1] + top - rect.top)
        mouse.press(button="left", coords=start)
        try:
            time.sleep(min(DRAG_HOLD * attempt, 3.0))
            mouse.move(coords=end)
        finally:
            mouse.release(button="left", coords=end)
        rect = settled_rectangle(pane)
    return rect


def toolbar_buttons(window):
    """``{help text: button}`` for every visible toolbar button."""
    buttons = {}
    for toolbar in window.descendants(control_type="ToolBar"):
        for button in toolbar.descendants(control_type="Button"):
            try:
                text = help_text(button)
                if text and button.is_visible():
                    buttons[text] = button
            except Exception:
                continue
    return buttons


def visible_toolbar_button_labels(window, ignored_names=()):
    """Help text of every visible toolbar button, or a placeholder if it has none.

    Buttons without help text whose name is in ``ignored_names`` are left out.
    """
    labels = []
    for toolbar in window.descendants(control_type="ToolBar"):
        for button in toolbar.descendants(control_type="Button"):
            try:
                if not button.is_visible():
                    continue
                if not help_text(button) and button.window_text() in ignored_names:
                    continue
                labels.append(help_text(button) or f"(no help text, name {button.window_text()!r})")
            except Exception:
                continue
    return labels


def open_show_windows(window):
    """Open View > Show windows and read its entries.

    Returns ``(view_menu, show_windows_center, entries)``; ``entries`` maps each
    view's menu name to ``{"center": (x, y), "enabled": bool}``. The menu is
    left open.
    """
    view_menu = window.child_window(title="View", control_type="MenuItem")
    view_menu.click_input()
    parent = window.child_window(title="Show windows", control_type="MenuItem")
    parent.wait("visible enabled ready", timeout=5)
    rect = parent.rectangle()
    show_windows_center = ((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
    mouse.move(coords=show_windows_center)
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        items = [
            item
            for item in window.descendants(control_type="MenuItem")
            if (item.window_text() or "").strip().endswith(" View") and item.is_visible()
        ]
        if items:
            entries = {}
            for item in items:
                item_rect = item.rectangle()
                entries[(item.window_text() or "").strip()] = {
                    "center": (
                        (item_rect.left + item_rect.right) // 2,
                        (item_rect.top + item_rect.bottom) // 2,
                    ),
                    "enabled": item.is_enabled(),
                }
            return view_menu, show_windows_center, entries
        time.sleep(0.1)
    raise TimeoutError("No entries appeared under View > Show windows.")


def dismiss_firmware_popup(app, main_window, timeout=4):
    """Dismiss the small alert the Firmware Update View shows before it can be closed."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            popups = [
                candidate
                for candidate in app.windows()
                if candidate.handle != main_window.handle
                and candidate.is_visible()
                and (candidate.window_text() or "").strip().casefold() == "alert"
            ]
        except Exception:
            popups = []
        for popup in popups:
            ok_button = next(
                (
                    button
                    for button in popup.descendants(control_type="Button")
                    if (button.window_text() or "").strip().casefold() == "ok"
                    and button.is_visible()
                    and button.is_enabled()
                ),
                None,
            )
            if ok_button is None:
                raise RuntimeError("The Firmware Update Alert appeared, but its enabled OK button was not found.")
            ok_button.click_input()
            time.sleep(0.2)
            return "Firmware Update Alert dismissed using its OK button."
        time.sleep(0.1)
    return "No separate firmware popup appeared."
