"""GEN-075: WMM calculator - input limits, values sent, a date outside the model (simulator).

Setup: simulator for PRODUCT (OCT3-NS7700T) at 1 Hz; AICS connects and opens Configuration, Magnetometer tab (the
WMM calculator: Latitude / Longitude / Altitude Edits found by tooltip, the Date picker's Edit after "Date",
"Calculate and Save" and its message).
Steps (each "Calculate and Save" clicked with the mouse: a question would block a UIA Invoke):
  1. with today's date: latitude empty; latitude 91; longitude 181; altitude 10001 (the other inputs valid);
  2. the date 1 January 2025 and two of NOAA's WMM2025 test points at height 0 (NOAA_POINTS: latitude, longitude,
     then X North, Y East, Z Down, H, F, I, D from WMM2025_TEST_VALUES.txt in the AICS source, longitude 240 typed as
     -120);
  3. the date 1 January 2031: Calculate and Save, answer No.
Expected (workbook GEN-075; WmmCalculatorRow, WorldMagneticModel):
  - step 1: "Please enter valid values.", "Valid latitude range is -90 to 90 degrees.", "Valid longitude range is
    -180 to 180 degrees.", "Valid altitude range is -500 to 10000 m."; no values shown, no question;
  - step 2: "Sent to the device" and the line "Declination <D>°   Inclination <I>°   Total <F> nT / Horizontal <H> nT
    North <X> nT   East <Y> nT   Down <Z> nT" equal to NOAA's values within NT_TOLERANCE nT and DEGREE_TOLERANCE deg
    (AICS's own tolerances in WorldMagneticModelTest), so the typed place and date reach the model;
  - step 3: a question with the header "Date outside the model" and the text "<model> is valid from 2025 to 2030
    only. The values for this date may be wrong. Choose a newer model file, or send anyway?" (model name and epoch
    from the WMM2025.COF built into aics-core), buttons Yes and No; No sends nothing: the message and the values
    shown stay those of step 2.
The device's reply to 0x0075 is empty (write only, OCT-028), so the values sent cannot be read back from the
simulator; the screen's line is AICS's record of what it sent.
Side effects: the simulator's WMM parameters are written (not readable); the simulator is stopped.
"""

import re
import sys
import time
import traceback
from datetime import date
from pathlib import Path

from pywinauto.keyboard import send_keys

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.app_exit import press_in_dialog
from Frame_Work_AICS2.helpers.build_files import read_build_file
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.dialogs import DIALOG_CLOSE_TIMEOUT, DIALOG_OPEN_TIMEOUT, dialogs
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.tool_view import buttons_named, message_beside
from Frame_Work_AICS2.helpers.ui_find import bring_to_front, scroll_into_view, wait_until

PRODUCT = "OCT3-NS7700T"
TAB = "Magnetometer settings"
LATITUDE = "Latitude, -90 to 90 degrees"
LONGITUDE = "Longitude, -180 to 180 degrees"
ALTITUDE = "Altitude above the ellipsoid, -500 to 10000 m"
SEND = "Calculate and Save"
SENT = "Sent to the device"
SENDING = "Sending..."
QUESTION_HEADER = "Date outside the model"
MODEL_FILE = "com/aeronsystems/aics/core/geomag/WMM2025.COF"
VALID = ("18.5204", "73.8567", "560")
BAD_INPUTS = [  # (latitude, longitude, altitude, message)
    ("", VALID[1], VALID[2], "Please enter valid values."),
    ("91", VALID[1], VALID[2], "Valid latitude range is -90 to 90 degrees."),
    (VALID[0], "181", VALID[2], "Valid longitude range is -180 to 180 degrees."),
    (VALID[0], VALID[1], "10001", "Valid altitude range is -500 to 10000 m."),
]
NOAA_DATE = date(2025, 1, 1)  # decimal year 2025.0
NOAA_POINTS = [  # latitude, longitude, X, Y, Z, H, F, I, D (WMM2025_TEST_VALUES.txt, height 0 km, 2025.0)
    ("0", "120", 39677.8, -109.6, -10580.2, 39677.9, 41064.3, -14.93, -0.16),
    ("-80", "-120", 6117.5, 15751.9, -52022.5, 16898.1, 54698.2, -72.00, 68.78),
]
OUTSIDE_DATE = date(2031, 1, 1)
NT_TOLERANCE, DEGREE_TOLERANCE = 0.15, 0.015
SEND_TIMEOUT = 10  # s from the click to "Sent to the device"
SETTLE = 1  # s after a click whose message does not change (a refused input repeats the same message)
DATE_FORMATS = ("%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y", "%#d/%#m/%Y", "%#m/%#d/%Y", "%d/%m/%y",
                "%m/%d/%y", "%#d/%#m/%y", "%#m/%#d/%y")
VALUES = re.compile(r"Declination (-?[\d.]+)°\s+Inclination (-?[\d.]+)°\s+Total (-?[\d.]+) nT\s+Horizontal (-?[\d.]+)"
                    r" nT\s+North (-?[\d.]+) nT\s+East (-?[\d.]+) nT\s+Down (-?[\d.]+) nT")


def calculator(run):
    """(items, latitude, longitude, altitude, date Edit, Calculate and Save button, message, values line)."""
    items = run.config.items()
    edits = {tip: cv.edits_with_tooltip(items, tip) for tip in (LATITUDE, LONGITUDE, ALTITUDE)}
    date_index = next(i for i, item in enumerate(items) if item.kind == "Text" and item.name == "Date")
    date_edit = next(item for item in items[date_index:] if item.kind == "Edit")
    button = buttons_named(items, SEND)[0]
    values = next((item.name for item in items if item.kind == "Text" and item.name.startswith("Declination")), "")
    return (items, edits[LATITUDE][0], edits[LONGITUDE][0], edits[ALTITUDE][0], date_edit, button,
            message_beside(items, button), values)


def date_format(shown):
    """The strftime format of the date picker's text (it shows today's date when the view opens), or None."""
    today = date.today()
    return next((fmt for fmt in DATE_FORMATS if today.strftime(fmt) == shown), None)


def set_date(run, text):
    """Type a date into the date picker's editor and press Enter (the picker takes the text on Enter)."""
    control = calculator(run)[4].wrapper()
    bring_to_front(run.window)
    scroll_into_view(control)
    control.click_input()
    send_keys("^a" + text + "{ENTER}", pause=0.02)
    time.sleep(cv.SETTLE)
    return calculator(run)[4].value


def click_send(run):
    control = calculator(run)[5].wrapper()
    bring_to_front(run.window)
    scroll_into_view(control)
    control.click_input()


def type_place(run, latitude, longitude, altitude):
    _, lat_edit, lon_edit, alt_edit, *_ = calculator(run)
    for edit, text in ((lat_edit, latitude), (lon_edit, longitude), (alt_edit, altitude)):
        cv.set_text(edit, text)


def question(run):
    """The open dialog whose texts include QUESTION_HEADER: (dialog, texts, buttons), or None."""
    for dialog in dialogs(run.window, run.running.process_id):
        texts, buttons, _ = cv.read_question(dialog)
        if QUESTION_HEADER in texts:
            return dialog, texts, buttons
    return None


def main():
    row = Row(
        "GEN-075",
        "WMM calculator: limits, send, date outside the model",
        "\"Please enter valid values.\", \"Valid latitude range is -90 to 90 degrees.\", \"Valid longitude range is "
        "-180 to 180 degrees.\", \"Valid altitude range is -500 to 10000 m.\"; valid values show \"Sent to the "
        "device\" with Declination, Inclination and Total; 2031 asks \"Date outside the model\" and No sends nothing.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        header = read_build_file(MODEL_FILE).decode("ascii").splitlines()[0].split()
        model_name, epoch = header[1], float(header[0])
        expected_question = (f"{model_name} is valid from {epoch:.0f} to {epoch + 5:.0f} only. The values for this "
                             "date may be wrong. Choose a newer model file, or send anyway?")
        run.config.select_tab(TAB)
        shown_date = calculator(run)[4].value
        fmt = date_format(shown_date)
        log.append(f"Built-in model {model_name}, epoch {epoch}. The date picker shows \"{shown_date}\" (format "
                   f"{fmt}).")
        if fmt is None:
            raise RuntimeError(f"the date picker's text \"{shown_date}\" is not today's date in a known format")

        # 1. Bad inputs
        bad = []
        for latitude, longitude, altitude, message in BAD_INPUTS:
            type_place(run, latitude, longitude, altitude)
            click_send(run)
            time.sleep(SETTLE)
            *_, shown, values = calculator(run)
            asked = question(run)
            bad.append((message, shown, values, asked))
            log.append(f"1. \"{latitude}\" / \"{longitude}\" / \"{altitude}\": message \"{shown}\" (expected "
                       f"\"{message}\"); values line \"{values}\"; question {'open' if asked else 'none'}.")
            if asked:
                press_in_dialog(asked[0], "No")

        # 2. NOAA test points on 1 January 2025
        typed_date = set_date(run, NOAA_DATE.strftime(fmt))
        log.append(f"2. Date typed {NOAA_DATE.strftime(fmt)}: the picker shows \"{typed_date}\".")
        sent = []
        for latitude, longitude, *expected in NOAA_POINTS:
            type_place(run, latitude, longitude, "0")
            click_send(run)
            ended = wait_until(lambda: [c for c in [calculator(run)] if c[6] not in ("", SENDING)
                                        and c[7] and c[6] == SENT], SEND_TIMEOUT)
            *_, shown, values = calculator(run)
            found = VALUES.search(values)
            numbers = [float(value) for value in found.groups()] if found else None
            # shown order: D, I, F, H, X, Y, Z; NOAA order here: X, Y, Z, H, F, I, D
            if numbers:
                d, i, f, h, x, y, z = numbers
                pairs = [("X", x, expected[0]), ("Y", y, expected[1]), ("Z", z, expected[2]), ("H", h, expected[3]),
                         ("F", f, expected[4]), ("I", i, expected[5]), ("D", d, expected[6])]
                differences = [(name, shown_value, noaa) for name, shown_value, noaa in pairs
                               if abs(shown_value - noaa) > (DEGREE_TOLERANCE if name in "ID" else NT_TOLERANCE)]
            else:
                differences = None
            sent.append((latitude, longitude, bool(ended), shown, numbers, differences))
            log.append(f"   {latitude}, {longitude}, 0 m: message \"{shown}\"; values \"{values}\"; NOAA X Y Z H F I D "
                       f"{expected}; outside the tolerance: {differences if differences is not None else 'no values'}.")
        last_message, last_values = calculator(run)[6], calculator(run)[7]

        # 3. Outside the model's years, No
        outside_date = set_date(run, OUTSIDE_DATE.strftime(fmt))
        click_send(run)
        asked = wait_until(lambda: question(run), DIALOG_OPEN_TIMEOUT)
        question_texts, question_buttons = (asked[1], asked[2]) if asked else ([], [])
        closed = False
        if asked:
            press_in_dialog(asked[0], "No")
            closed = bool(wait_until(lambda: question(run) is None, DIALOG_CLOSE_TIMEOUT))
        time.sleep(SETTLE)
        *_, after_message, after_values = calculator(run)
        log.append(f"3. Date typed {OUTSIDE_DATE.strftime(fmt)} (picker \"{outside_date}\"): question texts "
                   f"{question_texts}, buttons {question_buttons}; after No: closed {closed}, message "
                   f"\"{after_message}\", values \"{after_values}\".")

        checks = {}
        for message, shown, values, bad_question in bad:
            checks[f"\"{message}\", no values shown, no question"] = (
                shown == message and not values and not bad_question)
        checks.update({
            f"the date picker takes {NOAA_DATE.isoformat()} and {OUTSIDE_DATE.isoformat()} typed in its own format": (
                typed_date == NOAA_DATE.strftime(fmt) and outside_date == OUTSIDE_DATE.strftime(fmt)),
            f"each NOAA test point: \"{SENT}\" within {SEND_TIMEOUT} s": all(
                ended and shown == SENT for _, _, ended, shown, _, _ in sent),
            f"each NOAA test point: Declination, Inclination, Total, Horizontal, North, East, Down equal NOAA's "
            f"values within {NT_TOLERANCE} nT / {DEGREE_TOLERANCE} deg": all(
                differences == [] for *_, differences in sent),
            f"{OUTSIDE_DATE.year}: a question \"{QUESTION_HEADER}\" saying \"{expected_question}\", buttons Yes and "
            "No": (bool(asked) and expected_question in question_texts and sorted(question_buttons) == ["No", "Yes"]),
            "No closes the question and sends nothing (message and values unchanged)": (
                closed and after_message == last_message == SENT and after_values == last_values),
        })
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
            write_rows({row.test_case_id: row}, fatal_error)
        finally:
            if run is not None:
                run.close()
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
