"""GEN-003: About dialog - Help > About shows a modal dialog with the version and every device description.

Steps: start AICS v2 with run-app.ps1 (no device and no simulator needed: nothing here depends on a connection), wait
for the start screen, press the Help button (UIA Invoke), click "About Aeron INS Connect Suite" with the mouse, read
the dialog, click the main window's sidebar toggle with the mouse while the dialog is open, press OK (UIA Invoke).
The About item is clicked with the mouse because UIA Invoke on it does not return while the dialog is open (seen
2026-12-10), so the AICS window is brought to the front first and the mouse must not be used during the run.
Expected:
  - exactly one Help button (tooltip "Help: version and licence information.") is shown; pressing it opens a menu
    whose only item is "About Aeron INS Connect Suite" within MENU_OPEN_TIMEOUT;
  - choosing it opens a dialog titled "About Aeron INS Connect Suite" within DIALOG_OPEN_TIMEOUT;
  - the dialog is modal: its UIA modal flag is set, Windows reports the main window disabled while it is open, and a
    mouse click on the sidebar toggle (top left, outside the dialog), made while the dialog is the window in front,
    leaves the sidebar as it was and the dialog open;
  - the dialog shows "Aeron INS Connect Suite", "Version <version>", the description, the link "Visit our Website"
    (not clicked: it opens a browser), the copyright, "Device descriptions:" and exactly one line
    "<product>   v<version>   <12-character hash>" for each of the five products, and no "Not loaded:" line;
  - beyond the workbook (AICS-HLR-QA-004, user's approval 2026-12-10): each line's version and hash are those of the
    product's descriptor file in the aics-core build AICS runs from (its descriptorVersion and the first 12
    characters of its SHA-256), read from the class path run-app.ps1 wrote for this start (%TEMP%\\aics-app.cp);
  - its only button is OK (besides the title bar's Close), and OK closes it within DIALOG_CLOSE_TIMEOUT, after which
    the main window takes input again and still shows "Connect".
Times run from the action until the test has seen the result and are compared with their limits.
Not checked: the logo (not visible through UIA), the dialog's theme and colours, the order of the lines (logged),
closing with the title bar's Close or Esc.
Side effects: if the mouse click did collapse the sidebar (the dialog not modal), the sidebar is expanded again after
OK and that is logged. If the sidebar starts collapsed it is expanded first (as in GEN-001). AICS is ended at the end
by killing java.exe, so the exit question does not appear (that is GEN-080).
If AICS2_ROOT is not set, run-app.ps1 fails, or AICS is already open, the row fails with the reason.
"""

import hashlib
import json
import re
import sys
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.app_config import APP_NAME, EXPECTED_VERSION
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.dialogs import (
    DIALOG_CLOSE_TIMEOUT, DIALOG_OPEN_TIMEOUT, find_dialog, in_title_bar, is_foreground, is_modal, owner_handle,
    takes_input,
)
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import (
    SIDEBAR_TOGGLE_TOOLTIP, connect_button_shown, expand_sidebar_if_collapsed, heading_shown, wait_for_start_screen,
)
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import (
    MENU_OPEN_TIMEOUT, bring_to_front, find, open_menu, snapshot, wait_until,
)

HELP_TOOLTIP = "Help: version and licence information."
ABOUT = f"About {APP_NAME}"  # the menu item and the dialog title
VERSION_TEXT = f"Version {EXPECTED_VERSION}"
DESCRIPTION = "This software tool helps visualise INS output parameters and configure INS settings."
LINK = "Visit our Website"
COPYRIGHT = "Copyright © 2026, Aeron Systems Pvt. Ltd. ALL RIGHTS RESERVED"
DESCRIPTORS_HEADING = "Device descriptions:"
NOT_LOADED = "Not loaded:"
PRODUCTS = ("PLX2-NS10", "PLX3-N", "OCT2-NS7300D-01A", "OCT3-NS7700T", "OCT3-NS7710-HP")  # descriptors/index.json
DESCRIPTOR_LINE = re.compile(r"^(.+?)   v(\S*)   (\S*)$")  # AboutDialog: name + "   v" + version + "   " + checksum
SHORT_HASH = re.compile(r"^[0-9a-f]{12}$")
CLASS_PATH_FILE = Path(tempfile.gettempdir()) / "aics-app.cp"  # written by run-app.ps1 at every start
CLICK_SETTLE = 1.5  # s: given to the click on the main window to take effect (it should do nothing)


def labels(seen):
    """Names of the shown Text controls, once per label (UIA lists a JavaFX label twice: a Text and its child)."""
    names, places = [], set()
    for item in find(seen, control_type="Text", shown_only=True):
        rect = item.control.rectangle()
        place = (item.name, rect.left, rect.top, rect.right, rect.bottom)
        if item.name and place not in places:
            places.add(place)
            names.append(item.name)
    return names


def glyph_names(name):
    """A name made of icon-font characters as code points (e.g. U+F0625), else the name itself."""
    if name and all(0xF0000 <= ord(char) <= 0xFFFFD for char in name):
        return " ".join(f"U+{ord(char):04X}" for char in name)
    return name


def built_descriptors():
    """{product name: (descriptorVersion, first 12 hex characters of SHA-256)} of the descriptor files in the
    aics-core jar (or classes folder) on the class path run-app.ps1 started AICS with, and where they were read."""
    entries = [entry for entry in CLASS_PATH_FILE.read_text(encoding="utf-8").strip().split(";")
               if re.search(r"aics-core", entry)]
    if len(entries) != 1:
        raise RuntimeError(f"{len(entries)} aics-core entries in {CLASS_PATH_FILE}: {entries}")
    source = Path(entries[0])
    if source.is_dir():
        def read(name):
            return (source / name).read_bytes()
    else:
        jar = zipfile.ZipFile(source)

        def read(name):
            return jar.read(name)
    found = {}
    for file_name in json.loads(read("descriptors/index.json"))["products"]:
        content = read(f"descriptors/products/{file_name}")
        descriptor = json.loads(content)
        found[descriptor["identity"]["name"]] = (descriptor.get("descriptorVersion", "?"),
                                                 hashlib.sha256(content).hexdigest()[:12])
    built = datetime.fromtimestamp(source.stat().st_mtime)
    return found, f"{source} (modified {built:%Y-%m-%d %H:%M:%S})"


def main():
    row = Row(
        "GEN-003",
        "About dialog",
        f"The Help button (tooltip \"{HELP_TOOLTIP}\") opens a menu with one item, \"{ABOUT}\". Choosing it opens, "
        f"within {DIALOG_OPEN_TIMEOUT} s, a modal dialog of that title (the main window takes no mouse input "
        f"meanwhile) showing \"{APP_NAME}\", \"{VERSION_TEXT}\", the description, the link \"{LINK}\", the copyright, "
        f"\"{DESCRIPTORS_HEADING}\" and one line per product (all 5) with a version and a 12-character hash that "
        f"match the descriptor files AICS runs with, and no \"{NOT_LOADED}\" line. Its only button is OK, which "
        f"closes it within {DIALOG_CLOSE_TIMEOUT} s.",
    )
    running, log, fatal_error = None, [], None
    try:
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
        else:
            window = running.window
            log.append(f"Window \"{window.window_text()}\" ready {running.start_seconds:.1f} s after launch "
                       f"(run-app.ps1 output: {running.output_path.name}).")
            wait_for_start_screen(window, log)

            helps = find(snapshot(window), control_type="Button", help=HELP_TOOLTIP, shown_only=True)
            menu_items, menu_in, dialog, opened_in, opened = [], None, None, None, False
            if len(helps) == 1:
                bring_to_front(window)  # before opening the menu: bringing the window forward later closes it
                started = time.monotonic()
                menu_items = open_menu(helps[0].control, window)
                menu_in = time.monotonic() - started
                log.append(f"Help button: {helps[0].control_type} named {glyph_names(helps[0].name)}; menu items "
                           f"{[item.name for item in menu_items] or 'none'} {menu_in:.2f} s after pressing it.")
                abouts = [item for item in menu_items if item.name == ABOUT]
                if abouts:
                    started = time.monotonic()
                    abouts[0].control.click_input()
                    dialog = wait_until(lambda: find_dialog(window, running.process_id, ABOUT), DIALOG_OPEN_TIMEOUT)
                    opened_in = time.monotonic() - started
                    opened = dialog is not None and opened_in <= DIALOG_OPEN_TIMEOUT
            else:
                log.append(f"{len(helps)} shown buttons with the tooltip \"{HELP_TOOLTIP}\", so the menu was not "
                           "opened.")

            seen, texts, links, dialog_buttons, title_bar_buttons, modal = [], [], [], [], [], None
            main_disabled = in_front = headings_kept = still_open = closed = back_to_input = connect_back = False
            closed_in, descriptor_lines, collapsed_by_click = None, {}, False
            if dialog is not None:
                owned = owner_handle(dialog) == window.handle
                log.append(f"Dialog \"{ABOUT}\" in the UI tree {opened_in:.2f} s after the click on the menu item; "
                           f"owned by the main window: {'yes' if owned else 'no'}.")
                seen = snapshot(dialog)
                texts = labels(seen)
                links = find(seen, control_type="Hyperlink", shown_only=True)
                buttons = find(seen, control_type="Button")  # sorted now: a closed dialog's tree can't be read
                dialog_buttons = [item for item in buttons if not in_title_bar(item.control)]
                title_bar_buttons = [item.name for item in buttons if in_title_bar(item.control)]
                modal = is_modal(dialog)

                main_disabled = not takes_input(window)
                headings_before = bool(heading_shown(window))
                toggles = find(snapshot(window), control_type="Button", help=SIDEBAR_TOGGLE_TOOLTIP)
                if len(toggles) == 1:
                    in_front = is_foreground(dialog)  # else the click could land in another program's window
                    toggles[0].control.click_input()  # the dialog is in front; no bring_to_front, it would move focus
                    time.sleep(CLICK_SETTLE)
                    headings_after = bool(heading_shown(window))
                    headings_kept = headings_before and headings_after
                    collapsed_by_click = headings_before and not headings_after
                    still_open = find_dialog(window, running.process_id, ABOUT) is not None
                    log.append(f"While the dialog was open: Windows reports the main window "
                               f"{'disabled' if main_disabled else 'enabled'}; the dialog was "
                               f"{'' if in_front else 'not '}the window in front; after a mouse click on the sidebar "
                               f"toggle and {CLICK_SETTLE} s: sidebar headings shown before {headings_before}, "
                               f"after {headings_after}; dialog {'still open' if still_open else 'gone'}.")
                else:
                    log.append(f"{len(toggles)} buttons with the tooltip \"{SIDEBAR_TOGGLE_TOOLTIP}\", so the main "
                               "window was not clicked.")

                oks = [item for item in dialog_buttons if item.name == "OK"]
                if oks and find_dialog(window, running.process_id, ABOUT) is not None:
                    started = time.monotonic()
                    oks[0].control.invoke()
                    closed = bool(wait_until(lambda: find_dialog(window, running.process_id, ABOUT) is None,
                                             DIALOG_CLOSE_TIMEOUT))
                    closed_in = time.monotonic() - started if closed else None
                    back_to_input = takes_input(window)
                    connect_back = bool(connect_button_shown(window))
                    result = (f"Dialog gone {closed_in:.2f} s after pressing OK" if closed else
                              f"Dialog still open {DIALOG_CLOSE_TIMEOUT} s after pressing OK")
                    log.append(f"{result}; main window takes input: {'yes' if back_to_input else 'no'}; "
                               f"\"Connect\" shown: {'yes' if connect_back else 'no'}.")
                else:
                    log.append(f"OK was not pressed: dialog buttons {[item.name for item in oks] or 'no OK'}, dialog "
                               f"{'open' if find_dialog(window, running.process_id, ABOUT) else 'already gone'}.")
                if collapsed_by_click:
                    expand_sidebar_if_collapsed(window, log)
            elif opened_in is not None:
                log.append(f"No dialog \"{ABOUT}\" {opened_in:.2f} s after the click on the menu item.")

            for text in texts:
                match = DESCRIPTOR_LINE.match(text)
                if match:
                    descriptor_lines.setdefault(match.group(1), []).append((match.group(2), match.group(3)))
            lines_wrong = [product for product in PRODUCTS
                           if len(descriptor_lines.get(product, [])) != 1
                           or not descriptor_lines[product][0][0]
                           or not SHORT_HASH.match(descriptor_lines[product][0][1])]
            lines_other = [name for name in descriptor_lines if name not in PRODUCTS]
            not_loaded = [text for text in texts if text.startswith(NOT_LOADED)]

            built, built_from, build_problem = {}, "", None
            try:
                built, built_from = built_descriptors()
            except Exception as error:
                build_problem = f"{type(error).__name__}: {error}"
            hash_mismatches = [
                f"{product}: shown {descriptor_lines.get(product) or 'nothing'}, file "
                f"{built.get(product, 'not in the build')}"
                for product in PRODUCTS if descriptor_lines.get(product) != [built.get(product)]
            ]

            details = [
                f"Dialog texts, once per label, top to bottom: {texts or 'none (no dialog)'}.",
                "Links: " + (", ".join(item.describe() for item in links) or "none") + ".",
                "Buttons in the dialog: " + (", ".join(item.describe() for item in dialog_buttons) or "none")
                + f"; in its title bar: {title_bar_buttons or 'none'}.",
                f"Dialog modal flag (UIA): {modal}.",
                f"Device description lines: {descriptor_lines or 'none'}; wrong or missing for "
                f"{lines_wrong or 'none'}; other products: {lines_other or 'none'}; \"{NOT_LOADED}\" lines: "
                f"{not_loaded or 'none'}.",
                (f"Descriptor files read from {built_from}: {built}." if build_problem is None else
                 f"Descriptor files not read: {build_problem}."),
                f"Version or hash different from the build: {hash_mismatches or 'none'}.",
            ]
            checks = {
                f"Exactly one Help button (tooltip \"{HELP_TOOLTIP}\") is shown": len(helps) == 1,
                f"The Help menu opens within {MENU_OPEN_TIMEOUT} s with one item, \"{ABOUT}\"":
                    [item.name for item in menu_items] == [ABOUT] and menu_in <= MENU_OPEN_TIMEOUT,
                f"Choosing it opens a dialog titled \"{ABOUT}\" within {DIALOG_OPEN_TIMEOUT} s": opened,
                "The dialog reports itself modal (UIA modal flag)": modal is True,
                "While it is open the main window takes no input: Windows reports it disabled, and a mouse click on "
                "the sidebar toggle (with the dialog in front) leaves the sidebar as it was and the dialog open":
                    main_disabled and in_front and headings_kept and still_open,
                f"The dialog shows \"{APP_NAME}\" and \"{VERSION_TEXT}\"": APP_NAME in texts and VERSION_TEXT in texts,
                f"The dialog shows \"{DESCRIPTION}\"": DESCRIPTION in texts,
                f"The dialog has one link, \"{LINK}\" (not clicked)": [item.name for item in links] == [LINK],
                f"The dialog shows \"{COPYRIGHT}\"": COPYRIGHT in texts,
                f"The dialog shows \"{DESCRIPTORS_HEADING}\" and exactly one line per product ({', '.join(PRODUCTS)}), "
                "each with a version and a 12-character hash, and no other such line":
                    DESCRIPTORS_HEADING in texts and not lines_wrong and not lines_other,
                f"No \"{NOT_LOADED}\" line": bool(texts) and not not_loaded,
                "Each line's version and hash are those of the product's descriptor file in the aics-core build AICS "
                "runs from (descriptorVersion, first 12 characters of its SHA-256)":
                    build_problem is None and not hash_mismatches,
                "The dialog's only button is \"OK\" (besides the title bar's Close)":
                    [item.name for item in dialog_buttons] == ["OK"],
                f"\"OK\" closes the dialog within {DIALOG_CLOSE_TIMEOUT} s and the main window takes input again "
                "with \"Connect\" shown":
                    closed and closed_in <= DIALOG_CLOSE_TIMEOUT and back_to_input and connect_back,
            }
            passed, text = report_checks(checks, details)
            log.append(text)
            row.finish(passed, "\n\n".join(log))
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        row.fail("Test did not complete.", "\n\n".join(log + [fatal_error]))
    finally:
        try:
            write_rows({row.test_case_id: row}, fatal_error)
        finally:
            close_app(running)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
