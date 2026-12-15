"""The Logging & CSV Export view (LoggingView, CsvExportCard): its two cards read as values, its buttons by tooltip.

RECORD LOG: Status ("Recording" / "Not recording"), File, Folder, Elapsed ("00:00:05" while recording, else "-"),
Size ("6.5 KB", else "-"), the buttons Start Log / Stop Log / Open folder and the message beside them (the recorder's
last message, "Connect a device first" when there is none and no device). CONVERT LOG TO CSV: Log file, Product
("<product> (from the file name)", or a product list), Progress ("<n> %"), the buttons Choose... / Convert / Cancel /
Open folder and the message. Texts copied from LoggingView, LogRecorder and CsvExportCard (2.0.0-M1).

UIA (measured 2026-12-14): until the first Start Log of an AICS session, every UIA read with this view open is slow:
finding the view's content takes about 12 s, reading it 2-3 s, a status bar read 3 s, a button's Invoke 2.5 s (also
with no device). From the first Start Log on, the same reads take 0.05-0.15 s, also after Stop Log and Disconnect.
Likely an AICS defect (not confirmed). A label is two Texts (the label and its text); when a label changes, the
outer one has the new text first, so ``read`` takes the first of each pair.
"""

import re
import time
from pathlib import Path

from pywinauto.controls.uiawrapper import UIAWrapper
from pywinauto.uia_defines import IUIA
from pywinauto.uia_element_info import UIAElementInfo

from Frame_Work_AICS2.helpers.file_dialog import choose_file, open_dialog
from Frame_Work_AICS2.helpers.log_files import compare_csv, csv_of, expected_csv, read_csv
from Frame_Work_AICS2.helpers.ui_find import (
    MENU_OPEN_TIMEOUT, bring_to_front, buttons_with_tooltips, is_gone_error, retry_if_gone, wait_until,
)
from Frame_Work_AICS2.helpers.views import content_elements, element_texts, open_view, view_window_titles

VIEW = "Logging & CSV Export"
START_TOOLTIP = "Record every byte received from the device to a new log file."
STOP_TOOLTIP = "Stop recording and close the log file."
CHOOSE_TOOLTIP = "Choose a raw log file (.log)."
CONVERT_TOOLTIP = ("Write a CSV file with the same name next to the log. Angles in the unit chosen in the top bar "
                   "(degrees or radians).")
CANCEL_TOOLTIP = "Stop the conversion; no CSV file is kept."
TOOLTIPS = (START_TOOLTIP, STOP_TOOLTIP, CHOOSE_TOOLTIP, CONVERT_TOOLTIP, CANCEL_TOOLTIP)
CHOOSE_DIALOG = "Choose a log file"  # CsvExportCard.chooseLog: the native Open dialog's title

RECORDING, NOT_RECORDING = "Recording", "Not recording"
CONNECT_FIRST = "Connect a device first"
STOPPED_BY_USER = "Logging stopped."  # LogRecorder
STOPPED_BY_DISCONNECT = "Logging stopped: the device was disconnected."
STOPPED_BY_EXIT = "Logging stopped: the application was closed."
LOGGING_IN = "Logging in "  # + file name
FROM_FILE_NAME = " (from the file name)"
PRODUCT_UNKNOWN = "The file name does not tell the product: choose it."
CONVERTING = "Converting..."
CANCELLED = "Cancelled; no CSV file was written."
SAVED = re.compile(r"^Saved (?P<name>.+\.csv) \((?P<rows>\d+) rows\)\.$")
PERCENT = re.compile(r"^(\d+) %$")
ELAPSED = re.compile(r"^(\d{2}):(\d{2}):(\d{2})$")
SIZE = re.compile(r"^(\d+(?:\.\d)?) (B|KB|MB|GB)$")
REC = re.compile(r"^REC (\d{2}):(\d{2}):(\d{2})$")  # the status bar's log pill while recording
RECORD_TITLE, CONVERT_TITLE = "RECORD LOG", "CONVERT LOG TO CSV"
ELLIPSIS = "..."  # JavaFX's text overrun string
OWN_ELLIPSES = ("Choose...", CONVERTING)  # texts that end in "..." by themselves
FIRST_READ_TIMEOUT = 30  # s: the view's first reads (12 s to find its content before the first log)
CONVERT_TIMEOUT = 30  # s: a short log's conversion (0.1 s measured) with slow reads before the first log
END_SETTLE = 1.0  # s of reads after the conversion's end message, for labels whose UIA text lags behind


def is_cut_form(name, full):
    """True if ``name`` is ``full`` cut off by JavaFX ("Progr..." for "Progress")."""
    return name.endswith(ELLIPSIS) and name != full and full.startswith(name[:-len(ELLIPSIS)])


def once(names):
    """Names with each label's pair (outer Text, inner Text) as one: consecutive equal names are merged, and so is an
    inner Text showing the outer one cut off ("Progress", "Progr..."); when a label has just changed, its two Texts
    differ and the outer (new) one comes first, so it is the one kept by ``after``."""
    merged = []
    for name in names:
        if merged and (merged[-1] == name or is_cut_form(name, merged[-1])):
            continue
        merged.append(name)
    return merged


def cut_texts(view):
    """Texts of the view shown cut off by JavaFX (ending in "..." but not one of the view's own texts that do)."""
    return [name for name in element_texts(view.content) if name.endswith(ELLIPSIS) and name not in OWN_ELLIPSES]


def after(names, caption, start=0):
    """The name after the first ``caption`` at or after ``start``, or None."""
    try:
        index = names.index(caption, start)
    except ValueError:
        return None
    return names[index + 1] if index + 1 < len(names) else None


def size_in_bytes(text):
    """LogRecorder.sizeText back to bytes: (lowest, highest) the text can stand for, or None."""
    match = SIZE.match(text or "")
    if not match:
        return None
    number, unit = float(match.group(1)), match.group(2)
    factor = {"B": 1, "KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3}[unit]
    if unit == "B":
        return int(number), int(number)
    half = 0.05 if unit != "GB" else 0.005
    return (number - half) * factor, (number + half) * factor


def seconds_of(match):
    return int(match.group(1)) * 3600 + int(match.group(2)) * 60 + int(match.group(3))


class LoggingView:
    """The open Logging & CSV Export view of one main window: its content element and buttons, found once."""

    def __init__(self, window, log=None):
        self.window = window
        if VIEW not in view_window_titles(window):
            seconds = open_view(window, VIEW)
            if seconds is None:
                raise RuntimeError(f"{VIEW} did not open")
            if log is not None:
                log.append(f"{VIEW} opened {seconds:.1f} s after its sidebar button.")
        start = time.monotonic()
        self.content = content_elements(window)[VIEW]
        self.buttons = buttons_with_tooltips(window, TOOLTIPS)
        if log is not None:
            log.append(f"Its content and buttons found in {time.monotonic() - start:.1f} s.")

    def button(self, tooltip):
        return self.buttons[tooltip]

    def enabled(self):
        """{"Start Log": bool, ...} of the five buttons."""
        names = {START_TOOLTIP: "Start Log", STOP_TOOLTIP: "Stop Log", CHOOSE_TOOLTIP: "Choose...",
                 CONVERT_TOOLTIP: "Convert", CANCEL_TOOLTIP: "Cancel"}
        return {names[tip]: bool(button.element_info.element.CurrentIsEnabled) for tip, button in self.buttons.items()}

    def names(self):
        for attempt in range(3):
            try:
                return once(element_texts(self.content))
            except Exception as error:  # the content was rebuilt: find it again
                if not is_gone_error(error) or attempt == 2:
                    raise
                self.content = content_elements(self.window)[VIEW]
        return []

    def read(self):
        """{caption: value} of both cards: Status, File, Folder, Elapsed, Size, "log message"; Log file, Product,
        Progress, "csv message" ("" for an empty label or a product list, None if not found)."""
        names = self.names()
        values = {caption: after(names, caption) for caption in ("Status", "File", "Folder", "Elapsed", "Size")}
        first_folder = names.index("Open folder") if "Open folder" in names else None
        message = names[first_folder + 1] if first_folder is not None and first_folder + 1 < len(names) else None
        values["log message"] = "" if message in (None, CONVERT_TITLE) else message
        convert_at = names.index(CONVERT_TITLE) if CONVERT_TITLE in names else len(names)
        values["Log file"] = after(names, "Log file", convert_at)
        product = after(names, "Product", convert_at)
        values["Product"] = "" if product == "Progress" else product
        progress = after(names, "Progress", convert_at)
        values["Progress"] = progress if progress and PERCENT.match(progress) else ""
        second_folder = names.index("Open folder", convert_at) if "Open folder" in names[convert_at:] else None
        values["csv message"] = (names[second_folder + 1] if second_folder is not None
                                 and second_folder + 1 < len(names) else "")
        return values

    def wait(self, condition, timeout):
        """Read until ``condition(values)`` holds; return (values, seconds) or (last values, None)."""
        start = time.monotonic()
        last = {}

        def check():
            nonlocal last
            last = self.read()
            return condition(last)
        if wait_until(check, timeout):
            return last, time.monotonic() - start
        return last, None


def choose_log(view, process_id, path, timeout=FIRST_READ_TIMEOUT):
    """Choose... (mouse), type ``path`` into the native dialog, Open; return (card values once "Log file" shows the
    file's name, seconds) or (last values, None). RuntimeError if the dialog does not open or close."""
    handle = open_dialog(view.window, process_id, view.button(CHOOSE_TOOLTIP), CHOOSE_DIALOG)
    if handle is None:
        raise RuntimeError(f"the \"{CHOOSE_DIALOG}\" dialog did not open")
    if not choose_file(handle, path):
        raise RuntimeError(f"the \"{CHOOSE_DIALOG}\" dialog stayed open after choosing {path}")
    return view.wait(lambda values: values["Log file"] == path.name, timeout)


def convert(view, timeout=CONVERT_TIMEOUT, cancel_at=None):
    """Press Convert and read the card until the conversion ends ("Saved ...", "Cancelled; ..." or "The CSV file
    could not be written: ..."). ``cancel_at``: press Cancel at the first read showing at least this percent.
    Return (values at the end, seconds or None, changes [(seconds, csv message, progress)], cancelled at percent)."""
    changes, cancelled_at = [], None
    start = time.monotonic()
    view.button(CONVERT_TOOLTIP).invoke()
    values = {}
    while time.monotonic() - start < timeout:
        values = view.read()
        shown = (values["csv message"], values["Progress"])
        if not changes or changes[-1][1:] != shown:
            changes.append((round(time.monotonic() - start, 2),) + shown)
        message = values["csv message"]
        if SAVED.match(message) or message == CANCELLED or message.startswith("The CSV file could not be written"):
            ended = time.monotonic() - start
            settle_until = time.monotonic() + END_SETTLE  # a label's UIA text can lag behind the screen
            while time.monotonic() < settle_until:
                time.sleep(0.1)
                values = view.read()
                shown = (values["csv message"], values["Progress"])
                if changes[-1][1:] != shown:
                    changes.append((round(time.monotonic() - start, 2),) + shown)
            return values, ended, changes, cancelled_at
        percent = PERCENT.match(values["Progress"])
        if cancel_at is not None and cancelled_at is None and percent and int(percent.group(1)) >= cancel_at:
            view.button(CANCEL_TOOLTIP).invoke()
            cancelled_at = int(percent.group(1))
            changes.append((round(time.monotonic() - start, 2), "(Cancel pressed)", values["Progress"]))
    return values, None, changes, cancelled_at


def record(view, seconds, log, bar=None):
    """Start Log, wait ``seconds`` (PC clock), Stop Log. Return (file name, time.time() when Start's Invoke returned,
    when Stop's Invoke returned). Before the session's first log the Invoke takes about 2.5 s and AICS starts the log
    at its end (diagnostic log), so the wait is counted from its return. RuntimeError if recording does not start or
    stop."""
    pressed = time.time()
    view.button(START_TOOLTIP).invoke()
    started = time.time()
    values, shown_in = view.wait(lambda v: v["Status"] == RECORDING and (v["File"] or "-") != "-", FIRST_READ_TIMEOUT)
    if shown_in is None:
        raise RuntimeError(f"recording did not start: {describe(values)}")
    name = values["File"]
    time.sleep(max(0.0, seconds - (time.time() - started)))
    view.button(STOP_TOOLTIP).invoke()
    stopped = time.time()
    values, shown_in = view.wait(lambda v: v["Status"] == NOT_RECORDING, FIRST_READ_TIMEOUT)
    if shown_in is None:
        raise RuntimeError(f"recording did not stop: {describe(values)}")
    log.append(f"Recorded {name}: Start Log's Invoke took {started - pressed:.1f} s, Stop Log {stopped - started:.1f} s "
               f"after it returned; message \"{values['log message']}\".")
    return name, started, stopped


def product_lists(view):
    """The product lists (JavaFX ChoiceBox: UIA ComboBox) in the view's content; one while the CSV card asks for the
    product, none otherwise (a hidden control is not in the tree)."""
    uia = IUIA()
    dll = uia.UIA_dll
    condition = uia.iuia.CreatePropertyCondition(dll.UIA_ControlTypePropertyId, dll.UIA_ComboBoxControlTypeId)
    found = view.content.FindAll(dll.TreeScope_Descendants, condition)
    return [UIAWrapper(UIAElementInfo(found.GetElement(index))) for index in range(found.Length)]


def open_entries(window):
    """{name: element} of the MenuItems and ListItems under the main window, without the title bars' "System"."""
    uia = IUIA()
    dll, iuia = uia.UIA_dll, uia.iuia
    cache = iuia.CreateCacheRequest()
    cache.AddProperty(dll.UIA_NamePropertyId)
    condition = iuia.CreateOrCondition(
        iuia.CreatePropertyCondition(dll.UIA_ControlTypePropertyId, dll.UIA_MenuItemControlTypeId),
        iuia.CreatePropertyCondition(dll.UIA_ControlTypePropertyId, dll.UIA_ListItemControlTypeId))
    found = retry_if_gone(lambda: iuia.ElementFromHandle(window.handle).FindAllBuildCache(
        dll.TreeScope_Descendants, condition, cache))
    entries = {}
    for index in range(found.Length):
        element = found.GetElement(index)
        if element.CachedName and element.CachedName != "System":
            entries[element.CachedName] = element
    return entries


def choose_product(view, product, timeout=MENU_OPEN_TIMEOUT):
    """Open the CSV card's product list (UIA Expand, else a mouse click) and pick ``product`` (Invoke on a MenuItem,
    Select on a ListItem). Return the names the open list showed; RuntimeError if there is no list or no entry."""
    boxes = product_lists(view)
    if len(boxes) != 1:
        raise RuntimeError(f"{len(boxes)} product lists in the view")
    before = set(open_entries(view.window))
    try:
        boxes[0].iface_expand_collapse.Expand()
    except Exception:
        bring_to_front(view.window)
        boxes[0].click_input()
    shown = {}

    def opened():
        nonlocal shown
        shown = {name: element for name, element in open_entries(view.window).items() if name not in before}
        return product in shown
    if not wait_until(opened, timeout):
        raise RuntimeError(f"\"{product}\" not in the open product list (entries seen: {sorted(shown)})")
    entry = UIAWrapper(UIAElementInfo(shown[product]))
    try:
        entry.iface_invoke.Invoke()
    except Exception:
        entry.iface_selection_item.Select()
    return list(shown)


def converted_checks(log_path, product, radians, values, label=""):
    """Named checks of a finished conversion of ``log_path`` and log text: the card says "Saved <name>.csv (<n>
    rows)." with n = the CSV's rows and Progress "100 %" ("" for an empty log: LogToCsv reports no progress then);
    the CSV is next to the log with no ".csv.part" left, UTF-8 without BOM with LF line ends; and it equals, line by
    line, the CSV that AICS's rules give for the log's bytes (log_files.expected_csv). Return (checks, text)."""
    csv = csv_of(log_path)
    part = Path(str(csv) + ".part")
    data = log_path.read_bytes()
    saved = SAVED.match(values.get("csv message") or "")
    lines, form = read_csv(csv) if csv.exists() else ([], ["was not found"])
    expected, trigger = expected_csv(data, product, radians)
    differences = compare_csv(lines, expected)
    wanted_progress = "100 %" if data else ""
    trigger_text = f"0x{trigger:04X}" if trigger is not None else "(no trigger)"
    text = (f"{label}{csv}: " + (f"{len(lines) - 1} rows of {len(lines[0].split(','))} columns" if lines else "no lines")
            + f"; expected {len(expected) - 1} rows (one per {trigger_text} frame) of "
            f"{len(expected[0].split(','))} columns; card: \"{values.get('csv message')}\", Progress "
            f"\"{values.get('Progress')}\"" + (f"; the file {', '.join(form)}" if form else "")
            + (f"; .part file left: {part}" if part.exists() else "") + "."
            + ("\nDifferences: " + "\n  ".join(differences) if differences else ""))
    checks = {
        f"{label}The card says \"Saved {csv.name} (<n> rows).\" with n = the CSV's rows, Progress "
        f"\"{wanted_progress}\"": (
            bool(saved) and saved.group("name") == csv.name and lines != []
            and int(saved.group("rows")) == len(lines) - 1 and values.get("Progress") == wanted_progress),
        f"{label}The CSV is next to the log, no .csv.part left, UTF-8 without BOM, LF line ends": (
            csv.exists() and not part.exists() and not form),
        f"{label}The CSV equals AICS's conversion rules line by line ({'radians' if radians else 'degrees'}: header "
        f"of {len(expected[0].split(','))} columns, one row per {trigger_text} frame, the latest values at the "
        "column's decimals)": csv.exists() and not differences,
    }
    return checks, text


def describe(values, keys=None):
    keys = keys or list(values)
    return ", ".join(f"{key} \"{values.get(key)}\"" for key in keys)
