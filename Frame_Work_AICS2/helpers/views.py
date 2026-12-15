"""View windows of AICS v2: the title of the open view window, opening one from the sidebar, closing it.

A view opened from the sidebar is a window inside the main window: its title bar is the title Text, the view's icon
and three icon-only buttons found by tooltip (Minimise, Maximise, "Close this view."), in that tree order.
"""

import ctypes
import time
from dataclasses import dataclass

from pywinauto.uia_defines import IUIA

from Frame_Work_AICS2.helpers.ui_find import (
    bring_to_front, find, help_text, is_glyph, is_shown, name_of, open_menu, retry_if_gone, snapshot, wait_until,
)

CLOSE_TOOLTIP = "Close this view."
MINIMISE_TOOLTIP = "Minimise. Click the view's sidebar icon to restore it."
MAXIMISE_TOOLTIP = "Maximise: fill the work area."
RESTORE_TOOLTIP = "Restore the earlier size."  # the Maximise button's tooltip while maximised
WINDOWS_MENU_TOOLTIP = "Windows: arrange, minimise, restore or close the open views."  # TopBar.windowsMenu
WELCOME_TITLE = "Welcome to INS Connect Suite"
VIEW_OPEN_TIMEOUT = 5  # s: from the sidebar click to the view window's title being shown
# Logging & CSV Export: until the first Start Log of an AICS session every UIA read with it open takes seconds (likely
# AICS defect, CLAUDE.md §13): 5-9 s on the team PC (2026-12-10), 39-46 s on the user's PC (2026-12-15)
SLOW_VIEW_OPEN_TIMEOUT = 60  # s: from the sidebar click to its window's title being shown
SLOW_VIEW_NOTE_AFTER = 15  # s: a longer time is logged as an observation (the slow reads), not failed
VIEW_CLOSE_TIMEOUT = 5  # s: from "Close this view." to the window being gone


def close_buttons_shown(window):
    return retry_if_gone(lambda: [button for button in window.descendants(control_type="Button")
                                  if help_text(button) == CLOSE_TOOLTIP and is_shown(button)])


def _texts_and_buttons(window):
    """(name, help text, is a button) of every Text and Button of the window, in tree order, from one cached UIA call
    (much faster than a snapshot while Logging & CSV Export is open)."""
    uia = IUIA()
    dll, iuia = uia.UIA_dll, uia.iuia
    cache = iuia.CreateCacheRequest()
    for prop in (dll.UIA_NamePropertyId, dll.UIA_HelpTextPropertyId, dll.UIA_ControlTypePropertyId):
        cache.AddProperty(prop)
    condition = iuia.CreateOrCondition(
        iuia.CreatePropertyCondition(dll.UIA_ControlTypePropertyId, dll.UIA_TextControlTypeId),
        iuia.CreatePropertyCondition(dll.UIA_ControlTypePropertyId, dll.UIA_ButtonControlTypeId))
    def read():
        found = iuia.ElementFromHandle(window.handle).FindAllBuildCache(dll.TreeScope_Descendants, condition, cache)
        items = []
        for index in range(found.Length):
            element = found.GetElement(index)
            items.append((element.CachedName or "", element.CachedHelpText or "",
                          element.CachedControlType == dll.UIA_ButtonControlTypeId))
        return items
    return retry_if_gone(read)


def window_texts(window):
    """Names of every Text of the window that is not an icon, in tree order (one cached UIA call)."""
    return [name for name, _, is_button in _texts_and_buttons(window) if not is_button and name and not is_glyph(name)]


def content_elements(window):
    """{view title: UIA element of the view window's content}: the first Pane (a live view's ScrollPane) or List (Raw
    Data's lines) after the window's "Close this view." button, as ``layout`` reads it. Reading only these is much
    faster than the whole window (2026-12-14, GNSS + Raw Data tiled: 0.18 s + 0.02 s against 0.73 s a read). A window
    without either (URFR, 2026-12-15) is left out: the next Close button starts the next window."""
    uia = IUIA()
    dll, iuia = uia.UIA_dll, uia.iuia
    cache = iuia.CreateCacheRequest()
    for prop in (dll.UIA_NamePropertyId, dll.UIA_HelpTextPropertyId, dll.UIA_ControlTypePropertyId):
        cache.AddProperty(prop)
    kinds = [iuia.CreatePropertyCondition(dll.UIA_ControlTypePropertyId, kind) for kind in (
        dll.UIA_TextControlTypeId, dll.UIA_ButtonControlTypeId, dll.UIA_PaneControlTypeId, dll.UIA_ListControlTypeId)]
    condition = iuia.CreateOrCondition(iuia.CreateOrCondition(kinds[0], kinds[1]),
                                       iuia.CreateOrCondition(kinds[2], kinds[3]))

    def read():
        found = iuia.ElementFromHandle(window.handle).FindAllBuildCache(dll.TreeScope_Descendants, condition, cache)
        contents, last_text, waiting = {}, None, None
        for index in range(found.Length):
            element = found.GetElement(index)
            kind, name = element.CachedControlType, element.CachedName or ""
            if kind == dll.UIA_TextControlTypeId and name and not is_glyph(name):
                last_text = name
            elif kind == dll.UIA_ButtonControlTypeId and element.CachedHelpText == CLOSE_TOOLTIP:
                waiting = last_text  # the title: the last text before the Close button
            elif kind in (dll.UIA_PaneControlTypeId, dll.UIA_ListControlTypeId) and waiting is not None:
                contents[waiting] = element
                waiting = None
        return contents
    return retry_if_gone(read)


def element_texts(element):
    """Names of every Text inside ``element`` that is not an icon, in tree order (one cached UIA call)."""
    uia = IUIA()
    dll, iuia = uia.UIA_dll, uia.iuia
    cache = iuia.CreateCacheRequest()
    cache.AddProperty(dll.UIA_NamePropertyId)
    condition = iuia.CreatePropertyCondition(dll.UIA_ControlTypePropertyId, dll.UIA_TextControlTypeId)
    found = element.FindAllBuildCache(dll.TreeScope_Descendants, condition, cache)
    names = (found.GetElement(index).CachedName for index in range(found.Length))
    return [name for name in names if name and not is_glyph(name)]


def view_window_titles(window):
    """Titles of the open view windows, in tree order: for each "Close this view." button, the last text before it in
    the tree that is not an icon. A view window's title bar is, in tree order, title, view icon, Minimise, Maximise,
    Close; view windows overlap, so texts of another window can share the title's row (a position rule picked
    Configuration's "Lever arm" for Health Byte Decoder, 2026-12-10). Hidden controls are not in the tree."""
    items = _texts_and_buttons(window)
    titles = []
    for index, (_, help_text, is_button) in enumerate(items):
        if not (is_button and help_text == CLOSE_TOOLTIP):
            continue
        title = ""
        for name, earlier_help, earlier_button in reversed(items[:index]):
            if earlier_button and earlier_help == CLOSE_TOOLTIP:
                break  # the previous view window: this one has no title text
            if not earlier_button and name and not is_glyph(name):
                title = name
                break
        titles.append(title)
    return titles


def open_view(window, view, timeout=None):
    """Press a view's sidebar button (UIA Invoke) and wait for a view window titled ``view``; return the seconds until
    it was seen (compare with the limit: the last read may finish late), or None."""
    timeout = timeout or (SLOW_VIEW_OPEN_TIMEOUT if view == "Logging & CSV Export" else VIEW_OPEN_TIMEOUT)
    buttons = find(snapshot(window), control_type="Button", name=view)
    if len(buttons) != 1:
        raise RuntimeError(f"{len(buttons)} sidebar buttons named \"{view}\"")
    bring_to_front(window)
    start = time.monotonic()
    buttons[0].control.invoke()
    if wait_until(lambda: view in view_window_titles(window), timeout):
        return time.monotonic() - start
    return None


def close_all_views(window):
    """Press every shown "Close this view." button; True once none is left (within VIEW_CLOSE_TIMEOUT)."""
    for button in close_buttons_shown(window):
        try:
            button.invoke()
        except Exception:
            pass
    return bool(wait_until(lambda: not close_buttons_shown(window), VIEW_CLOSE_TIMEOUT))


def text_shown(window, text):
    return retry_if_gone(lambda: any(name_of(item) == text and is_shown(item)
                                     for item in window.descendants(control_type="Text")))


@dataclass
class ViewFrame:
    """One open view window as read by ``layout``; rectangles are (left, top, right, bottom) on the screen."""

    title: str
    title_rect: tuple
    maximise_help: str  # MAXIMISE_TOOLTIP, or RESTORE_TOOLTIP while maximised
    close_rect: tuple
    content_rect: tuple  # the first Pane or List after the title bar: the view's content (None if neither)


def layout(window):
    """(sidebar rectangle, [ViewFrame] in tree order) from one cached UIA read of the Texts, Buttons, Panes and Lists.

    View windows are not UIA elements themselves (only their controls are), so a window is seen through its title
    bar and its content: the first Pane (a ScrollPane: measured 2026-12-11, Velocity's starts 18 px inside the
    window's left, right and bottom edges) or, for Raw Data, which has none, its List of lines. The sidebar is the
    first Pane in the tree; the work area lies right of it, from its top to its bottom (the sidebar fills the height
    between the top bar and the status bar)."""
    uia = IUIA()
    dll, iuia = uia.UIA_dll, uia.iuia
    cache = iuia.CreateCacheRequest()
    for prop in (dll.UIA_NamePropertyId, dll.UIA_HelpTextPropertyId, dll.UIA_ControlTypePropertyId,
                 dll.UIA_BoundingRectanglePropertyId):
        cache.AddProperty(prop)
    kinds = (dll.UIA_TextControlTypeId, dll.UIA_ButtonControlTypeId, dll.UIA_PaneControlTypeId,
             dll.UIA_ListControlTypeId)
    of_kind = [iuia.CreatePropertyCondition(dll.UIA_ControlTypePropertyId, kind) for kind in kinds]
    condition = iuia.CreateOrCondition(iuia.CreateOrCondition(of_kind[0], of_kind[1]),
                                       iuia.CreateOrCondition(of_kind[2], of_kind[3]))

    def read():
        found = iuia.ElementFromHandle(window.handle).FindAllBuildCache(dll.TreeScope_Descendants, condition, cache)
        items = []
        for index in range(found.Length):
            element = found.GetElement(index)
            rect = element.CachedBoundingRectangle
            kind = {kinds[0]: "Text", kinds[1]: "Button", kinds[2]: "Pane", kinds[3]: "List"}[
                element.CachedControlType]
            items.append((kind, element.CachedName or "", element.CachedHelpText or "",
                          (rect.left, rect.top, rect.right, rect.bottom)))
        return items

    items = retry_if_gone(read)
    sidebar, frames = None, []
    for index, (kind, name, help_text, rect) in enumerate(items):
        if kind == "Pane" and sidebar is None and not frames:
            sidebar = rect
        elif kind in ("Pane", "List") and frames and frames[-1].content_rect is None:
            frames[-1].content_rect = rect
        elif kind == "Button" and help_text == CLOSE_TOOLTIP:
            title, title_rect, maximise_help = "", None, ""
            for earlier_kind, earlier_name, earlier_help, earlier_rect in reversed(items[:index]):
                if earlier_kind == "Button" and earlier_help in (MAXIMISE_TOOLTIP, RESTORE_TOOLTIP):
                    maximise_help = maximise_help or earlier_help
                elif earlier_kind == "Button" and earlier_help == CLOSE_TOOLTIP:
                    break
                elif earlier_kind == "Text" and earlier_name and not is_glyph(earlier_name):
                    title, title_rect = earlier_name, earlier_rect
                    break
            frames.append(ViewFrame(title, title_rect, maximise_help, rect, None))
    return sidebar, frames


def window_button(window, view, tooltip):
    """The title bar button with ``tooltip`` of the view window titled ``view`` (UIA wrapper)."""
    seen = snapshot(window)
    texts_and_buttons = [item for item in seen if item.control_type in ("Text", "Button")]
    for index, item in enumerate(texts_and_buttons):
        if item.control_type == "Button" and item.help == tooltip:
            for earlier in reversed(texts_and_buttons[:index]):
                if earlier.control_type == "Text" and earlier.name and not is_glyph(earlier.name):
                    if earlier.name == view:
                        return item.control
                    break
    raise RuntimeError(f"No \"{tooltip}\" button in a view window titled \"{view}\"")


def display_scale(window):
    """Screen pixels per JavaFX pixel: the window's DPI / 96 (1.25 on the team PC: the 248 px sidebar is 310 px)."""
    return ctypes.windll.user32.GetDpiForWindow(window.handle) / 96


def overlap(first, second):
    """True if two (left, top, right, bottom) rectangles share an area."""
    return first[0] < second[2] and second[0] < first[2] and first[1] < second[3] and second[1] < first[3]


def visible_parts(frame):
    """The parts of a view window that can be measured: its title bar band (title Text to Close button) and its
    content (Pane or List), if it has one."""
    band = (frame.title_rect[0], frame.close_rect[1], frame.close_rect[2], frame.close_rect[3])
    return [band] + ([frame.content_rect] if frame.content_rect else [])


def choose_in_windows_menu(window, item):
    """Open the Windows menu (UIA Invoke on its icon-only button, found by tooltip) and choose ``item`` (UIA Invoke:
    Tile, Cascade, Minimise all, Restore all, Close all); return the names of the items the menu showed."""
    buttons = find(snapshot(window), control_type="Button", help=WINDOWS_MENU_TOOLTIP)
    if len(buttons) != 1:
        raise RuntimeError(f"{len(buttons)} buttons with the tooltip \"{WINDOWS_MENU_TOOLTIP}\"")
    bring_to_front(window)
    items = open_menu(buttons[0].control, window) or []
    names = [entry.name for entry in items]
    chosen = [entry for entry in items if entry.name == item]
    if len(chosen) != 1:
        raise RuntimeError(f"The Windows menu shows {names}, not one \"{item}\"")
    chosen[0].control.invoke()
    return names
