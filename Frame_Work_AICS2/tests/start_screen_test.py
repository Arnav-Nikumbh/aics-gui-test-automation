"""GEN-001: Startup screen before connecting - AICS v2 starts with no device and shows its start screen.

Steps: start AICS v2 with run-app.ps1 (no device and no simulator needed), wait for the start screen, read it.
Expected:
  - the window "Aeron INS Connect Suite <version>" is ready within APP_START_TIMEOUT, and no other window of the
    application is open (no error dialog);
  - the top bar shows "INS Connect Suite" and "Version <version>";
  - exactly one port list (tooltip "Serial port the device is connected to.") is shown and enabled, with
    "Device simulator (127.0.0.1:47001)" selected and as its first entry (the other entries are this PC's serial
    ports: logged, not checked);
  - "Connect" is shown and enabled, with the tooltip "Search for the device on the selected port and identify
    it."; "Disconnect" is not shown;
  - the work area shows the welcome panel: "Welcome to INS Connect Suite" and the steps "Select the port",
    "Connect", "Open views";
  - the sidebar has the headings MONITOR, DIAGNOSE, CONFIGURE, CALIBRATE, TOOLS, MAINTAIN and a button for each
    of the 22 views, none twice and no other button. The sidebar scrolls when it is taller than the window (on a
    1920x1080 screen the last nine buttons are below its visible part): the headings and buttons seen only after
    scrolling are listed in the log, not failed (user's decision, 2026-12-10). UIA reports them as visible either way;
    their place is compared with the sidebar's scroll pane;
  - the status bar shows "Disconnected", no "Connecting" / "Connected" state, and no port and baud rate.
Not checked: colours (status light), theme, clock, the log button's tooltip, sidebar tooltips (GEN-002).
Side effects: if the sidebar starts collapsed (AICS remembers it), the test expands it first and logs that, so it
stays expanded for the next start. The port list is opened and closed again. Nothing else is changed. AICS is
ended at the end by killing java.exe, so the exit question does not appear (that is GEN-080).
If AICS2_ROOT is not set, run-app.ps1 fails, or AICS is already open, the row fails with the reason.
"""

import re
import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.app_config import APP_NAME, EXPECTED_VERSION
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.launch_app import APP_START_TIMEOUT, close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import (
    bring_to_front, find, list_entries, process_windows, shown_texts, snapshot, value_of,
)
from Frame_Work_AICS2.helpers.view_catalog import SECTIONS, VIEW_TITLES

EXPECTED_TITLE = f"{APP_NAME} {EXPECTED_VERSION}"
SIMULATOR_ENTRY = "Device simulator (127.0.0.1:47001)"
PORT_TOOLTIP = "Serial port the device is connected to."
CONNECT_TOOLTIP = "Search for the device on the selected port and identify it."
TOP_BAR_TEXTS = ("INS Connect Suite", f"Version {EXPECTED_VERSION}")
WELCOME_TEXTS = ("Welcome to INS Connect Suite", "Select the port", "Connect", "Open views")
PORT_AND_BAUD = re.compile(r"^(Simulator|COM\d+) · \d+$")  # status bar port pill, e.g. "COM5 · 460800"


def sidebar_extras(seen, view_buttons):
    """Shown buttons inside the column of the view buttons that are not view buttons."""
    if not view_buttons:
        return []
    rects = [button.control.rectangle() for button in view_buttons]
    left, right = min(rect.left for rect in rects), max(rect.right for rect in rects)
    top, bottom = min(rect.top for rect in rects), max(rect.bottom for rect in rects)
    extras = []
    for button in find(seen, control_type="Button", shown_only=True):
        if button.name in VIEW_TITLES:
            continue
        middle = button.control.rectangle().mid_point()
        if left <= middle.x <= right and top <= middle.y <= bottom:
            extras.append(button.describe())
    return extras


def scroll_area(control):
    """Rectangle of the nearest ancestor that scrolls (for a sidebar button: the sidebar's visible part), or None."""
    node = control.parent()
    while node is not None:
        try:
            node.iface_scroll
        except Exception:
            node = node.parent()
            continue
        return node.rectangle()
    return None


def need_scrolling(items, area):
    """Names of the controls not wholly inside ``area`` (wholly seen only after scrolling), in tree order, once each."""
    names = []
    for item in items:
        rect = item.control.rectangle()
        if (rect.top < area.top or rect.bottom > area.bottom) and item.name not in names:
            names.append(item.name)
    return names


def main():
    row = Row(
        "GEN-001",
        "Startup screen before connecting",
        f"AICS v2 starts within {APP_START_TIMEOUT} s with the title \"{EXPECTED_TITLE}\" and no other window. The "
        f"top bar shows \"INS Connect Suite\" and \"Version {EXPECTED_VERSION}\"; the port list is enabled with "
        f"\"{SIMULATOR_ENTRY}\" selected and first; \"Connect\" is shown and enabled with its tooltip and "
        "\"Disconnect\" is hidden. The welcome panel shows \"Welcome to INS Connect Suite\", \"Select the port\", "
        "\"Connect\" and \"Open views\". The sidebar has its six headings and exactly the 22 view buttons (those it "
        "shows only after scrolling are listed, not failed). The status bar shows \"Disconnected\" and no port.",
    )
    running, log, fatal_error = None, [], None
    try:
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
        else:
            window = running.window
            title = window.window_text()
            log.append(f"Window \"{title}\" ready {running.start_seconds:.1f} s after launch "
                       f"(run-app.ps1 output: {running.output_path.name}).")
            other_windows = [other.window_text() for other in process_windows(running.process_id)
                             if other.handle != window.handle]

            wait_for_start_screen(window, log)

            seen = snapshot(window)
            texts = shown_texts(seen)

            ports = find(seen, control_type="ComboBox", help=PORT_TOOLTIP)
            port_list = ports[0] if len(ports) == 1 else None
            selected = value_of(port_list.control) if port_list else ""
            entries = []
            if port_list:
                bring_to_front(window)
                entries = list_entries(port_list.control, running.process_id, window)

            connects = find(seen, control_type="Button", name="Connect", shown_only=True)
            disconnects = find(seen, control_type="Button", name="Disconnect")
            by_title = {view: find(seen, control_type="Button", name=view) for view in VIEW_TITLES}
            missing_views = [view for view, found in by_title.items() if not any(item.shown for item in found)]
            doubled_views = [view for view, found in by_title.items() if len(found) > 1]
            view_buttons = [button for found in by_title.values() for button in found if button.shown]
            extras = sidebar_extras(seen, view_buttons)
            headings = [item for item in find(seen, control_type="Text", shown_only=True) if item.name in SECTIONS]
            area = scroll_area(view_buttons[0].control) if view_buttons else None
            scrolled_views = need_scrolling(view_buttons, area) if area else []
            scrolled_headings = need_scrolling(headings, area) if area else []
            missing_top_bar = [text for text in TOP_BAR_TEXTS if text not in texts]
            missing_welcome = [text for text in WELCOME_TEXTS if text not in texts]
            missing_headings = [heading for heading in SECTIONS if heading not in texts]
            link_states = [text for text in texts if text == "Connecting" or text.startswith("Connected")]
            port_pills = [text for text in texts if PORT_AND_BAUD.match(text)]

            details = [
                f"Other windows of the application: {other_windows or 'none'}.",
                f"Port lists with tooltip \"{PORT_TOOLTIP}\": "
                + (", ".join(item.describe() for item in ports) or "none") + ".",
                f"Port list selection: \"{selected}\"; entries: {entries or 'none read'}.",
                "\"Connect\" buttons shown: " + (", ".join(item.describe() for item in connects) or "none") + ".",
                "\"Disconnect\" buttons: " + (", ".join(item.describe() for item in disconnects)
                                              or "not in the UI tree") + ".",
                f"Missing: top bar {missing_top_bar or 'none'}, welcome panel {missing_welcome or 'none'}, "
                f"headings {missing_headings or 'none'}, view buttons {missing_views or 'none'}.",
                f"View buttons found more than once: {doubled_views or 'none'}; other buttons in the sidebar: "
                f"{extras or 'none'}.",
                (f"Sidebar visible from y={area.top} to y={area.bottom}; not wholly in view without scrolling: "
                 f"view buttons {scrolled_views or 'none'}, headings {scrolled_headings or 'none'}." if area else
                 "Sidebar scroll pane not found, so the buttons and headings that need scrolling are not known."),
                f"Status bar state texts: {link_states or 'none'}; port and baud texts: {port_pills or 'none'}.",
                f"Shown texts: {texts}.",
                "Buttons: " + "; ".join(item.describe() for item in find(seen, control_type="Button")) + ".",
            ]
            checks = {
                f"Window title is \"{EXPECTED_TITLE}\"": title == EXPECTED_TITLE,
                "No other window of the application is open (no error dialog)": not other_windows,
                f"Top bar shows \"{TOP_BAR_TEXTS[0]}\" and \"{TOP_BAR_TEXTS[1]}\"": not missing_top_bar,
                f"Exactly one port list (tooltip \"{PORT_TOOLTIP}\"), shown and enabled":
                    bool(port_list and port_list.shown and port_list.enabled),
                f"Port list shows \"{SIMULATOR_ENTRY}\" selected": selected == SIMULATOR_ENTRY,
                f"Port list's first entry is \"{SIMULATOR_ENTRY}\"": entries[:1] == [SIMULATOR_ENTRY],
                "\"Connect\" button is shown and enabled": len(connects) == 1 and connects[0].enabled,
                f"\"Connect\" tooltip is \"{CONNECT_TOOLTIP}\"":
                    len(connects) == 1 and connects[0].help == CONNECT_TOOLTIP,
                "\"Disconnect\" button is not shown": not any(item.shown for item in disconnects),
                "Welcome panel shows " + ", ".join(f"\"{text}\"" for text in WELCOME_TEXTS): not missing_welcome,
                "Sidebar has the headings " + ", ".join(SECTIONS) + " (some may need scrolling)": not missing_headings,
                f"Sidebar has a button for each of the {len(VIEW_TITLES)} views (some may need scrolling)":
                    not missing_views,
                "No view button appears twice": not doubled_views,
                "Sidebar has no other buttons": not extras,
                "Status bar shows \"Disconnected\"": "Disconnected" in texts,
                "Status bar shows no \"Connecting\" or \"Connected\" state": not link_states,
                "Status bar shows no port and baud rate": not port_pills,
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
