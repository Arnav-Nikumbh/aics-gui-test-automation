"""Finding AICS v2 controls through UI Automation (pywinauto, UIA backend).

AICS v2 controls have no usable automation id (JavaFX numbers them "JavaFX<n>"), so a control is found by what a
user sees: its text (UIA Name) or its tooltip (UIA HelpText). ``snapshot`` reads the whole window once, so a test
can run many checks without walking the UI tree again.
"""

import time
from dataclasses import dataclass

from comtypes import COMError
from pywinauto import Desktop
from pywinauto.controls.uiawrapper import UIAWrapper
from pywinauto.uia_defines import IUIA
from pywinauto.uia_element_info import UIAElementInfo

LIST_OPEN_TIMEOUT = 3  # s: a drop-down list showing its entries after expand()
MENU_OPEN_TIMEOUT = 3  # s: a menu showing its items after its button is pressed
POLL_INTERVAL = 0.2  # s
# UIA errors meaning a control went away while it was being read (a view window closing, a panel rebuilt):
# RPC_E_DISCONNECTED "The object invoked has disconnected from its clients" (GEN-010, 2026-12-10) and
# UIA_E_ELEMENTNOTAVAILABLE. Only these are retried; any other error still stops the test.
GONE_ERRORS = (-2147417848, -2147220991)
GONE_RETRIES = 3  # whole reads tried before the error is passed on


@dataclass
class Seen:
    """One control as read by ``snapshot``."""

    control: object
    control_type: str
    name: str
    help: str
    shown: bool
    enabled: bool

    def describe(self):
        state = ("shown" if self.shown else "hidden") + ("" if self.enabled else ", disabled")
        tooltip = f' tooltip "{self.help}"' if self.help else ""
        return f'{self.control_type} "{self.name}"{tooltip} ({state})'


def help_text(control):
    """Return a control's UIA help text (its tooltip in AICS v2), or an empty string."""
    try:
        return (control.element_info.element.CurrentHelpText or "").strip()
    except Exception:
        return ""


def name_of(control):
    """Return a control's UIA name (its text in AICS v2), or an empty string."""
    try:
        return (control.element_info.name or "").strip()
    except Exception:
        return ""


def is_shown(control):
    """True if the control is visible and has a size (JavaFX may keep hidden controls in the tree)."""
    try:
        if not control.is_visible():
            return False
        rect = control.rectangle()
        return rect.width() > 0 and rect.height() > 0
    except Exception:
        return False


def is_enabled(control):
    try:
        return bool(control.is_enabled())
    except Exception:
        return False


def bring_to_front(window):
    """Put the GUI in front before an action: if another window covers it, input would go there instead."""
    try:
        window.set_focus()
    except Exception:
        pass


def is_gone_error(error):
    """True for a COM error that means the control went away while it was read (GONE_ERRORS)."""
    return isinstance(error, COMError) and error.hresult in GONE_ERRORS


def retry_if_gone(read):
    """Call ``read()``; if a control went away during it, wait a poll and read again (GONE_RETRIES reads)."""
    for attempt in range(GONE_RETRIES):
        try:
            return read()
        except COMError as error:
            if not is_gone_error(error) or attempt == GONE_RETRIES - 1:
                raise
            time.sleep(POLL_INTERVAL)


def button_with_tooltip(window, tooltip):
    """The one Button of ``window`` whose tooltip is ``tooltip`` (a pywinauto wrapper), found with one UIA search:
    much faster than ``snapshot`` when the window holds many controls (2026-12-14: with Raw Data's 1000 lines a
    snapshot took tens of seconds)."""
    uia = IUIA()
    dll, iuia = uia.UIA_dll, uia.iuia
    condition = iuia.CreateAndCondition(
        iuia.CreatePropertyCondition(dll.UIA_ControlTypePropertyId, dll.UIA_ButtonControlTypeId),
        iuia.CreatePropertyCondition(dll.UIA_HelpTextPropertyId, tooltip))
    found = retry_if_gone(lambda: iuia.ElementFromHandle(window.handle).FindAll(dll.TreeScope_Descendants, condition))
    if found.Length != 1:
        raise RuntimeError(f"{found.Length} buttons with the tooltip \"{tooltip}\"")
    return UIAWrapper(UIAElementInfo(found.GetElement(0)))


def buttons_with_tooltips(window, tooltips):
    """{tooltip: the one Button with that tooltip (a pywinauto wrapper)} for several tooltips, from one cached UIA
    search of the window's Buttons (each search takes about 2 s while Logging & CSV Export shows its first state)."""
    uia = IUIA()
    dll, iuia = uia.UIA_dll, uia.iuia
    cache = iuia.CreateCacheRequest()
    cache.AddProperty(dll.UIA_HelpTextPropertyId)
    condition = iuia.CreatePropertyCondition(dll.UIA_ControlTypePropertyId, dll.UIA_ButtonControlTypeId)
    found = retry_if_gone(lambda: iuia.ElementFromHandle(window.handle).FindAllBuildCache(
        dll.TreeScope_Descendants, condition, cache))
    by_tooltip = {}
    for index in range(found.Length):
        element = found.GetElement(index)
        if element.CachedHelpText in tooltips:
            by_tooltip.setdefault(element.CachedHelpText, []).append(element)
    wrong = {tooltip: len(by_tooltip.get(tooltip, [])) for tooltip in tooltips if len(by_tooltip.get(tooltip, [])) != 1}
    if wrong:
        raise RuntimeError("buttons per tooltip: " + "; ".join(f"\"{tip}\": {count}" for tip, count in wrong.items()))
    return {tooltip: UIAWrapper(UIAElementInfo(by_tooltip[tooltip][0])) for tooltip in tooltips}


def snapshot(window):
    """Every control of a window, read once, in tree order (read again if a control goes away meanwhile)."""
    def read():
        seen = []
        for control in window.descendants():
            try:
                control_type = control.element_info.control_type or ""
            except Exception:
                control_type = ""
            seen.append(Seen(control, control_type, name_of(control), help_text(control), is_shown(control),
                             is_enabled(control)))
        return seen
    return retry_if_gone(read)


def find(seen, control_type=None, name=None, help=None, shown_only=False):
    """The controls of a snapshot with this type, exact name and exact tooltip (None = any)."""
    return [
        item for item in seen
        if (control_type is None or item.control_type == control_type)
        and (name is None or item.name == name)
        and (help is None or item.help == help)
        and (not shown_only or item.shown)
    ]


def shown_texts(seen):
    """Names of the shown Text controls, in tree order (for the test log)."""
    return [item.name for item in find(seen, control_type="Text", shown_only=True) if item.name]


def is_glyph(name):
    """True for a name made only of icon-font characters (Ikonli icons: Unicode private use area)."""
    return bool(name) and all(0xE000 <= ord(char) <= 0xF8FF or 0xF0000 <= ord(char) <= 0x10FFFD for char in name)


def scroll_pane_of(control):
    """The nearest ancestor with the UIA Scroll pattern (a JavaFX ScrollPane), or None."""
    node = control.parent()
    while node is not None:
        try:
            node.iface_scroll
            return node
        except Exception:
            node = node.parent()
    return None


def scroll_into_view(control, margin=10):
    """Scroll the nearest scroll pane so that ``control`` is wholly inside it; True if it is then.

    UIA reports a control scrolled out of a JavaFX ScrollPane as visible with its real place (CLAUDE.md §13), so the
    place is compared with the pane's rectangle, and the pane is moved with the Scroll pattern (SetScrollPercent).
    """
    pane = scroll_pane_of(control)
    if pane is None:
        return True
    view, rect = pane.rectangle(), control.rectangle()
    if view.top <= rect.top and rect.bottom <= view.bottom:
        return True
    scroll = pane.iface_scroll
    view_size = scroll.CurrentVerticalViewSize  # visible part, % of the content
    if not scroll.CurrentVerticallyScrollable or view_size <= 0 or view_size >= 100:
        return False
    content = view.height() * 100.0 / view_size
    hidden = content - view.height()
    offset = rect.top - view.top + scroll.CurrentVerticalScrollPercent / 100.0 * hidden
    scroll.SetScrollPercent(-1, max(0.0, min(100.0, (offset - margin) * 100.0 / hidden)))  # -1: no horizontal scroll
    time.sleep(POLL_INTERVAL)
    rect = control.rectangle()
    return view.top <= rect.top and rect.bottom <= view.bottom


def labels(seen):
    """(name, control) of the shown labels, once each, in tree order.

    UIA lists a JavaFX label twice: a Text and a child Text of the same name (its rectangle can differ by the label's
    padding, e.g. card titles), so a Text whose parent is a Text of the same name is left out.
    """
    found = []
    for item in find(seen, control_type="Text", shown_only=True):
        if not item.name:
            continue
        try:
            parent = item.control.parent()
            if parent.element_info.control_type == "Text" and name_of(parent) == item.name:
                continue
        except Exception:
            pass
        found.append((item.name, item.control))
    return found


def wait_until(condition, timeout):
    """Call ``condition`` until it returns something true or ``timeout`` seconds pass; return its last result.
    A poll during which a control went away (``is_gone_error``) counts as not yet."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            result = condition()
        except COMError as error:
            if not is_gone_error(error):
                raise
            result = None
        if result or time.monotonic() >= deadline:
            return result
        time.sleep(POLL_INTERVAL)


def process_windows(process_id):
    """Visible top-level windows of one process.

    On Windows an open drop-down list, an open menu and a dialog with an owner are not among them: UIA shows them under
    the main window (see ``list_entries``, ``open_menu`` and ``dialogs.dialogs``; seen 2026-12-10).
    """
    return Desktop(backend="uia").windows(process=process_id, visible_only=True)


def open_menu(menu_button, main_window):
    """Press a menu button (UIA Invoke) and return the items its menu shows, in order (``Seen``); the menu stays open.

    On Windows the open menu of a JavaFX MenuButton is a Menu of MenuItems under the main window (seen 2026-12-10,
    Help menu), so the items are the MenuItems that appear there; those already in the tree before (each window's
    "System" menu) are left out. Returns an empty list if none appear within MENU_OPEN_TIMEOUT.
    """
    before = {item.element_info.runtime_id for item in main_window.descendants(control_type="MenuItem")}
    menu_button.invoke()
    return wait_until(lambda: [item for item in find(snapshot(main_window), control_type="MenuItem")
                               if item.control.element_info.runtime_id not in before], MENU_OPEN_TIMEOUT)


def value_of(control):
    """The value a control shows: Value pattern (ComboBox, Edit), else its selected text, else its name."""
    try:
        return (control.iface_value.CurrentValue or "").strip()
    except Exception:
        pass
    try:
        return (control.selected_text() or "").strip()
    except Exception:
        return name_of(control)


def list_entries(combo, process_id, main_window):
    """Open a drop-down list, read its entries in order, and close it again.

    On Windows JavaFX shows the open list as a List of ListItems under the main window (not under the ComboBox and
    not in a window of its own; seen on the first real run, 2026-12-10), so the entries are the ListItems that appear
    there after expand(). The ComboBox and the other windows of the process are looked in too. Returns an empty list
    if none appear within LIST_OPEN_TIMEOUT.
    """
    before = {item.element_info.runtime_id for item in main_window.descendants(control_type="ListItem")}
    combo.expand()
    entries = []
    deadline = time.monotonic() + LIST_OPEN_TIMEOUT
    try:
        while not entries and time.monotonic() < deadline:
            items = combo.descendants(control_type="ListItem")
            if not items:
                items = [item for item in main_window.descendants(control_type="ListItem")
                         if item.element_info.runtime_id not in before]
            if not items:
                for window in process_windows(process_id):
                    if window.handle != main_window.handle:
                        items.extend(window.descendants(control_type="ListItem"))
            entries = [name_of(item) for item in items]
            if not entries:
                time.sleep(POLL_INTERVAL)
    finally:
        try:
            combo.collapse()
        except Exception:
            combo.type_keys("{ESC}")
    return entries
