"""GEN-005: Angle unit deg / rad: values and memory.

Setup: the angle unit's registry value is read first (helpers/preferences.py; none stored means degrees); simulator
OCT3-NS7700T at 1 Hz; AICS v2 started and connected; Cockpit and Velocity open. If AICS starts in radians (saved from
an earlier run), "deg" is pressed first and that is logged.
Steps:
  1. right after a new frame, read ROLL, PITCH, HEADING (Cockpit) and SPEED, North, East, Down (Velocity); press
     "rad" (UIA Toggle pattern) and read them again on the same frame (AICS redraws the values on every screen
     refresh, so the switch shows within 0.1-0.2 s, well inside the 1 s between frames; the same frame is confirmed
     by the time taken and by the m/s values being unchanged; up to 3 tries);
  2. press "rad" again (the selected button);
  3. read them on the next frame;
  4. disconnect and connect again (the views are opened again if the disconnect closed them), read on a new frame;
  5. exit (window close, OK on the exit question) and start AICS again, connect, open the views, read on a new frame;
  6. press "deg" and read.
Expected (TopBar.angleUnitSwitch, LiveValue, AngleUnit, ValueCatalog; workbook GEN-005):
  - in deg the angles have unit "°" and 2 decimals; in rad unit "rad" and 4 decimals, and on the same frame
    rad = deg x pi / 180 to the shown decimals (|rad - deg x pi/180| <= 0.00005 + 0.005 x pi/180);
  - SPEED, North, East, Down stay in m/s with 2 decimals in both units;
  - exactly one of the two toggle buttons is on, the one chosen; pressing the selected one keeps it selected;
  - the choice is kept after the reconnect and after the restart (saved value logged after the exit).
Also logged, not checked (GEN-036 covers it): values seen as "No data" while connected; at 1 Hz a value is 1 s old
just before the next frame (STALE_AFTER_MS = 1000), and a probe saw ROLL flash "No data" for 0.17 s once in 8 s.
Left unchanged: at the end the angle unit's registry value is put back exactly as it was (deleted if not there).
"""

import math
import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.app_exit import restart_app
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text, disconnect
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.live_values import decimals_of, read_values, wait_for_change
from Frame_Work_AICS2.helpers.main_window import (
    angle_unit_buttons, press_angle_unit, selected_angle_units, wait_for_start_screen,
)
from Frame_Work_AICS2.helpers.preferences import ANGLE_UNIT, java_value, read_raw, restore
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.ui_find import wait_until
from Frame_Work_AICS2.helpers.views import open_view, view_window_titles

PRODUCT = "OCT3-NS7700T"
RATE = 1  # Hz
VIEWS = ("Cockpit", "Velocity")
ANGLES = ("ROLL", "PITCH", "HEADING")  # Cockpit
METRIC = ("SPEED", "North", "East", "Down")  # Velocity, m/s
CAPTIONS = ANGLES + METRIC
UNIT_TEXT = {"deg": "°", "rad": "rad"}  # AngleUnit.angleText
ANGLE_DECIMALS = {"deg": 2, "rad": 4}  # ValueCatalog.ANGLE_DECIMALS, + LiveValue.EXTRA_RADIAN_DECIMALS in rad
METRIC_DECIMALS = 2
TOLERANCE = 0.5e-4 + 0.005 * math.pi / 180  # rad: half a shown radian digit plus half a shown degree digit
FRAME_TIMEOUT = 3  # s: from the last values read to new ones (frames come every 1 s)
SWITCH_TIMEOUT = 1  # s: from pressing deg / rad to every angle showing the new unit
SAME_FRAME_LIMIT = 0.6  # s: a switch read this soon after a new frame is still on that frame (frames 1 s apart)
SAME_FRAME_TRIES = 3


def describe(values):
    return ", ".join(f"{caption} {value} {unit}" for caption, (value, unit) in values.items())


def format_problems(values, unit):
    """What in ``values`` does not have the units and decimals of ``unit`` ("deg" / "rad")."""
    problems = []
    for caption, (value, shown_unit) in values.items():
        want_unit, want_decimals = ((UNIT_TEXT[unit], ANGLE_DECIMALS[unit]) if caption in ANGLES
                                    else ("m/s", METRIC_DECIMALS))
        if shown_unit != want_unit or decimals_of(value) != want_decimals:
            problems.append(f"{caption} \"{value}\" \"{shown_unit}\" (expected {want_decimals} decimals, "
                            f"\"{want_unit}\")")
    return problems


def open_views(window, log):
    """Open Cockpit and Velocity if they are not open."""
    titles = view_window_titles(window)
    for view in VIEWS:
        if view in titles:
            continue
        seconds = open_view(window, view)
        if seconds is None:
            raise RuntimeError(f"{view} did not open")
        log.append(f"Opened {view} ({seconds:.2f} s).")


def new_frame(window, before, label, log, no_data):
    """The values once they change (a new frame); logged. RuntimeError if none comes within FRAME_TIMEOUT."""
    values, seconds = wait_for_change(window, CAPTIONS, before, FRAME_TIMEOUT, no_data)
    if seconds is None:
        raise RuntimeError(f"{label}: no new frame within {FRAME_TIMEOUT} s (last read: {describe(values)})")
    log.append(f"{label}: {describe(values)}.")
    return values


def wait_for_unit(window, unit):
    """The values once every angle shows ``unit``'s text and a number, or the last read after SWITCH_TIMEOUT."""
    def shown():
        values = read_values(window, CAPTIONS)
        return values if all(values[caption][1] == UNIT_TEXT[unit] and decimals_of(values[caption][0]) is not None
                             for caption in ANGLES) else None
    return wait_until(shown, SWITCH_TIMEOUT) or read_values(window, CAPTIONS)


def switch_on_same_frame(window, buttons, log, no_data):
    """Read in deg right after a new frame, press "rad" and read again on that frame. Return (deg values, rad
    values) of the first try that stayed on one frame, or of the last try."""
    deg = rad = read_values(window, CAPTIONS)
    for attempt in range(1, SAME_FRAME_TRIES + 1):
        deg = new_frame(window, rad, f"Try {attempt}, in deg right after a new frame", log, no_data)
        start = time.monotonic()
        press_angle_unit(window, buttons, "rad")
        rad = wait_for_unit(window, "rad")
        seconds = time.monotonic() - start
        same_metric = all(rad[caption][0] == deg[caption][0] for caption in METRIC)
        log.append(f"Try {attempt}, {seconds:.2f} s after pressing \"rad\": {describe(rad)}; m/s values "
                   + ("unchanged." if same_metric else "changed (a new frame came in between)."))
        if seconds <= SAME_FRAME_LIMIT and same_metric:
            return deg, rad
        if attempt < SAME_FRAME_TRIES:
            press_angle_unit(window, buttons, "deg")
            wait_for_unit(window, "deg")
    return deg, rad


def conversion_problems(deg, rad):
    problems = []
    for caption in ANGLES:
        try:
            expected = float(deg[caption][0]) * math.pi / 180
            error = abs(float(rad[caption][0]) - expected)
        except (TypeError, ValueError):
            problems.append(f"{caption}: \"{deg[caption][0]}\" / \"{rad[caption][0]}\" not numbers")
            continue
        if error > TOLERANCE:
            problems.append(f"{caption}: {rad[caption][0]} rad, expected {expected:.6f} (deg {deg[caption][0]}), "
                            f"off by {error:.6f}")
    return problems


def connect_and_open(window, log):
    seconds, _ = connect(window, PRODUCT)
    if seconds is None:
        raise RuntimeError(f"\"{connected_text(PRODUCT)}\" not shown after pressing Connect")
    log.append(f"Connected in {seconds:.2f} s.")
    open_views(window, log)


def main():
    row = Row(
        "GEN-005",
        "Angle unit deg / rad: values and memory",
        "In deg the angles show \"°\" and 2 decimals; in rad \"rad\" and 4 decimals, equal to deg x pi/180 on the "
        "same frame; SPEED stays in m/s with 2 decimals; pressing the selected button keeps it; the choice is kept "
        "after a reconnect and after a restart.",
    )
    running = simulator = None
    log, fatal_error, checks, no_data = [], None, {}, []
    saved = read_raw(ANGLE_UNIT)
    log.append(f"Saved angle unit before the test: registry value {saved!r} ({java_value(saved) or 'none: degrees'}).")
    try:
        try:
            simulator = start_simulator(PRODUCT, rate=RATE)
            running = launch_app()
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start.", str(error))
            return summarize({row.test_case_id: row})
        window = running.window
        wait_for_start_screen(window, log)
        connect_and_open(window, log)
        buttons = angle_unit_buttons(window)
        if selected_angle_units(buttons) != ["deg"]:
            log.append(f"Started with {selected_angle_units(buttons)} selected (saved); pressed \"deg\".")
            press_angle_unit(window, buttons, "deg")
            wait_for_unit(window, "deg")
        checks["At start only \"deg\" is selected"] = selected_angle_units(buttons) == ["deg"]

        deg, rad = switch_on_same_frame(window, buttons, log, no_data)
        deg_problems, rad_problems = format_problems(deg, "deg"), format_problems(rad, "rad")
        converted = conversion_problems(deg, rad)
        log.append("Formats: deg " + ("; ".join(deg_problems) or "as expected") + "; rad "
                   + ("; ".join(rad_problems) or "as expected") + ". Conversion: "
                   + ("; ".join(converted) or "every angle within the rounding") + ".")
        checks["In deg the angles show \"°\" with 2 decimals and the m/s values 2 decimals"] = not deg_problems
        checks["After \"rad\" the angles show \"rad\" with 4 decimals, the m/s values unchanged in m/s"] = (
            not rad_problems)
        checks["On the same frame rad = deg x pi/180 for ROLL, PITCH and HEADING (to the shown decimals)"] = (
            not converted)
        checks["After pressing \"rad\" only \"rad\" is selected"] = selected_angle_units(buttons) == ["rad"]

        press_angle_unit(window, buttons, "rad")
        time.sleep(0.3)  # let a wrong unselect show before reading (AICS re-selects the button in the same event)
        again = read_values(window, CAPTIONS)
        log.append(f"Pressed the selected \"rad\" again: selected {selected_angle_units(buttons)}; {describe(again)}.")
        checks["Pressing the selected \"rad\" again keeps it selected and the values in rad"] = (
            selected_angle_units(buttons) == ["rad"] and not format_problems(again, "rad"))

        later = new_frame(window, again, "Next frame", log, no_data)
        checks["On the next frame the angles still show \"rad\" with 4 decimals"] = not format_problems(later, "rad")

        seconds, _ = disconnect(window)
        log.append(f"Disconnected in {seconds:.2f} s; view windows open: {view_window_titles(window) or 'none'}."
                   if seconds is not None else "\"Disconnected\" not shown after pressing Disconnect.")
        connect_and_open(window, log)
        reconnected = new_frame(window, {caption: (None, None) for caption in CAPTIONS}, "After reconnecting", log,
                                no_data)
        checks["After disconnect and connect \"rad\" is still selected and the angles show rad"] = (
            selected_angle_units(buttons) == ["rad"] and not format_problems(reconnected, "rad"))

        running = restart_app(running, log)
        after_exit = read_raw(ANGLE_UNIT)
        log.append(f"Saved angle unit after the exit: {after_exit!r} ({java_value(after_exit)}).")
        window = running.window
        wait_for_start_screen(window, log)
        connect_and_open(window, log)
        buttons = angle_unit_buttons(window)
        restarted = new_frame(window, {caption: (None, None) for caption in CAPTIONS}, "After the restart", log,
                              no_data)
        checks["After the restart \"rad\" is still selected and the angles show rad (saved \"RADIANS\")"] = (
            selected_angle_units(buttons) == ["rad"] and not format_problems(restarted, "rad")
            and java_value(after_exit) == "RADIANS")

        press_angle_unit(window, buttons, "deg")
        back = wait_for_unit(window, "deg")
        log.append(f"Pressed \"deg\": selected {selected_angle_units(buttons)}; {describe(back)}.")
        checks["Pressing \"deg\" selects only it and the angles show \"°\" with 2 decimals"] = (
            selected_angle_units(buttons) == ["deg"] and not format_problems(back, "deg"))

        log.append("Values seen as \"No data\" while connected (not checked here): "
                   + (", ".join(f"{caption} x{no_data.count(caption)}" for caption in dict.fromkeys(no_data))
                      or "none") + ".")
        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if not passed:
            row.remarks = "Failed: " + "; ".join(name for name, ok in checks.items() if not ok)
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        row.fail("Test did not complete.", "\n\n".join(log + [fatal_error, traceback.format_exc()]))
    finally:
        try:
            close_app(running)
            stop_simulator(simulator)
            restored = restore(ANGLE_UNIT, saved)
            row.output += (f"\n\nRegistry angle unit value put back to {saved!r}: "
                           + ("done." if restored else f"FAILED, it is {read_raw(ANGLE_UNIT)!r}."))
            if not restored:
                row.status, row.remarks = "FAIL", (row.remarks + "; " if row.remarks else "") + \
                    "The saved angle unit could not be put back."
        finally:
            write_rows({row.test_case_id: row}, fatal_error)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
