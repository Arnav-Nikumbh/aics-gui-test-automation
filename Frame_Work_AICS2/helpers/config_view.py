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
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.device_link import read_property, write_property
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.simulator import reported_identity, start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.ui_find import bring_to_front, is_glyph, retry_if_gone, wait_until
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


def read_window(window):
    """Every element of the Configuration window (after its "Close this view." button), in tree order."""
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
                inside = _is_configuration_close(items_before=found, index=index, kinds=kinds)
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


def _is_configuration_close(items_before, index, kinds):
    """True if the "Close this view." button at ``index`` belongs to the window titled Configuration: the last
    text before it that is not an icon is the title."""
    for earlier in range(index - 1, -1, -1):
        element = items_before.GetElement(earlier)
        name = element.CachedName or ""
        if kinds.get(element.CachedControlType) == "Text" and name and not is_glyph(name):
            return name == VIEW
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


def start_run(product_name, log, rate=1):
    """Start the simulator for a product (``rate`` Hz) and read its stored settings, start AICS v2, connect and open
    Configuration. Return a ConfigRun (call ``close`` in ``finally``); RuntimeError if a step fails."""
    product = products()[product_name]
    run = ConfigRun(product_name, product)
    try:
        run.simulator = start_simulator(product_name, rate=rate)
        _, run.software = reported_identity(run.simulator)
        run.payloads = stored_payloads(product, run.software)
        run.values = shown_values_of(product, run.software, run.payloads)
        run.running = launch_app()
        run.window = run.running.window
        wait_for_start_screen(run.window, log)
        seconds, _ = connect(run.window, product_name)
        if seconds is None:
            raise RuntimeError(f"\"{connected_text(product_name)}\" not shown after pressing Connect")
        if open_configuration(run.window) is None:
            raise RuntimeError("Configuration did not open")
        run.config = ConfigWindow(run.window)
        log.append(f"{product_name} simulator at {rate} Hz (software {run.software}); {len(run.payloads)} stored "
                   f"settings read before connecting; connected in {seconds:.2f} s; Configuration open.")
        return run
    except Exception:
        run.close()
        raise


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
