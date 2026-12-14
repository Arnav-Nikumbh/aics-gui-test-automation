"""GEN-029: Map view values and offline map.

The setup, the watch of 5 new NAV_PARA1 (0xAAA1) and 5 new GPS_PARA (0xA2A4) lines, the checks and the history rule
are in helpers/view_vs_raw.py. The Map shows the same POSITION and GNSS FIX cards as Position (MapView), so its
fields are view_vs_raw.position_fields, checked against Raw Data like GEN-028 (not against an open Position view).
Map texts (TileMap): the credit "© OpenStreetMap contributors" is always shown; "Showing saved map only" is shown
while the map is offline, that is while its online switch is off (saved setting onlineMap) or after a map picture
could not be downloaded (MapTiles.finishTileUnavailable). The switch is an icon-only toggle found by its tooltip
("Online map on: ..." / "Online map off: ...", which also says its state) and pressed with UIA Toggle.
Steps after the frames:
  - the credit is shown; the switch's state and the offline note at start are logged (with the switch on, as by
    default, AICS downloads map pictures from OpenStreetMap, its normal behaviour);
  - the switch is turned off (pressed if on): its tooltip turns to "Online map off: ...", "Showing saved map only"
    is shown within NOTE_TIMEOUT s, and the saved onlineMap is "false";
  - the app keeps working: FRAMES more NAV_PARA1 and GPS_PARA lines, each shown in the cards as above;
  - the switch is put back to its starting state; the saved onlineMap and the angle unit are put back exactly.
Not covered: the PC itself losing its network (the team PC's network is not changed by a test); the switch is the
app's own way to stop all downloads, and a download failing shows the same note.
"""

import sys
import time
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.binary_frames import message_definitions
from Frame_Work_AICS2.helpers.preferences import ONLINE_MAP, java_value, read_raw
from Frame_Work_AICS2.helpers.ui_find import find, snapshot
from Frame_Work_AICS2.helpers.view_vs_raw import (
    FRAMES, PRODUCT, SHOW_LIMIT, Spec, frame_checks, position_fields, run, watch,
)
from Frame_Work_AICS2.helpers.views import _texts_and_buttons, window_texts

VIEW = "Map"
CREDIT = "© OpenStreetMap contributors"
OFFLINE_NOTE = "Showing saved map only"
ONLINE_HELP = ("Online map on: map pictures are downloaded from OpenStreetMap and saved on this PC. Click to stop all "
               "downloads.")
OFFLINE_HELP = "Online map off: nothing is downloaded, only saved map pictures are shown. Click to allow downloads."
NOTE_TIMEOUT = 2  # s: from pressing the switch to the note and the new tooltip


def switch_state(window):
    """"on" or "off" from the online switch's tooltip (one cached read), or None if there is no such button."""
    helps = {help_text for _, help_text, is_button in _texts_and_buttons(window) if is_button}
    return "on" if ONLINE_HELP in helps else "off" if OFFLINE_HELP in helps else None


def press_switch(window, wanted, log):
    """Press the online switch (UIA Toggle) and wait for its tooltip to say ``wanted``; return the state seen."""
    tooltip = OFFLINE_HELP if wanted == "on" else ONLINE_HELP
    buttons = find(snapshot(window), control_type="Button", help=tooltip)
    if len(buttons) != 1:
        raise RuntimeError(f"{len(buttons)} buttons with the tooltip \"{tooltip}\"")
    buttons[0].control.iface_toggle.Toggle()
    pressed = time.monotonic()
    state = switch_state(window)
    while state != wanted and time.monotonic() - pressed < NOTE_TIMEOUT:
        time.sleep(0.05)
        state = switch_state(window)
    log.append(f"Pressed the online switch: \"{state}\" {time.monotonic() - pressed:.2f} s after the press returned.")
    return state


def note_shown(window, timeout=0):
    start = time.monotonic()
    while True:
        shown = OFFLINE_NOTE in window_texts(window)
        if shown or time.monotonic() - start >= timeout:
            return shown
        time.sleep(0.1)


def extra(window, log, checks):
    texts = window_texts(window)
    checks[f"The map shows \"{CREDIT}\""] = CREDIT in texts
    start_state = switch_state(window)
    log.append(f"Online switch at start: {start_state} (saved {read_raw(ONLINE_MAP)!r}); \"{OFFLINE_NOTE}\" "
               f"{'shown' if OFFLINE_NOTE in texts else 'not shown'}.")

    state = start_state if start_state == "off" else press_switch(window, "off", log)
    shown = note_shown(window, NOTE_TIMEOUT)
    saved = java_value(read_raw(ONLINE_MAP))
    log.append(f"Online map off: \"{OFFLINE_NOTE}\" {'shown' if shown else 'not shown'}; saved onlineMap {saved!r}.")
    checks[f"With the online map off, the switch says so, \"{OFFLINE_NOTE}\" is shown and \"false\" is saved"] = (
        state == "off" and shown and saved == "false")

    fields = position_fields()
    definitions = message_definitions(PRODUCT)
    more = watch(window, VIEW, fields, definitions, log)
    offline_checks = {}
    frame_checks(VIEW, fields, definitions, more, log, offline_checks)
    checks[f"With the online map off the app keeps working: {FRAMES} more NAV_PARA1 and GPS_PARA lines, each shown "
           f"in the cards within {SHOW_LIMIT:g} s"] = all(offline_checks.values())

    if start_state == "on":
        back = press_switch(window, "on", log)
        log.append(f"Online switch put back: {back}.")


SPEC = Spec(
    "GEN-029",
    "Map view values and offline map",
    VIEW,
    position_fields(),
    f"The Map's POSITION and GNSS FIX cards show each of {FRAMES} new NAV_PARA1 / GPS_PARA frames as Position does; "
    f"\"{CREDIT}\" is shown; with the online map off the map shows \"{OFFLINE_NOTE}\" and the app keeps working.",
    saved_settings=[ONLINE_MAP],
    extra=extra,
)

if __name__ == "__main__":
    raise SystemExit(run(SPEC))
