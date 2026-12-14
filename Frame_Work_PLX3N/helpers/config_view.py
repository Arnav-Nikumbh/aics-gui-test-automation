"""Configuration View helpers: tabs, drop-downs and buttons found by UIA help text."""

import time

from pywinauto import Desktop

from Frame_Work_PLX3N.helpers.ui_helpers import help_text


def bring_to_front(control):
    """Put the GUI in front before a real mouse click: if another window covers it,
    the click would land there instead."""
    try:
        control.top_level_parent().set_focus()
    except Exception:
        pass


def displayed_text(control):
    """Text a control shows: its value (Edit), else its name (Text), else its
    selection (ComboBox)."""
    for read in ("get_value", "window_text", "selected_text"):
        try:
            value = getattr(control, read)()
        except Exception:
            continue
        text = str(value or "").strip().strip("\x00").strip()
        if text:
            return text
    return ""


def _visible(control):
    try:
        return control.is_visible()
    except Exception:
        return True


def find_controls(pane, help_texts, control_type=None):
    """Find several controls by help text with one walk of the pane's tree."""
    wanted = set(help_texts)
    kwargs = {"control_type": control_type} if control_type else {}
    found = {}
    for control in pane.descendants(**kwargs):
        text = help_text(control)
        if text in wanted and (text not in found or not _visible(found[text])):
            found[text] = control
    missing = [text for text in help_texts if text not in found]
    if missing:
        raise LookupError(f"Controls with HelpText {missing} were not found.")
    return found


def select_tab(pane, name):
    """Click the Configuration View tab called ``name`` (tabs have no help text)."""
    tabs = []
    for item in pane.descendants(control_type="TabItem"):
        label = (item.window_text() or "").strip()
        tabs.append(label)
        if label.casefold() == name.casefold():
            bring_to_front(item)
            item.click_input()
            time.sleep(0.5)
            return
    raise LookupError(f"Tab {name!r} not found; tabs: {tabs}.")


def shown_values(pane, help_texts, control_type="ComboBox"):
    """``{help text: shown text}`` for the given controls."""
    controls = find_controls(pane, help_texts, control_type)
    return {text: displayed_text(controls[text]) for text in help_texts}


def wait_controls_enabled(pane, help_texts, control_type="ComboBox", timeout=5):
    """Wait until every given control is enabled; raise listing the ones that are not."""
    controls = find_controls(pane, help_texts, control_type)
    deadline = time.monotonic() + timeout
    while True:
        disabled = [text for text in help_texts if not controls[text].is_enabled()]
        if not disabled:
            return
        if time.monotonic() > deadline:
            raise AssertionError(f"Still disabled after {timeout} s: {disabled}.")
        time.sleep(0.2)


def click(pane, button_help_text):
    button = find_controls(pane, (button_help_text,), "Button")[button_help_text]
    bring_to_front(button)
    button.click_input()


def wait_enabled(pane, button_help_text, timeout=30):
    """Wait until a button is enabled again: a tab's save thread disables its buttons."""
    button = find_controls(pane, (button_help_text,), "Button")[button_help_text]
    deadline = time.monotonic() + timeout
    while not button.is_enabled():
        if time.monotonic() > deadline:
            raise AssertionError(f"{button_help_text} stayed disabled after Save.")
        time.sleep(0.2)


def _open_list(combo):
    rect = combo.rectangle()
    bring_to_front(combo)
    combo.click_input(coords=(max(1, rect.width() - 12), rect.height() // 2))


def _list_items(combo):
    """Visible menu and list items in this GUI's windows (an open ChoiceBox list)."""
    items = []
    for window in Desktop(backend="uia").windows(process=combo.process_id()):
        for control_type in ("MenuItem", "ListItem"):
            try:
                items += [i for i in window.descendants(control_type=control_type) if i.is_visible()]
            except Exception:
                continue
    return items


def _choose(combo, name, option, timeout=3):
    """Pick ``option`` in one ChoiceBox/ComboBox and check it shows it."""
    if displayed_text(combo) != option:
        box = combo.rectangle()
        _open_list(combo)
        deadline = time.monotonic() + timeout
        picked = False
        while time.monotonic() < deadline and not picked:
            time.sleep(0.3)
            matches = [i for i in _list_items(combo) if (i.window_text() or "").strip() == option]
            if matches:
                # A list keeps its items after closing: take the one nearest the box.
                nearest = min(
                    matches,
                    key=lambda i: abs(i.rectangle().top - box.top) + abs(i.rectangle().left - box.left),
                )
                bring_to_front(combo)
                nearest.click_input()
                picked = True
        if not picked:
            combo.type_keys("{ESC}")
            raise LookupError(f"{name}: option {option!r} did not appear in its list.")
        deadline = time.monotonic() + 2
        while displayed_text(combo) != option:
            if time.monotonic() > deadline:
                raise AssertionError(f"{name} shows {displayed_text(combo)!r} after choosing {option!r}.")
            time.sleep(0.1)


def choose_many(pane, selections):
    """Pick an option in each drop-down; ``selections`` maps help text -> option."""
    combos = find_controls(pane, list(selections), "ComboBox")
    for name, option in selections.items():
        _choose(combos[name], name, option)
