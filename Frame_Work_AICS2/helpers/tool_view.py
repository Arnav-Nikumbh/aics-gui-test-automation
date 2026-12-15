"""Reading a tool view window (External Aiding Simulator, Distance Calculator, Magnetic Calibration, URFR,
Harmonisation) in one cached UIA call, as ``config_view.read_window`` reads Configuration.

Seen on the team PC (2026-12-15, OCT3-NS7700T with the simulator): after a view window's "Close this view." button
the tree lists its content and then the main window's status bar (link text "Connected · <product>", port, clock),
so a view's items end at the status bar's link text. A tool view's buttons are Buttons named by their text (Start,
Stop, ...; the aiding Start / Stop is a ToggleButton: Toggle pattern), its inputs Edits with the range as tooltip,
and its message a Label right of the buttons whose tooltip is its whole text once set.

The calibration views (Magnetic Calibration, URFR, Harmonisation) have an action line (CompactParts.actionLine)
instead: a hint Label (no tooltip, shown only while the message is empty) and the message Label (tooltip bound to its
text) left of the buttons, so the message is the tooltip of a Text left of the first button (``action_message``).
Their questions are Alerts without a title of their own, found by a text (``question_with``).
"""

from Frame_Work_AICS2.helpers.config_view import read_question, read_window
from Frame_Work_AICS2.helpers.dialogs import dialogs
from Frame_Work_AICS2.helpers.ui_find import bring_to_front, is_glyph, scroll_into_view

LINK_TEXTS = ("Connected", "Disconnected", "Connecting")  # StatusBar link text: the first item after a view window


def view_items(window, title):
    """The elements of the view window titled ``title``, in tree order, up to the status bar."""
    items = read_window(window, title)
    for index, item in enumerate(items):
        if item.kind == "Text" and item.name.startswith(LINK_TEXTS):
            return items[:index]
    return items


def message_beside(items, button):
    """The message Label right of ``button`` on its row: its tooltip (the whole text) if it has one, else its text;
    "" when empty."""
    row = [item for item in items if item.kind == "Text" and item.rect[0] >= button.rect[2] - 1
           and item.rect[1] <= button.middle[1] <= item.rect[3] and not is_glyph(item.name)]
    with_help = [item.help for item in row if item.help]
    if with_help:
        return with_help[-1]
    return row[-1].name if row else ""


def action_message(items, first_button):
    """The message of an action line: the tooltip (whole text) of the Label left of ``first_button`` on its row; ""
    while the hint is shown."""
    row = [item for item in items if item.kind == "Text" and item.rect[2] <= first_button.rect[0] + 1
           and item.rect[1] <= first_button.middle[1] <= item.rect[3] and not is_glyph(item.name)]
    with_help = [item.help for item in row if item.help]
    return with_help[-1] if with_help else ""


def click(window, item):
    """Click a button with the mouse (window in front, scrolled into view): for a button whose action asks a question
    with showAndWait, where UIA Invoke would not return."""
    control = item.wrapper()
    bring_to_front(window)
    scroll_into_view(control)
    control.click_input()


def question_with(window, process_id, text):
    """(dialog, texts, buttons) of the open dialog that shows ``text``, or None."""
    for dialog in dialogs(window, process_id):
        texts, buttons, _ = read_question(dialog)
        if text in texts:
            return dialog, texts, buttons
    return None


def buttons_named(items, name):
    return [item for item in items if item.kind == "Button" and item.name == name]


def button_named(items, name):
    """The one Button named ``name``; RuntimeError if there is not exactly one."""
    found = buttons_named(items, name)
    if len(found) != 1:
        raise RuntimeError(f"{len(found)} \"{name}\" buttons")
    return found[0]


def text_after(items, caption, skip=1):
    """The text ``skip`` labels after the Text ``caption`` (labels listed once each), or None."""
    names = []
    for item in items:
        if item.kind == "Text" and item.name and not is_glyph(item.name) and (not names or names[-1] != item.name):
            names.append(item.name)
    if caption not in names:
        return None
    index = names.index(caption) + skip
    return names[index] if index < len(names) else None
