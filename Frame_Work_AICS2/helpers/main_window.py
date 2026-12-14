"""The AICS v2 main window: waiting for the start screen, the sidebar (expanded or collapsed) and the theme.

Shared by the tests that begin on the start screen (GEN-001, GEN-002) and by GEN-004 / GEN-006.

Sidebar (Sidebar.applyCollapsed, measured 2026-12-11): expanded, each view button is 267 px wide (248 before display
scaling) with two child Texts, its icon and its title, and the six section headings are shown; collapsed, the
buttons are 52 px wide (68) with only the icon Text, keep their names, and the headings leave the tree.
Theme (TopBar.updateThemeButton): the icon-only theme button's tooltip says which theme it switches to.
"""

import time

from PIL import Image, ImageGrab

from Frame_Work_AICS2.helpers.ui_find import bring_to_front, find, is_shown, name_of, snapshot, wait_until
from Frame_Work_AICS2.helpers.view_catalog import SECTIONS, VIEW_TITLES

SIDEBAR_TOGGLE_TOOLTIP = "Show or hide the names in the sidebar."

START_SCREEN_TIMEOUT = 15  # s: from the window being ready to the Connect button being shown
SIDEBAR_EXPAND_TIMEOUT = 5  # s: headings shown after the sidebar button is pressed
ANGLE_UNIT_TOOLTIPS = {"deg": "Show angles and angular rates in degrees.",
                       "rad": "Show angles and angular rates in radians."}  # TopBar.angleUnitSwitch
THEME_TOOLTIPS = {"LIGHT": "Switch to the dark theme.", "DARK": "Switch to the light theme."}  # tooltip per theme
# The colours of large areas per theme (theme-light.css / theme-dark.css: -aics-background, -aics-surface,
# -aics-sidebar); the window's most common colour is one of them.
THEME_COLOURS = {"LIGHT": ("#F3F5F8", "#FFFFFF"), "DARK": ("#0B1120", "#111827", "#0E1525")}
ELLIPSIS = "..."  # JavaFX's default text overrun string
REPAINT_SETTLE = 0.3  # s: after bringing the window to the front, before reading its pixels


def connect_button_shown(window):
    return [button for button in window.descendants(control_type="Button")
            if name_of(button) == "Connect" and is_shown(button)]


def heading_shown(window):
    return [text for text in window.descendants(control_type="Text")
            if name_of(text) in SECTIONS and is_shown(text)]


def expand_sidebar_if_collapsed(window, log):
    """Press the sidebar button if no section heading is shown (collapsed sidebar, remembered by AICS)."""
    if heading_shown(window):
        return
    toggles = find(snapshot(window), control_type="Button", help=SIDEBAR_TOGGLE_TOOLTIP)
    if len(toggles) != 1:
        log.append(f"No sidebar heading is shown, and {len(toggles)} buttons have the tooltip "
                   f"\"{SIDEBAR_TOGGLE_TOOLTIP}\", so the sidebar was left as it is.")
        return
    bring_to_front(window)
    toggles[0].control.invoke()
    expanded = wait_until(lambda: heading_shown(window), SIDEBAR_EXPAND_TIMEOUT)
    log.append("The sidebar started collapsed (remembered from an earlier run); pressed the sidebar button: "
               + ("headings shown." if expanded else f"still no heading after {SIDEBAR_EXPAND_TIMEOUT} s."))


def wait_for_start_screen(window, log):
    """Wait for the "Connect" button, then expand the sidebar if needed; anything unexpected is added to ``log``."""
    if not wait_until(lambda: connect_button_shown(window), START_SCREEN_TIMEOUT):
        log.append(f"No \"Connect\" button shown {START_SCREEN_TIMEOUT} s after the window was ready.")
    expand_sidebar_if_collapsed(window, log)


def theme_button(window):
    """The theme button (found by one of its two tooltips)."""
    found = [item for item in find(snapshot(window), control_type="Button") if item.help in THEME_TOOLTIPS.values()]
    if len(found) != 1:
        raise RuntimeError(f"{len(found)} buttons with a theme tooltip {list(THEME_TOOLTIPS.values())}")
    return found[0]


def shown_theme(window):
    """(theme the tooltip says is active, "LIGHT" / "DARK", or None; the tooltip)."""
    tooltip = theme_button(window).help
    theme = next((name for name, text in THEME_TOOLTIPS.items() if text == tooltip), None)
    return theme, tooltip


def dominant_colour(window):
    """The most common colour of the window's pixels, as "#RRGGBB" (window brought to the front first)."""
    bring_to_front(window)
    time.sleep(REPAINT_SETTLE)  # let the window repaint after coming to the front
    rect = window.rectangle()
    image = ImageGrab.grab(bbox=(rect.left, rect.top, rect.right, rect.bottom), all_screens=True).convert("RGB")
    small = image.resize((max(1, image.width // 4), max(1, image.height // 4)), Image.NEAREST)
    count, (red, green, blue) = max(small.getcolors(small.width * small.height))
    return f"#{red:02X}{green:02X}{blue:02X}"


def theme_of_colour(colour):
    """"LIGHT" / "DARK" if ``colour`` is one of that theme's large-area colours, else None."""
    return next((name for name, colours in THEME_COLOURS.items() if colour in colours), None)


def shows_title(text, title):
    """True if a Text named ``text`` shows ``title``: in full, or cut off by JavaFX with "..." (the sidebar shows
    "External Aiding Simul..." on a 1920x1080 screen)."""
    return text == title or (text.endswith(ELLIPSIS) and len(text) > len(ELLIPSIS)
                             and title.startswith(text[:-len(ELLIPSIS)]))


def sidebar_state(window):
    """{"headings": section headings shown, "buttons": view buttons found by name, "widths": (narrowest, widest),
    "titled": views whose button has a child Text showing its title (shows_title), "cut_off": {view: text} of those
    whose title is cut off}."""
    seen = snapshot(window)
    buttons = [item for item in find(seen, control_type="Button") if item.name in VIEW_TITLES]
    widths = [item.control.rectangle().width() for item in buttons]
    titled, cut_off = [], {}
    for item in buttons:
        texts = [name_of(child) for child in item.control.children()
                 if child.element_info.control_type == "Text" and shows_title(name_of(child), item.name)]
        if texts:
            titled.append(item.name)
            if item.name not in texts:
                cut_off[item.name] = texts[0]
    headings = sorted({item.name for item in find(seen, control_type="Text", shown_only=True)
                       if item.name in SECTIONS})
    return {"headings": headings, "buttons": len(buttons), "widths": (min(widths, default=0), max(widths, default=0)),
            "titled": titled, "cut_off": cut_off}


def press_sidebar_toggle(window):
    toggles = find(snapshot(window), control_type="Button", help=SIDEBAR_TOGGLE_TOOLTIP)
    if len(toggles) != 1:
        raise RuntimeError(f"{len(toggles)} buttons with the tooltip \"{SIDEBAR_TOGGLE_TOOLTIP}\"")
    bring_to_front(window)
    toggles[0].control.invoke()


def angle_unit_buttons(window):
    """{"deg": control, "rad": control}: the two toggle buttons of the angle unit switch (by Name and tooltip)."""
    seen = find(snapshot(window), control_type="Button")
    found = {}
    for unit, tooltip in ANGLE_UNIT_TOOLTIPS.items():
        buttons = [item.control for item in seen if item.name == unit and item.help == tooltip]
        if len(buttons) != 1:
            raise RuntimeError(f"{len(buttons)} \"{unit}\" buttons with the tooltip \"{tooltip}\"")
        found[unit] = buttons[0]
    return found


def selected_angle_units(buttons):
    """The units whose toggle button is on (UIA Toggle pattern; one is expected)."""
    return [unit for unit, control in buttons.items() if control.iface_toggle.CurrentToggleState == 1]


def press_angle_unit(window, buttons, unit):
    """Press the "deg" or "rad" toggle button (UIA Toggle pattern, as a click)."""
    bring_to_front(window)
    buttons[unit].iface_toggle.Toggle()
