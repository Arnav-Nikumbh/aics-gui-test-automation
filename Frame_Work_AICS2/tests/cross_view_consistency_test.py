"""GEN-035: Same value in every view (simulator at 1 Hz).

Setup: simulator for OCT3-NS7700T at RATE (1 Hz); AICS v2 started and connected; Cockpit, Heading, Altitude and
Position opened and tiled (Windows menu > Tile). Every view redraws its values from the one TelemetryState on each
screen refresh, so on any frame the views must agree.
Steps: read only the four views' contents (views.content_elements), in the order Cockpit, Heading, Altitude,
Position, Cockpit. Such a sample shows one frame if the Cockpit's ROLL / PITCH / HEADING read the same at its start and
its end (the simulator's attitude changes with every frame); other samples are skipped and counted. Keep sampling
until FRAMES different frames (different Cockpit values) have a sample, or SAMPLE_TIMEOUT.
Expected (workbook GEN-035), on each of the FRAMES frames:
  - Cockpit HEADING = Heading HEADING (the same text: value and unit);
  - Altitude ALTITUDE (ELLIPSOID) = Position Altitude (ellipsoid) (the same text: value and unit);
  - each value compared is a number with a unit (not "No data"), and HEADING is not the same on every frame (the
    values are live).
A sample with "No data" in it is skipped and logged (the 1 Hz "No data" flash, see GEN-036). The angle unit is left as
saved (both views follow it). Side effects: none (simulator only).
"""

import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.live_values import NO_DATA, decimals_of, value_and_unit
from Frame_Work_AICS2.helpers.main_window import angle_unit_buttons, selected_angle_units, wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.ui_find import is_gone_error
from Frame_Work_AICS2.helpers.view_vs_raw import UNITS, open_tiled
from Frame_Work_AICS2.helpers.views import content_elements, element_texts

PRODUCT = "OCT3-NS7700T"
RATE = 1  # Hz (workbook)
FRAMES = 5
SAMPLE_TIMEOUT = 20  # s: for FRAMES frames at 1 Hz
COCKPIT, HEADING, ALTITUDE, POSITION = "Cockpit", "Heading", "Altitude", "Position"
VIEWS = [COCKPIT, HEADING, ALTITUDE, POSITION]
COCKPIT_CAPTIONS = ["ROLL", "PITCH", "HEADING"]
# (view, caption) pairs that must show the same text on the same frame
PAIRS = [((COCKPIT, "HEADING"), (HEADING, "HEADING")),
         ((ALTITUDE, "ALTITUDE (ELLIPSOID)"), (POSITION, "Altitude (ellipsoid)"))]


def is_number(shown):
    value, unit = shown
    return decimals_of(value) is not None and unit in UNITS


def main():
    row = Row(
        "GEN-035",
        "Same value in every view",
        "On the same frame Cockpit HEADING = Heading HEADING and Altitude ALTITUDE (ELLIPSOID) = Position Altitude "
        f"(ellipsoid), on {FRAMES} frames.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    try:
        try:
            simulator = start_simulator(PRODUCT, rate=RATE)
            running = launch_app()
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start.", "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        window = running.window
        wait_for_start_screen(window, log)
        seconds, _ = connect(window, PRODUCT)
        if seconds is None:
            raise RuntimeError(f"\"{connected_text(PRODUCT)}\" not shown after pressing Connect")
        log.append(f"Simulator {PRODUCT} at {RATE} Hz; connected in {seconds:.2f} s; angle unit "
                   f"{selected_angle_units(angle_unit_buttons(window))}.")
        tiled = open_tiled(window, VIEWS, log)
        elements = content_elements(window)

        def texts(view):
            nonlocal elements
            try:
                return element_texts(elements[view])
            except Exception as error:  # a control went away: find the contents again
                if not is_gone_error(error):
                    raise
                elements = content_elements(window)
                return element_texts(elements[view])

        frames, skipped, with_no_data, samples = {}, 0, 0, 0
        start = time.monotonic()
        while len(frames) < FRAMES and time.monotonic() - start < SAMPLE_TIMEOUT:
            samples += 1
            read = {view: texts(view) for view in VIEWS}
            cockpit_again = texts(COCKPIT)
            key = tuple(value_and_unit(read[COCKPIT], caption) for caption in COCKPIT_CAPTIONS)
            if key != tuple(value_and_unit(cockpit_again, caption) for caption in COCKPIT_CAPTIONS):
                skipped += 1  # a frame arrived during the sample
                continue
            shown = [(value_and_unit(read[a_view], a_caption), value_and_unit(read[b_view], b_caption))
                     for (a_view, a_caption), (b_view, b_caption) in PAIRS]
            if any(value == NO_DATA for pair in shown for value, _ in pair) or any(v == NO_DATA for v, _ in key):
                with_no_data += 1
                continue
            if key not in frames:
                frames[key] = (time.monotonic() - start, shown)
        log.append(f"{samples} samples in {time.monotonic() - start:.1f} s: {len(frames)} frames, {skipped} skipped "
                   f"(a frame arrived during the sample), {with_no_data} with \"{NO_DATA}\" (skipped):\n" + "\n".join(
                       f"  {at:5.2f} s: " + "; ".join(
                           f"{a_view} {a_caption} {' '.join(map(str, a))} / {b_view} {b_caption} "
                           f"{' '.join(map(str, b))}"
                           for ((a_view, a_caption), (b_view, b_caption)), (a, b) in zip(PAIRS, shown))
                       for at, shown in frames.values()))

        compared = list(frames.values())
        headings = {shown[0][0] for _, shown in compared}
        checks = {
            f"Setup: {', '.join(VIEWS)} open and tiled without overlap": tiled,
        }
        for index, ((a_view, a_caption), (b_view, b_caption)) in enumerate(PAIRS):
            checks[f"On each of {FRAMES} frames {a_view} {a_caption} = {b_view} {b_caption} (value and unit, "
                   "numbers)"] = (len(compared) == FRAMES and all(
                       shown[index][0] == shown[index][1] and is_number(shown[index][0]) for _, shown in compared))
        checks["The values compared are live: HEADING differs between the frames"] = len(headings) > 1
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
            close_app(running)
            stop_simulator(simulator)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
