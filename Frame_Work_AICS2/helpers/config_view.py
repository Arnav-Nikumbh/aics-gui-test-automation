"""The Configuration window of AICS v2 (ConfigurationView, SettingsTab) through UI Automation.

Seen on the team PC (2026-12-15, OCT3-NS7700T with the simulator):
  - the tab bar is a row of ToggleButtons (UIA Button with the Toggle pattern): Name = the full tab name
    (accessibleText, "Output settings"), the visible text = the name without " settings" ("Output"), tooltip =
    "<full name>: <the tab's group names joined by ', '>"; UIA Invoke on a tab button shows that tab, which reads its
    settings on its first show;
  - a tab with settings has an action line: the message Label (tooltip = its text) and the buttons Reset, Retrieve,
    Save, found by tooltip; a tab of commands only (Maintenance) has none;
  - each setting has a mark after its inputs: no mark until the device answered, then a Label whose Name is the icon
    glyph (tick U+F05E0) and whose tooltip says what happened ("Read from the device", "Saved and confirmed by the
    device", a failure text with a cross); listed twice (the inner Text has no tooltip);
  - a TextField is an Edit (Value pattern, the tooltip "<label>: <min> to <max> <unit>" when the field has limits);
    a ChoiceBox / ComboBox is a ComboBox without a Name whose shown text is a child Text; buttons of a segmented
    choice, chips of a bit field and switches are Buttons (Toggle pattern).
Only the Configuration window should be open: everything after its "Close this view." button is read as its own.
"""

import time
from dataclasses import dataclass, replace

from pywinauto.controls.uiawrapper import UIAWrapper
from pywinauto.uia_defines import IUIA
from pywinauto.uia_element_info import UIAElementInfo

from Frame_Work_AICS2.helpers import config_model as cm
from Frame_Work_AICS2.helpers.build_files import products
from Frame_Work_AICS2.helpers.connection import connect, connected_text, disconnect
from Frame_Work_AICS2.helpers.device_link import read_property, write_property
from Frame_Work_AICS2.helpers.dialogs import DIALOG_OPEN_TIMEOUT, find_dialog, in_title_bar
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.simulator import SIM_PORT, reported_identity, start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.ui_find import (
    bring_to_front, find, is_glyph, retry_if_gone, scroll_into_view, snapshot, wait_until,
)
from Frame_Work_AICS2.helpers.views import CLOSE_TOOLTIP, open_view

VIEW = "Configuration"
RESET_TOOLTIP = "Go back to the values last read from the device."
RETRIEVE_TOOLTIP = "Read the settings of this tab from the device."
SAVE_TOOLTIP = "Write the changed settings of this tab to the device."
OK_GLYPH = "\U000f05e0"  # Icons.SETTING_OK (a tick)
READ_TIMEOUT = 10  # s: from showing a tab (or pressing Retrieve) to "Read <n> settings"
SAVE_TIMEOUT = 10  # s: from pressing Save to the message after saving
LIST_TIMEOUT = 3  # s: an opened drop-down list showing its entries
SETTLE = 0.3  # s: after a click, for JavaFX to redraw the tab before the next read


@dataclass
class Item:
    """One element of the Configuration window, read in one cached UIA call (tree order)."""

    element: object  # the UIA element (comtypes), for patterns
    kind: str  # "Text", "Button", "Edit", "ComboBox", "Pane", ...
    name: str
    help: str
    rect: tuple  # (left, top, right, bottom) on the screen
    value: str  # Value pattern text (Edit), else ""
    toggled: object  # True / False for a Button with the Toggle pattern, else None
    enabled: bool

    @property
    def middle(self):
        return ((self.rect[0] + self.rect[2]) / 2, (self.rect[1] + self.rect[3]) / 2)

    def wrapper(self):
        return UIAWrapper(UIAElementInfo(self.element))


def _kind_names(dll):
    return {getattr(dll, name): name[4:-13] for name in dir(dll)
            if name.startswith("UIA_") and name.endswith("ControlTypeId")}


def read_window(window, title=VIEW):
    """Every element of the view window titled ``title`` (Configuration unless given), after its "Close this view."
    button, in tree order."""
    uia = IUIA()
    dll, iuia = uia.UIA_dll, uia.iuia
    kinds = _kind_names(dll)
    properties = (dll.UIA_NamePropertyId, dll.UIA_HelpTextPropertyId, dll.UIA_ControlTypePropertyId,
                  dll.UIA_BoundingRectanglePropertyId, dll.UIA_IsEnabledPropertyId, dll.UIA_ValueValuePropertyId,
                  dll.UIA_ToggleToggleStatePropertyId, dll.UIA_IsTogglePatternAvailablePropertyId,
                  dll.UIA_IsValuePatternAvailablePropertyId)
    cache = iuia.CreateCacheRequest()
    for prop in properties:
        cache.AddProperty(prop)

    def read():
        found = iuia.ElementFromHandle(window.handle).FindAllBuildCache(
            dll.TreeScope_Descendants, iuia.CreateTrueCondition(), cache)
        items, inside = [], False
        for index in range(found.Length):
            element = found.GetElement(index)
            kind = kinds.get(element.CachedControlType, str(element.CachedControlType))
            name, help_text = element.CachedName or "", element.CachedHelpText or ""
            if kind == "Button" and help_text == CLOSE_TOOLTIP:
                if inside:
                    break  # the next view window
                inside = _is_window_close(found, index, kinds, title)
                continue
            if not inside:
                continue
            rect = element.CachedBoundingRectangle
            value = ""
            if element.GetCachedPropertyValue(dll.UIA_IsValuePatternAvailablePropertyId):
                cached = element.GetCachedPropertyValue(dll.UIA_ValueValuePropertyId)
                value = cached if isinstance(cached, str) else ""
            toggled = None
            if element.GetCachedPropertyValue(dll.UIA_IsTogglePatternAvailablePropertyId):
                toggled = element.GetCachedPropertyValue(dll.UIA_ToggleToggleStatePropertyId) == 1
            items.append(Item(element, kind, name, help_text, (rect.left, rect.top, rect.right, rect.bottom),
                              value, toggled, bool(element.CachedIsEnabled)))
        return items
    return retry_if_gone(read)


def _is_window_close(found, index, kinds, title):
    """True if the "Close this view." button at ``index`` belongs to the window titled ``title``: the last text
    before it that is not an icon is the title."""
    for earlier in range(index - 1, -1, -1):
        element = found.GetElement(earlier)
        name = element.CachedName or ""
        if kinds.get(element.CachedControlType) == "Text" and name and not is_glyph(name):
            return name == title
    return False


def open_configuration(window):
    """Open Configuration from the sidebar; return the seconds until its window was seen, or None."""
    return open_view(window, VIEW)


def inside(item, outer):
    left, top = item.middle
    return outer.rect[0] <= left <= outer.rect[2] and outer.rect[1] <= top <= outer.rect[3]


def once(items):
    """The items without the inner duplicate JavaFX adds for a label (a Text inside a Text of the same name)."""
    found = []
    for item in items:
        if found and item.kind == "Text" and found[-1].kind == "Text" and found[-1].name == item.name \
                and inside(item, found[-1]):
            continue
        found.append(item)
    return found


# ---- tabs and the action line ----------------------------------------------------------------------------------

@dataclass
class TabButton:
    name: str  # full name (UIA Name)
    shown: str  # visible text
    help: str
    selected: bool
    item: Item


def tab_buttons(items):
    """The tab bar's buttons, in order: Buttons whose tooltip starts with "<their name>: "."""
    found = []
    for index, item in enumerate(items):
        if item.kind == "Button" and item.name and item.help.startswith(item.name + ": "):
            shown = next((other.name for other in items[index + 1:index + 4]
                          if other.kind == "Text" and inside(other, item)), "")
            found.append(TabButton(item.name, shown, item.help, bool(item.toggled), item))
    return found


def button(items, tooltip):
    found = [item for item in items if item.kind == "Button" and item.help == tooltip]
    return found[0] if len(found) == 1 else None


def _message_texts(items):
    reset = button(items, RESET_TOOLTIP)
    if reset is None:
        return None
    row = reset.middle[1]
    return [item for item in items if item.kind == "Text" and item.rect[2] <= reset.rect[0] + 1
            and item.rect[1] <= row <= item.rect[3] and not is_glyph(item.name)]


def message(items):
    """The tab message in full: the Text left of Reset on its row ("" when the label is empty, None without action
    line). The label's tooltip is its whole text; when the label is too narrow, its inner Text is the cut form
    ("... Nothing..."), so the tooltip is read first."""
    texts = _message_texts(items)
    if texts is None:
        return None
    full = next((item.help for item in reversed(texts) if item.help), None)
    return full if full is not None else (texts[-1].name if texts else "")


def shown_message(items):
    """The tab message as the screen shows it (the inner Text: cut off with "..." when the label is too narrow)."""
    texts = _message_texts(items)
    if texts is None:
        return None
    return texts[-1].name if texts else ""


@dataclass
class Mark:
    tick: bool  # True for the OK icon, False for the cross
    help: str
    rect: tuple


def marks(items):
    """The setting marks of the shown tab, in tree order (each once)."""
    return [Mark(item.name == OK_GLYPH, item.help, item.rect) for item in items
            if item.kind == "Text" and is_glyph(item.name) and item.help]


def mark_summary(found):
    """{(tick or cross, tooltip): count} for the log."""
    summary = {}
    for mark in found:
        key = ("tick" if mark.tick else "cross", mark.help)
        summary[key] = summary.get(key, 0) + 1
    return summary


class ConfigWindow:
    """The open Configuration window."""

    def __init__(self, window):
        self.window = window

    def items(self):
        return read_window(self.window)

    def tabs(self):
        return tab_buttons(self.items())

    def message(self):
        return message(self.items())

    def wait_message(self, condition, timeout):
        """Read the message until ``condition(text)`` holds; return (text, seconds) or (last text, None)."""
        start, seen = time.monotonic(), {"text": None}

        def check():
            seen["text"] = self.message()
            return seen["text"] is not None and condition(seen["text"])
        if wait_until(check, timeout):
            return seen["text"], time.monotonic() - start
        return seen["text"], None

    def select_tab(self, name, wait_read=True):
        """Show a tab (Invoke on its button). With ``wait_read``, wait for a message that is not "Reading ..."
        (the tab reads on its first show); return (message, seconds) or (message, None); a tab without action line
        returns (None, seconds until its button is selected)."""
        bring_to_front(self.window)
        found = [tab for tab in self.tabs() if tab.name == name]
        if len(found) != 1:
            raise RuntimeError(f"{len(found)} tab buttons named \"{name}\"")
        start = time.monotonic()
        if not found[0].selected:
            press_button(found[0].item)
        if not wait_until(lambda: any(tab.name == name and tab.selected for tab in self.tabs()), READ_TIMEOUT):
            return None, None
        if not wait_read:
            return None, time.monotonic() - start
        text = None
        while time.monotonic() - start < READ_TIMEOUT:
            items = self.items()
            if button(items, RESET_TOOLTIP) is None:
                return None, time.monotonic() - start
            text = message(items)
            reset = button(items, RESET_TOOLTIP)
            if text and not text.startswith("Reading") and reset.enabled:
                return text, time.monotonic() - start
            time.sleep(0.1)
        return text, None

    def press(self, tooltip):
        """Invoke the action line button with this tooltip (Reset, Retrieve, Save)."""
        bring_to_front(self.window)
        found = button(self.items(), tooltip)
        if found is None:
            raise RuntimeError(f"no single button with the tooltip \"{tooltip}\"")
        found.wrapper().invoke()

    def press_and_wait(self, tooltip, timeout=SAVE_TIMEOUT):
        """Press Reset, Retrieve or Save and wait for its final message (not "Reading ..." / "Saving ...", buttons
        enabled again); return (message, seconds) or (last message, None)."""
        before = self.message()
        start = time.monotonic()
        self.press(tooltip)
        text = None
        while time.monotonic() - start < timeout:
            items = self.items()
            text = message(items)
            reset = button(items, RESET_TOOLTIP)
            busy = text is None or text.startswith("Reading") or text.startswith("Saving") or not reset.enabled
            # Pressing twice with the same result leaves the message unchanged: accept it after a short settle.
            if not busy and (text != before or time.monotonic() - start > 1.0):
                return text, time.monotonic() - start
            time.sleep(0.1)
        return text, None

    def marks(self):
        return marks(self.items())


# ---- inputs ----------------------------------------------------------------------------------------------------

def edits_with_tooltip(items, tooltip):
    return [item for item in items if item.kind == "Edit" and item.help == tooltip]


def set_text(item, text):
    """Type ``text`` into an Edit (Value pattern SetValue replaces the whole text)."""
    item.wrapper().iface_value.SetValue(text)


def combo_text(items, combo):
    """The text a ComboBox shows: its child Text (the first Text inside it after it in tree order)."""
    index = next(position for position, item in enumerate(items) if item.element == combo.element
                 or (item.kind == combo.kind and item.rect == combo.rect))
    for item in items[index + 1:index + 6]:
        if item.kind == "Text" and inside(item, combo):
            return item.name
    return ""


def open_list(window, combo):
    """Open a ComboBox's list; return its entries (UIA ListItems or MenuItems that appeared under the main window,
    as wrappers) in order. The list stays open."""
    before = {element.element_info.runtime_id for element in window.descendants(control_type="ListItem")}
    before |= {element.element_info.runtime_id for element in window.descendants(control_type="MenuItem")}
    bring_to_front(window)
    combo.wrapper().expand()

    def entries():
        found = [element for element in window.descendants(control_type="ListItem")
                 if element.element_info.runtime_id not in before]
        if not found:
            found = [element for element in window.descendants(control_type="MenuItem")
                     if element.element_info.runtime_id not in before]
        return found
    return wait_until(entries, LIST_TIMEOUT) or []


def close_list(combo):
    try:
        combo.wrapper().collapse()
    except Exception:
        pass


def list_entries(window, combo):
    """The entries of a ComboBox's list (names, in order); the list is closed again."""
    try:
        return [entry.element_info.name for entry in open_list(window, combo)]
    finally:
        close_list(combo)


def choose(window, combo, text):
    """Pick ``text`` in a ComboBox's list (SelectionItem Select, else Invoke, else a click); True if an entry with
    that name was found."""
    entries = open_list(window, combo)
    wanted = [entry for entry in entries if entry.element_info.name == text]
    if not wanted:
        close_list(combo)
        return False
    entry = wanted[0]
    try:
        entry.select()
    except Exception:
        try:
            entry.invoke()
        except Exception:
            entry.click_input()
    time.sleep(SETTLE)
    if open_list_still_shown(window, entry):
        close_list(combo)
    return True


def open_list_still_shown(window, entry):
    try:
        return entry.is_visible()
    except Exception:
        return False


def input_token(item):
    """The token an input shows, in the form of ``config_model.single_tokens``, or None for anything else."""
    if item.kind == "Edit":
        return ("edit", item.value)
    if item.kind == "ComboBox":
        return ("combo", item.help or None, item.value)
    if item.kind == "Button" and item.toggled is not None:
        return ("toggle", item.name, item.toggled)
    return None


def same_token(expected, shown):
    """True if a shown token matches the expected one (a list without a tooltip in the model may have any)."""
    if expected[0] != shown[0]:
        return False
    if expected[0] == "combo":
        return (expected[1] is None or expected[1] == shown[1]) and expected[2] == shown[2]
    return expected[1:] == shown[1:]


def content_start(items):
    """Index of the first item after the tab bar (its last button and that button's text)."""
    tabs = tab_buttons(items)
    if not tabs:
        return 0
    last = items.index(tabs[-1].item)
    return last + 2 if last + 1 < len(items) and inside(items[last + 1], tabs[-1].item) else last + 1


def end_of_content(items):
    """Index of the action line's message (or of the end): the action line follows the cards in tree order."""
    reset = button(items, RESET_TOOLTIP)
    if reset is None:
        return len(items)
    index = items.index(reset)
    while index > 0 and items[index - 1].kind == "Text" and items[index - 1].rect[1] <= reset.middle[1] \
            <= items[index - 1].rect[3]:
        index -= 1
    return index


def segments(items, start, stop):
    """[(input items, the Mark closing them)] between ``start`` and ``stop``: each setting's inputs come before its
    mark in tree order (line settings, tables, sequences); inputs after the last mark are left out."""
    found, current = [], []
    for item in items[start:stop]:
        if item.kind == "Text" and is_glyph(item.name) and item.help:
            found.append((current, Mark(item.name == OK_GLYPH, item.help, item.rect)))
            current = []
        elif input_token(item) is not None:
            current.append(item)
    return found


def find_text(items, name, start=0, stop=None):
    """Index of the first Text named ``name`` from ``start``, or None."""
    for index in range(start, len(items) if stop is None else stop):
        if items[index].kind == "Text" and items[index].name == name:
            return index
    return None


def sheet_columns(items, sheet, start):
    """{port id: (left, right)} from the header Texts (name and tooltip = the port's label)."""
    columns = {}
    for port, label in sheet.columns:
        found = [item for item in items[start:] if item.kind == "Text" and item.name == label and item.help == label]
        if found:
            columns[port] = (found[0].rect[0], found[0].rect[2])
    return columns


def row_cells(items, label_index, columns):
    """{port id: input items} on the row of the label at ``label_index``, by column."""
    label = items[label_index]
    cells = {port: [] for port in columns}
    for item in items:
        if input_token(item) is None or not label.rect[1] <= item.middle[1] <= label.rect[3]:
            continue
        for port, (left, right) in columns.items():
            if left <= item.middle[0] <= right:
                cells[port].append(item)
    return cells


def whole_device_index(items, start):
    """Index of the "WHOLE DEVICE" card title after a port sheet (SettingsTab.WHOLE_DEVICE), or None."""
    for index in range(start, len(items)):
        if items[index].kind == "Text" and items[index].name.upper() == "WHOLE DEVICE":
            return index
    return None


def _token_text(token):
    if token[0] == "toggle":
        return f"{token[1]} {'on' if token[2] else 'off'}"
    return repr(token[-1])


def tokens_text(tokens):
    return ", ".join(_token_text(token) for token in tokens) or "nothing"


def sheet_expected(sheet, values):
    """[(row label, port id, tokens, group caption or None)] that a port sheet shows for ``values`` (by key)."""
    rows = []
    for prop, ports in sheet.spread:
        shown = values.get(prop.key, {})
        for field in cm.shown_fields(prop):
            if field.count > 1:
                single = replace(field, count=1)
                elements = shown.get(field.name) if isinstance(shown.get(field.name), list) else []
                for index in range(field.count):
                    value = elements[index] if index < len(elements) else None
                    rows.append((prop.name, ports.get(f"{field.name}#{index}"),
                                 cm.single_tokens(single, value, hide_unit=True), None))
            else:
                rows.append((prop.name, ports.get(field.name),
                             cm.single_tokens(field, shown.get(field.name), hide_unit=True), None))
    for group, by_port in sheet.per_port:
        for port, prop in by_port.items():
            shown = values.get(prop.key, {})
            tokens = [token for field in cm.shown_fields(prop)
                      for token in cm.single_tokens(field, shown.get(field.name), hide_unit=True)]
            rows.append((group, port, tokens, None))
    for group, by_port in sheet.rates:
        caption = group.upper()
        units = {field.unit for prop in by_port.values() for field in cm.shown_fields(prop)}
        if len(units) == 1 and next(iter(units)):
            caption += " · " + next(iter(units)).upper()
        for port, prop in by_port.items():
            shown = values.get(prop.key, {})
            for field in cm.shown_fields(prop):
                value = shown.get(field.name)
                if field.is_enumerated:  # PortSheetCard.rateEditor: always a list, unit left to the caption
                    number = isinstance(value, (int, float))
                    tokens = [("combo", None, cm.option_text(field, value, unit="") if number else "")]
                else:
                    tokens = cm.single_tokens(field, value, hide_unit=True)
                rows.append((field.label, port, tokens, caption))
    return rows


def sheet_cells(items, sheet, start, stop):
    """{(row label, port id, caption): input items} of a port sheet between ``start`` and ``stop``."""
    columns = sheet_columns(items[:stop], sheet, start)
    cells, caption_index = {}, {}
    for label, port, _, caption in sheet_expected(sheet, {}):
        begin = start
        if caption is not None:
            if caption not in caption_index:
                caption_index[caption] = find_text(items, caption, start, stop)
            begin = caption_index[caption]
            if begin is None:
                continue
        index = find_text(items, label, begin, stop)
        if index is not None:
            cells[(label, port, caption)] = row_cells(items[:stop], index, columns).get(port, [])
    return cells


def compare_values(items, product, tab, software, values):
    """Compare what the shown tab's inputs show with ``values`` ({key: shown values}, as config_model.shown_values
    gives them). Return (problems, number of settings compared)."""
    problems, compared = [], 0
    start, stop = content_start(items), end_of_content(items)
    sheet, controls = cm.registered_controls(product, tab, software)
    if sheet is not None:
        cells = sheet_cells(items, sheet, start, stop)
        for label, port, tokens, caption in sheet_expected(sheet, values):
            shown = [input_token(item) for item in cells.get((label, port, caption), [])]
            if len(shown) != len(tokens) or not all(map(same_token, tokens, shown)):
                problems.append(f"{tab.name}, port sheet \"{label}\" {port}: expected {tokens_text(tokens)}, "
                                f"shown {tokens_text(shown)}")
        compared += len({prop.key for _, props in sheet.per_port for prop in props.values()}) + len(sheet.spread) \
            + sum(len(by_port) for _, by_port in sheet.rates)
        start = whole_device_index(items, start) or stop
    found = segments(items, start, stop)
    if len(found) != len(controls):
        problems.append(f"{tab.name}: {len(found)} settings with a mark outside the port sheet, {len(controls)} "
                        f"expected ({', '.join(prop.name for prop in controls)})")
    for prop, (inputs, _) in zip(controls, found):
        tokens = cm.control_tokens(prop, values.get(prop.key, {}))
        shown = [input_token(item) for item in inputs]
        compared += 1
        if len(shown) != len(tokens) or not all(map(same_token, tokens, shown)):
            problems.append(f"{tab.name}, {prop.name}: expected {tokens_text(tokens)}, shown {tokens_text(shown)}")
    return problems, compared


def control_inputs(items, product, tab, software, key):
    """(input items, Mark) of one setting outside the port sheet, found by the order of the marks (every setting must
    have its mark: after a read or Reset), or (None, None)."""
    start, stop = content_start(items), end_of_content(items)
    sheet, controls = cm.registered_controls(product, tab, software)
    if sheet is not None:
        start = whole_device_index(items, start) or stop
    for prop, (inputs, mark) in zip(controls, segments(items, start, stop)):
        if prop.key == key:
            return inputs, mark
    return None, None


def sheet_cell(items, product, tab, label, port, caption=None):
    """The input items of one port-sheet cell (row label, port id; ``caption`` for a data-rate row)."""
    sheet = cm.port_sheet(product, tab)
    return sheet_cells(items, sheet, content_start(items), end_of_content(items)).get((label, port, caption), [])


def stored_payloads(product, software):
    """{key: payload} the simulator holds now for every readable setting Configuration shows (read directly with
    device_link, so only while AICS is not connected; a property that does not answer gets None)."""
    payloads = {}
    for tab in cm.tabs(product, software):
        for prop in cm.settings_of(tab, product, software):
            if prop.readable:
                payloads[prop.key] = read_property(prop.id)
    return payloads


def make_valid(product, software, payloads, log):
    """Write a valid value (``cm.valid_payload``) to every setting whose stored value a Save of the untouched tab
    would refuse (``cm.rule_breaks``: the simulator starts at zero where the descriptor gives no default). Only while
    AICS is not connected. Return the payloads read again and the keys written."""
    values = shown_values_of(product, software, payloads)
    written = []
    for prop, message in cm.rule_breaks(product, software, values):
        payload = cm.valid_payload(prop, product)
        write_property(prop.id, payload)
        written.append(prop.key)
        log.append(f"  Setup: the simulator's {prop.name} breaks a Save rule (\"{message}\"; the descriptor gives no "
                   f"default), so {payload.hex(' ').upper()} was written to it before connecting.")
    if not written:
        return payloads, written
    return stored_payloads(product, software), written


def shown_values_of(product, software, payloads):
    """{key: values a tab shows} for stored payloads."""
    by_key = {prop.key: prop for prop in cm.properties(product)}
    return {key: cm.shown_values(by_key[key], payload) for key, payload in payloads.items() if payload is not None}


@dataclass
class ConfigRun:
    """One product's simulator and AICS session with Configuration open (``start_run``)."""

    product_name: str
    product: dict
    simulator: object = None
    running: object = None
    window: object = None
    config: ConfigWindow = None
    software: str = None
    payloads: dict = None  # {key: payload} stored in the simulator before AICS connected
    values: dict = None  # the same as the tabs show them

    def stored_now(self):
        """End AICS (the simulator serves one client) and read the simulator's stored settings again."""
        close_app(self.running)
        self.running = None
        return stored_payloads(self.product, self.software)

    def close(self):
        close_app(self.running)
        stop_simulator(self.simulator)
        self.running = self.simulator = None


def start_run(product_name, log, rate=1, view=VIEW, prepare=None, port=SIM_PORT):
    """Start the simulator for a product (``rate`` Hz), call ``prepare(run, log)`` if given (to write to the simulator
    before AICS connects), read its stored settings, start AICS v2, connect and open Configuration (or the view named
    ``view``; ``config`` is then None). ``port``: the simulator listens there instead, for a recorder that ``prepare``
    starts on the port AICS connects to (OCT-006). Return a ConfigRun (call ``close`` in ``finally``); RuntimeError if
    a step fails."""
    product = products()[product_name]
    run = ConfigRun(product_name, product)
    try:
        run.simulator = start_simulator(product_name, rate=rate, port=port)
        _, run.software = reported_identity(run.simulator)
        if prepare is not None:
            prepare(run, log)
        run.payloads = stored_payloads(product, run.software)
        run.values = shown_values_of(product, run.software, run.payloads)
        run.running = launch_app()
        run.window = run.running.window
        wait_for_start_screen(run.window, log)
        seconds, _ = connect(run.window, product_name)
        if seconds is None:
            raise RuntimeError(f"\"{connected_text(product_name)}\" not shown after pressing Connect")
        if open_view(run.window, view) is None:
            raise RuntimeError(f"{view} did not open")
        run.config = ConfigWindow(run.window) if view == VIEW else None
        log.append(f"{product_name} simulator at {rate} Hz (software {run.software}); {len(run.payloads)} stored "
                   f"settings read before connecting; connected in {seconds:.2f} s; {view} open.")
        return run
    except Exception:
        run.close()
        raise


def switch_product(run, product_name, log, rate=1):
    """Disconnect, stop the run's simulator, start one for another product, read its stored settings, connect and
    open Configuration again; the run then describes the new product. RuntimeError if a step fails."""
    seconds, _ = disconnect(run.window)
    if seconds is None:
        raise RuntimeError("\"Disconnected\" not shown after pressing Disconnect")
    stop_simulator(run.simulator)
    run.simulator = None
    run.product_name, run.product = product_name, products()[product_name]
    run.simulator = start_simulator(product_name, rate=rate)
    _, run.software = reported_identity(run.simulator)
    run.payloads = stored_payloads(run.product, run.software)
    run.values = shown_values_of(run.product, run.software, run.payloads)
    seconds, _ = connect(run.window, product_name)
    if seconds is None:
        raise RuntimeError(f"\"{connected_text(product_name)}\" not shown after pressing Connect")
    if open_configuration(run.window) is None:
        raise RuntimeError("Configuration did not open")
    run.config = ConfigWindow(run.window)
    log.append(f"{product_name} simulator at {rate} Hz (software {run.software}); {len(run.payloads)} stored "
               f"settings read before connecting; connected in {seconds:.2f} s; Configuration open.")


def command_button(items, name):
    """The command Button named ``name`` (CommandRow: the button's text is the command's name), or None."""
    found = [item for item in items if item.kind == "Button" and item.name == name]
    return found[0] if found else None


def command_message(items, button):
    """The text right of a command button on its row (CommandRow's message label); "" when empty."""
    texts = [item for item in items if item.kind == "Text" and item.rect[0] >= button.rect[2] - 1
             and item.rect[1] <= button.middle[1] <= item.rect[3] and not is_glyph(item.name)]
    return texts[-1].name if texts else ""


def ask_command(run, name):
    """Click a command button with the mouse (AICS asks inside the click with showAndWait, so UIA Invoke would not
    return) and return the question dialog, or None. RuntimeError if there is no such button."""
    button = command_button(run.config.items(), name)
    if button is None:
        raise RuntimeError(f"no \"{name}\" button")
    bring_to_front(run.window)
    control = button.wrapper()
    scroll_into_view(control)  # a command under a long tab (Magnetometer) can be scrolled out of the pane
    control.click_input()
    return wait_until(lambda: find_dialog(run.window, run.running.process_id, name), DIALOG_OPEN_TIMEOUT)


def read_question(dialog):
    """(texts once each, the dialog's own button names, texts the screen shows cut off: {full: cut}) of an Alert."""
    tree = snapshot(dialog)
    texts, cut = [], {}
    for item in find(tree, control_type="Text"):
        if not item.name or is_glyph(item.name) or item.name in texts:
            continue
        whole = next((text for text in texts if item.name.endswith("...")
                      and text.startswith(item.name[:-3].rstrip())), None)
        if whole is not None:
            cut[whole] = item.name  # the inner Text of a label too small for its text
        else:
            texts.append(item.name)
    buttons = [item.name for item in find(tree, control_type="Button") if not in_title_bar(item.control)]
    return texts, buttons, cut


def setting_edits(run, tab, key):
    """The Edits of one setting outside the port sheet, found by the order of the marks (every setting has a mark
    after a read, Retrieve or Reset; Save leaves marks only on what it sent or refused): a number box has one, an IP
    address four. An empty list if not found."""
    inputs, _ = control_inputs(run.config.items(), run.product, tab, run.software, key)
    return [item for item in inputs or [] if item.kind == "Edit"]


def box_with_tooltip(run, tooltip, number):
    """The ``number``-th (0-based) Edit with this tooltip on the shown tab, or None."""
    found = edits_with_tooltip(run.config.items(), tooltip)
    return found[number] if number < len(found) else None


def try_limit(run, prop, item, tooltip, number, value, device, read_message):
    """Type ``value`` into a number box (found by tooltip and order), Save and Retrieve (GEN-056, OCT-018). Inside the
    limits the Save must say "Saved 1 of 1 settings" with one tick (or "Nothing changed" for the device's own value);
    outside, the out-of-range message ". Nothing was saved." and one cross with it; Retrieve then shows ``read_message``
    and the device's value. Return ({check: problem}, the device's value after, a log line, (Save message, marks))."""
    text = cm.box_text(item, value)
    box = box_with_tooltip(run, tooltip, number)
    if box is None:
        return {"found": f"no box \"{tooltip}\" #{number + 1}"}, device, "", (None, {})
    set_text(box, text)
    saved, seconds = run.config.press_and_wait(SAVE_TOOLTIP)
    found_marks = mark_summary(run.config.marks())
    inside = item.min <= value <= item.max
    problems = {}
    if inside:
        stored = cm.stored_value(item, value)
        if stored == device:
            wanted, wanted_marks = cm.NOTHING_CHANGED, {}
        else:
            wanted, wanted_marks = cm.save_message([prop]), {("tick", cm.SAVED_MARK): 1}
        if saved != wanted or found_marks != wanted_marks or seconds is None:
            problems["save"] = f"\"{text}\": \"{saved}\", marks {found_marks}; expected \"{wanted}\", {wanted_marks}"
        device = stored
    else:
        refusal = cm.out_of_range_message(item)
        if saved != refusal + cm.NOT_SAVED or found_marks != {("cross", refusal): 1}:
            problems["refuse"] = (f"\"{text}\": \"{saved}\", marks {found_marks}; expected \"{refusal}{cm.NOT_SAVED}\" "
                                  f"and one cross")
    retrieved, retrieve_seconds = run.config.press_and_wait(RETRIEVE_TOOLTIP, READ_TIMEOUT)
    box = box_with_tooltip(run, tooltip, number)
    shown = box.value if box is not None else None
    wanted_text = cm.text_of(item, device)
    if retrieved != read_message or shown != wanted_text or retrieve_seconds is None:
        problems["inside read back" if inside else "outside read back"] = (
            f"after \"{text}\": Retrieve \"{retrieved}\", box \"{shown}\"; expected \"{read_message}\", "
            f"\"{wanted_text}\"")
    line = (f"    \"{text}\": Save \"{saved}\"" + (f" ({seconds:.2f} s)" if seconds is not None else "")
            + f", marks {found_marks or 'none'}; Retrieve \"{retrieved}\", box \"{shown}\".")
    return problems, device, line, (saved, found_marks)


def sheet_combo(run, tab, label, port, caption=None):
    """The list (ComboBox) of one port-sheet cell (row label, port id; ``caption`` for a data-rate row), or None."""
    found = [item for item in sheet_cell(run.config.items(), run.product, tab, label, port, caption)
             if item.kind == "ComboBox"]
    return found[0] if found else None


def choose_in_sheet(run, tab, label, port, text, caption=None):
    """Choose ``text`` in one port-sheet cell's list (OCT-021); return True if the cell then shows it."""
    combo = sheet_combo(run, tab, label, port, caption)
    if combo is None:
        return False
    if combo.value != text:
        choose(run.window, combo, text)
    combo = sheet_combo(run, tab, label, port, caption)
    return combo is not None and combo.value == text


def chip_inputs(run, tab, key):
    """{name: toggle item} of a setting's chips, segmented choices or switch (found by mark order, so after a read,
    Retrieve or Reset; GEN-059 has its own copy)."""
    inputs, _ = control_inputs(run.config.items(), run.product, tab, run.software, key)
    return {item.name: item for item in inputs or [] if item.kind == "Button" and item.toggled is not None}


def chip_states(run, tab, key):
    return {name: item.toggled for name, item in chip_inputs(run, tab, key).items()}


def set_chips(run, tab, key, wanted):
    """Toggle a setting's chips to ``wanted`` ({name: on}); return the names that do not show the wanted state."""
    for name, item in chip_inputs(run, tab, key).items():
        if name in wanted and item.toggled != wanted[name]:
            toggle(item)
    shown = chip_states(run, tab, key)
    return [name for name, on in wanted.items() if shown.get(name) != on]


def unchanged(before, after, keys=None):
    """Keys whose stored payload differs between two reads (only ``keys`` when given)."""
    keys = list(before) if keys is None else keys
    return [key for key in keys if before.get(key) != after.get(key)]


def toggle(item):
    """Press a ToggleButton (chip, segmented choice, switch) with the Toggle pattern."""
    item.wrapper().iface_toggle.Toggle()
    time.sleep(SETTLE)


def press_button(item):
    """Press a Button: Invoke, or Toggle for a ToggleButton (which has no Invoke pattern)."""
    wrapper = item.wrapper()
    try:
        wrapper.iface_invoke.Invoke()
    except Exception:
        wrapper.iface_toggle.Toggle()
