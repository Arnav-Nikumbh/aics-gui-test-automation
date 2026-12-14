"""File > Start Log, Stop Log and Export Log To CSV of a GUI, and the files they write.

A GUI writes ``<serial>_<dd-mm-yyyy-HH-MM-SS>.log`` in the folder it was started from (the project
root), named after the second the log starts in, and exports ``<same name>.csv`` next to the log it is
given. The file dialog of the export is a native one: UIA cannot see it, so it is driven through Win32.
"""

import shutil
import time
from pathlib import Path

import win32con
import win32gui
from pywinauto import Desktop, mouse

from Frame_Work_PLX3N.helpers import connection_checks as checks


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ARCHIVE_DIR = PROJECT_ROOT / "HW TEST REPORT" / "Logs"  # where the test moves the logs and CSVs it made
MENU_ITEMS = ("Start Log", "Stop Log", "Export Log To CSV")
MENU_TIMEOUT = 5
DIALOG_TIMEOUT = 20
EXPORT_TIMEOUT = 30
SETTLE_SECONDS = 0.5  # a file whose size did not change for this long is complete


def snapshot(pattern):
    """``{path: (modified, size)}`` of the project root's files that match ``pattern`` (``*.log``, ``*.csv``)."""
    found = {}
    for path in PROJECT_ROOT.glob(pattern):
        try:
            if path.is_file():
                stat = path.stat()
                found[path.resolve()] = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            continue
    return found


def wait_new_file(pattern, before, timeout):
    """The newest file matching ``pattern`` that is not in the ``before`` snapshot, or None after ``timeout``."""
    deadline = time.monotonic() + timeout
    while True:
        new = [path for path in snapshot(pattern) if path not in before]
        if new:
            return max(new, key=lambda path: path.stat().st_mtime)
        if time.monotonic() > deadline:
            return None
        time.sleep(0.1)


def wait_complete(path, timeout=10):
    """Wait until ``path`` has a size that does not change; return the size (None if it never settled)."""
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        size = path.stat().st_size
        if size and size == last:
            return size
        last = size
        time.sleep(SETTLE_SECONDS)
    return None


def _open_file_menu(window):
    checks.bring_to_front(window)
    window.child_window(title="File", control_type="MenuItem").click_input()


def _menu_item(window, title):
    item = window.child_window(title=title, control_type="MenuItem")
    item.wait("exists visible", timeout=MENU_TIMEOUT)  # "ready" would also wait for it to be enabled
    return item


def _enabled_item(window, title):
    item = _menu_item(window, title)
    if not item.is_enabled():
        window.type_keys("{ESC}")
        raise RuntimeError(f"File > {title} is disabled.")
    return item


def _menu_items(window):
    """``{title: item}`` of the open File menu. One walk of the window finds all three items (0.7 s); looking each one
    up with child_window takes ~2.7 s per item on JavaFX."""
    deadline = time.monotonic() + MENU_TIMEOUT
    while True:
        items = {item.window_text(): item for item in window.descendants(control_type="MenuItem")}
        missing = [title for title in MENU_ITEMS if title not in items]
        if not missing:
            return items
        if time.monotonic() > deadline:
            raise RuntimeError(f"File menu items not found: {missing}")
        time.sleep(0.2)


def menu_states(window):
    """``{item: enabled}`` of Start Log, Stop Log and Export Log To CSV; the menu is closed again."""
    _open_file_menu(window)
    try:
        items = _menu_items(window)
        return {title: items[title].is_enabled() for title in MENU_ITEMS}
    finally:
        window.type_keys("{ESC}")


def start_log(window):
    """Click File > Start Log; return ``time.monotonic()`` right after the click."""
    _open_file_menu(window)
    _enabled_item(window, "Start Log").click_input()
    return time.monotonic()


def stop_log_at(window, deadline):
    """Open File > Stop Log, keep the menu open until ``deadline`` (``time.monotonic()``), click it.

    Returns ``time.monotonic()`` right after the click. Opening the menu takes about a second, so call this
    a few seconds before the deadline.
    """
    _open_file_menu(window)
    item = _menu_items(window)["Stop Log"]
    if not item.is_enabled():
        window.type_keys("{ESC}")
        raise RuntimeError("File > Stop Log is disabled.")
    # Asking a JavaFX control for its position takes up to a second, so do it now, not at the deadline.
    point = item.rectangle().mid_point()
    mouse.move(coords=(point.x, point.y))
    while time.monotonic() < deadline:
        time.sleep(0.01)
    mouse.click(coords=(point.x, point.y))
    return time.monotonic()


def _open_dialog():
    deadline = time.monotonic() + DIALOG_TIMEOUT
    while time.monotonic() < deadline:
        for candidate in Desktop(backend="win32").windows(class_name="#32770"):
            if (candidate.window_text() or "").strip().casefold() == "open":
                return candidate.handle
        time.sleep(0.2)
    raise TimeoutError("The Export Log To CSV file dialog did not appear.")


def _choose_file(handle, path, timeout=3, attempts=3):
    """Enter ``path`` in the dialog's File name box and press Open."""
    dialog = Desktop(backend="win32").window(handle=handle)
    for _ in range(attempts):
        dialog.child_window(class_name="ComboBoxEx32").child_window(class_name="Edit").set_edit_text(str(path))
        win32gui.PostMessage(handle, win32con.WM_COMMAND, win32con.IDOK, 0)
        deadline = time.monotonic() + timeout
        while win32gui.IsWindow(handle) and time.monotonic() < deadline:
            time.sleep(0.2)
        if not win32gui.IsWindow(handle):
            return
    raise AssertionError(f"The file dialog stayed open after choosing {path}.")


def export_csv(window, log_path):
    """File > Export Log To CSV for ``log_path``; return the CSV's path, or None if none appeared in time."""
    csv_path = Path(log_path).with_suffix(".csv")
    before = snapshot("*.csv").get(csv_path)
    for attempt in (1, 2):
        _open_file_menu(window)
        try:
            _enabled_item(window, "Export Log To CSV").click_input()
            break
        except RuntimeError:
            raise  # the item is disabled: nothing to retry
        except Exception as error:
            # A File menu that did not open (or closed again) is a UI flake, not what is under test: try once more.
            print(f"[WARN] File > Export Log To CSV not clickable (attempt {attempt}): {type(error).__name__}", flush=True)
            if attempt == 2:
                raise
            window.type_keys("{ESC}")
    _choose_file(_open_dialog(), log_path)

    deadline = time.monotonic() + EXPORT_TIMEOUT
    while time.monotonic() < deadline:
        now = snapshot("*.csv").get(csv_path)
        if now is not None and now != before and now[1] > 0:
            if wait_complete(csv_path) is not None:
                return csv_path
        time.sleep(0.2)
    return None


def delete(paths):
    """Delete the files; return the ones deleted (a file that cannot be deleted stays)."""
    deleted = []
    for path in paths:
        try:
            Path(path).unlink()
            deleted.append(Path(path))
        except OSError as error:
            print(f"[WARN] Could not delete {path}: {type(error).__name__}: {error}", flush=True)
    return deleted


def archive(paths):
    """Move the files into ``ARCHIVE_DIR``; return where they went (a file that cannot be moved stays)."""
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    moved = []
    for path in paths:
        try:
            moved.append(Path(shutil.move(str(path), str(ARCHIVE_DIR / Path(path).name))))
        except OSError as error:
            print(f"[WARN] Could not move {path}: {type(error).__name__}: {error}", flush=True)
    return moved
