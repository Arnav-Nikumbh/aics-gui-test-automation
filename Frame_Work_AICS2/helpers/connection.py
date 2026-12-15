"""Connecting AICS v2 and reading its connection state from the status bar.

The status bar (StatusBar.java) shows, left to right: the link text ("Disconnected", "Connecting", "Connected ·
<product>", "Connected · unsupported product"), the port and baud while connected ("Simulator · 57600",
"COM5 · 460800"), the search progress bar (only while connecting, tooltip SEARCH_TOOLTIP), the message (progress
while connecting; any other message is hidden after 5 s), the log button and the clock. Hidden controls are not in the
UIA tree. JavaFX puts these Text controls directly under the main window, so there is no status bar element to read on
its own; ``StatusBar.read`` fetches every Text and ProgressBar of the window in one cached UIA call and keeps those on
the status bar's row, left to right. With the simulator some progress messages last only a few milliseconds; UIA
change events from JavaFX arrive late and not for every change (probed 2026-12-10), so a message shorter than one
read may not be seen.
"""

import re
import time

from pywinauto.uia_defines import IUIA

from Frame_Work_AICS2.helpers.simulator import SIMULATOR_ENTRY
from Frame_Work_AICS2.helpers.ui_find import (
    bring_to_front, button_with_tooltip, find, is_glyph, retry_if_gone, snapshot, value_of,
)
from Frame_Work_AICS2.helpers.view_catalog import SECTIONS, VIEW_TITLES

PORT_TOOLTIP = "Serial port the device is connected to."
DISCONNECT_TOOLTIP = "Close the connection, or stop a search in progress."  # the "Disconnect" / "Cancel" button
SEARCH_TOOLTIP = "Searching for the device at each baud rate."
SEPARATOR = " · "
DISCONNECTED = "Disconnected"
CONNECTING = "Connecting"
CONNECTED = "Connected"
LINK_TEXTS = (DISCONNECTED, CONNECTING)
CONNECT_TIMEOUT = 30  # s: from pressing Connect to "Connected · <product>" (the simulator answers at the first baud)
DISCONNECT_TIMEOUT = 10  # s: from pressing Disconnect to "Disconnected"
ROW_MARGIN = 6  # px: a status bar control's middle lies within the link text's top and bottom, plus this
FAST_POLL = 0.002  # s between status bar reads while watching
FULL_READ_INTERVAL = 0.25  # s between full status bar reads while watching


AUTO_BAUD_ORDER = (57600, 115200, 230400, 921600, 2000000, 460800)  # ConnectionService.AUTO_BAUD_ORDER
SEARCH_STEP = re.compile(r"^Searching for device at (\d+) baud \((\d+) of (\d+)\)\.\.\.$")


def baud_order(remembered):
    """ConnectionService.baudOrder: the remembered baud rate first (if it is one of AUTO_BAUD_ORDER), then the
    others in order."""
    first = [remembered] if remembered in AUTO_BAUD_ORDER else []
    return first + [baud for baud in AUTO_BAUD_ORDER if baud != remembered]


def search_steps(changes):
    """[(seconds, baud, step, total)] of the "Searching for device at <baud> baud (<step> of <total>)..." messages in
    ``StatusBar.watch``'s changes, each step once (first seen)."""
    steps, seen = [], set()
    for seconds, texts, _ in changes:
        for text in texts:
            match = SEARCH_STEP.match(text)
            if match and int(match.group(2)) not in seen:
                seen.add(int(match.group(2)))
                steps.append((seconds, int(match.group(1)), int(match.group(2)), int(match.group(3))))
    return steps


def is_link_text(text):
    return text in LINK_TEXTS or text == CONNECTED or text.startswith(CONNECTED + SEPARATOR)


def is_clock(text):
    """The status bar clock: "04:14 PM" and "10-12-2026"."""
    digits = text.replace(":", "").replace("-", "").replace(" AM", "").replace(" PM", "")
    return digits.isdigit() and len(text) in (8, 10)


def is_sidebar_label(text):
    """A sidebar label (view name, possibly cut off with "...", or section heading): scrolled-away sidebar labels stay
    in the tree with their full rectangle and could lie on the status bar's row."""
    if text in VIEW_TITLES or text in SECTIONS:
        return True
    return text.endswith("...") and any(title.startswith(text[:-3]) for title in VIEW_TITLES)


class StatusBar:
    """Fast reads of the status bar of one AICS main window."""

    def __init__(self, window):
        uia = IUIA()
        self.dll = uia.UIA_dll
        self.iuia = uia.iuia
        self.root = self.iuia.ElementFromHandle(window.handle)
        self.cache = self.iuia.CreateCacheRequest()
        for prop in (self.dll.UIA_NamePropertyId, self.dll.UIA_HelpTextPropertyId,
                     self.dll.UIA_BoundingRectanglePropertyId, self.dll.UIA_ControlTypePropertyId):
            self.cache.AddProperty(prop)
        self.condition = self.iuia.CreateOrCondition(
            self.iuia.CreatePropertyCondition(self.dll.UIA_ControlTypePropertyId, self.dll.UIA_TextControlTypeId),
            self.iuia.CreatePropertyCondition(self.dll.UIA_ControlTypePropertyId,
                                              self.dll.UIA_ProgressBarControlTypeId))
        self.row = None
        # JavaFX puts labels directly under the window (their own child Text, which lags behind when the text
        # changes, is left out with TreeScope_Children, and the read is faster); fall back to all descendants.
        for self.scope in (self.dll.TreeScope_Children, self.dll.TreeScope_Descendants):
            for name, _help, rect, _kind, _element in self._fetch():
                if is_link_text(name):
                    self.row = (rect.top - ROW_MARGIN, rect.bottom + ROW_MARGIN)
                    break
            if self.row is not None:
                break
        if self.row is None:
            raise RuntimeError("No status bar: no \"Disconnected\" / \"Connecting\" / \"Connected\" text found")

    def _fetch(self):
        def read():
            found = self.root.FindAllBuildCache(self.scope, self.condition, self.cache)
            items = []
            for index in range(found.Length):
                element = found.GetElement(index)
                rect = element.CachedBoundingRectangle
                if rect.right > rect.left and rect.bottom > rect.top:
                    items.append((element.CachedName or "", element.CachedHelpText or "", rect,
                                  element.CachedControlType, element))
            return items
        return retry_if_gone(read)

    def _read_full(self):
        """(texts, searching, texts' elements left to right) from one cached read of the whole window."""
        searching, placed = False, []
        for name, help_text, rect, kind, element in self._fetch():
            middle = (rect.top + rect.bottom) / 2
            if not self.row[0] <= middle <= self.row[1]:
                continue
            if kind == self.dll.UIA_ProgressBarControlTypeId:
                searching = searching or help_text == SEARCH_TOOLTIP
            elif name and not is_glyph(name) and not is_clock(name) and not is_sidebar_label(name):
                placed.append((rect.left, name, element))
        placed.sort(key=lambda item: item[0])
        return _unique(name for _, name, _ in placed), searching, [element for _, _, element in placed]

    def read(self):
        """(texts, searching): the status bar's texts once each, left to right, without icons, clock and sidebar
        labels; searching is True while the search progress bar is shown."""
        texts, searching, _ = self._read_full()
        return texts, searching

    def link_text(self):
        return next((text for text in self.read()[0] if is_link_text(text)), "")

    def watch(self, done, timeout):
        """Read until ``done(texts)`` is true or ``timeout`` s pass. Return (seconds or None, changes), changes being
        [(seconds since start, texts, searching)] for every change seen.

        A full read (every Text of the window, about 0.1 s) runs every FULL_READ_INTERVAL; in between, only the names of
        the status bar texts found by the last full read are read again (a few ms), so a changed message is seen
        sooner. A text that appears between full reads (and the progress bar) is seen at the next full read."""
        start = time.monotonic()
        changes, last = [], None
        texts, searching, elements = self._read_full()
        full_at = time.monotonic()
        while True:
            now = time.monotonic() - start
            if (texts, searching) != last:
                changes.append((now, texts, searching))
                last = (texts, searching)
            if done(texts):
                return now, changes
            if now >= timeout:
                return None, changes
            time.sleep(FAST_POLL)
            if time.monotonic() - full_at >= FULL_READ_INTERVAL:
                texts, searching, elements = self._read_full()
                full_at = time.monotonic()
            else:
                texts = _unique(_current_names(elements))


def _current_names(elements):
    for element in elements:
        try:
            name = element.CurrentName
        except Exception:  # the control left the tree (hidden)
            continue
        if name and not is_glyph(name) and not is_clock(name):
            yield name


def _unique(names):
    shown = []
    for name in names:
        if name not in shown:
            shown.append(name)
    return shown


def port_list(window):
    found = find(snapshot(window), control_type="ComboBox", help=PORT_TOOLTIP)
    if len(found) != 1:
        raise RuntimeError(f"{len(found)} port lists with the tooltip \"{PORT_TOOLTIP}\"")
    return found[0]


def choose_port(window, entry, timeout=5):
    """Pick ``entry`` (e.g. "COM10") in the port list: Expand, then SelectionItem Select on its ListItem (the open
    list is a List of ListItems under the main window). Return the list's entries; raise if ``entry`` is not shown
    selected afterwards."""
    combo = port_list(window).control
    before = {item.element_info.runtime_id for item in window.descendants(control_type="ListItem")}
    bring_to_front(window)
    combo.expand()
    deadline = time.monotonic() + timeout
    items = []
    while not items and time.monotonic() < deadline:
        items = [item for item in window.descendants(control_type="ListItem")
                 if item.element_info.runtime_id not in before]
        if not items:
            time.sleep(0.1)
    names = [item.element_info.name for item in items]
    wanted = [item for item in items if item.element_info.name == entry]
    if not wanted:
        combo.collapse()
        raise RuntimeError(f"\"{entry}\" is not in the port list {names}")
    wanted[0].select()
    time.sleep(0.2)
    try:
        combo.collapse()
    except Exception:
        pass
    selected = value_of(port_list(window).control)
    if selected != entry:
        raise RuntimeError(f"The port list shows \"{selected}\" after choosing \"{entry}\"")
    return names


def press(window, name):
    """Invoke the one shown button named ``name`` (window in front first)."""
    buttons = find(snapshot(window), control_type="Button", name=name, shown_only=True)
    if len(buttons) != 1:
        raise RuntimeError(f"{len(buttons)} shown \"{name}\" buttons")
    bring_to_front(window)
    buttons[0].control.invoke()


def connected_text(product):
    return f"{CONNECTED}{SEPARATOR}{product}"


def connect(window, product, entry=SIMULATOR_ENTRY, timeout=CONNECT_TIMEOUT, bar=None):
    """Check the port list shows ``entry``, press "Connect" and watch the status bar until "Connected · <product>"
    (``product`` None: any "Connected..." text). Return (seconds or None, changes) as ``StatusBar.watch``."""
    selected = value_of(port_list(window).control)
    if selected != entry:
        raise RuntimeError(f"The port list shows \"{selected}\", not \"{entry}\"")
    bar = bar or StatusBar(window)
    want = connected_text(product) if product else None
    press(window, "Connect")
    return bar.watch(lambda texts: (want in texts) if want else
                     any(text.startswith(CONNECTED) for text in texts), timeout)


def disconnect(window, timeout=DISCONNECT_TIMEOUT, bar=None):
    """Press "Disconnect" and watch the status bar until "Disconnected"; return (seconds or None, changes)."""
    bar = bar or StatusBar(window)
    press(window, "Disconnect")
    return bar.watch(lambda texts: DISCONNECTED in texts, timeout)


def disconnect_fast(window, timeout=DISCONNECT_TIMEOUT, bar=None):
    """``disconnect`` with the button found by its tooltip in one UIA search instead of a snapshot (which takes
    seconds while Logging & CSV Export or a long Raw Data list is open)."""
    bar = bar or StatusBar(window)
    button_with_tooltip(window, DISCONNECT_TOOLTIP).invoke()
    return bar.watch(lambda texts: DISCONNECTED in texts, timeout)


def describe_changes(changes):
    """The recorded status bar changes as readable text, one per line."""
    return "\n".join(f"  {seconds:6.3f} s {texts}" + (" [search progress bar shown]" if searching else "")
                     for seconds, texts, searching in changes)
