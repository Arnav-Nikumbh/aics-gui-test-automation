"""GEN-036: Values show "No data" without data (simulator).

Setup: simulator for OCT3-NS7700T at RATE (1 Hz); AICS v2 started; Velocity opened from the sidebar before connecting
(it shows "Velocity is not available" then). The workbook names no rate: at 1 Hz the time between connecting and the
first frame is long enough to read (AICS decodes output messages only once connected, Session.finishConnect, and the
simulator sends one set a second from the moment AICS opened the link, so the next set comes 0.5-0.7 s after
"Connected"; measured 2026-12-14); at the simulator's default 10 Hz it would last under 0.1 s.
Steps: press Connect: AICS rebuilds the open Velocity window at once; read only its content (the first Pane after its
"Close this view." button, found again until the rebuilt window has one) as fast as possible until two frames' values
were shown; then watch FLOW_FRAMES frames; then stop the simulator (its process is ended, the TCP link breaks).
Expected (workbook GEN-036, and GEN-018 for the link loss):
  - right after connecting, before the first frame, every value of Velocity (SPEED, North, East, Down, Vel X, Vel Y,
    Vel Z) reads "No data" with its unit hidden (LiveValue.showNoData: the unit Label is hidden, so it is not in the
    UIA tree and the next caption follows the value);
  - the first frame's values then show as numbers with "m/s" and 2 decimals within FIRST_FRAME_LIMIT s of connecting;
  - while data flows the values change with each frame and are numbers with their unit (FLOW_FRAMES frames). A
    read showing "No data" between two frames is logged as an observation, not failed: at 1 Hz a value is exactly
    as old as STALE_AFTER_MS (1000 ms) when the next frame is due, so it can flash "No data" for a moment (seen
    2026-12-11 / 14, once in 8 to 30 s; possible GUI defect to raise with the testing lead, as in GEN-005);
  - after the simulator stops: "Connection lost: ..." and "Disconnected" within LOSS_LIMIT s, Velocity closed, no
    dialog, and the message still shown MESSAGE_STAY s later (a problem message is not hidden after 5 s like an
    information message, StatusBar).
Side effects: none (simulator only).
"""

import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from pywinauto.uia_defines import IUIA

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import DISCONNECTED, StatusBar, connected_text
from Frame_Work_AICS2.helpers.dialogs import dialogs
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.live_values import NO_DATA, decimals_of, value_and_unit
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.ui_find import bring_to_front, find, is_gone_error, snapshot
from Frame_Work_AICS2.helpers.view_vs_raw import UNITS
from Frame_Work_AICS2.helpers.views import CLOSE_TOOLTIP, element_texts, open_view, view_window_titles, window_texts

PRODUCT = "OCT3-NS7700T"
RATE = 1  # Hz
VIEW = "Velocity"
CAPTIONS = ["SPEED", "North", "East", "Down", "Vel X", "Vel Y", "Vel Z"]  # VelocityView, as shown
UNIT, DECIMALS = "m/s", 2
CONNECT_WATCH = 6  # s of fast reads after pressing Connect
FIRST_FRAME_LIMIT = 2.5  # s: from pressing Connect to the first frame's values (connect 0.3-0.5 s, then up to 1 s)
FLOW_FRAMES = 5
FLOW_TIMEOUT = 10  # s: for FLOW_FRAMES frames at 1 Hz
LOSS_LIMIT = 5  # s: from stopping the simulator to "Disconnected"
MESSAGE_STAY = 6  # s after "Disconnected": longer than the 5 s an information message stays
LOST_PREFIX = "Connection lost: "


def view_content(window):
    """The first Pane after a "Close this view." button (the only view window's content), or None: one cached UIA
    read of the Buttons and Panes only, faster than views.content_elements, which reads every Text too."""
    uia = IUIA()
    dll, iuia = uia.UIA_dll, uia.iuia
    cache = iuia.CreateCacheRequest()
    for prop in (dll.UIA_HelpTextPropertyId, dll.UIA_ControlTypePropertyId):
        cache.AddProperty(prop)
    kinds = [iuia.CreatePropertyCondition(dll.UIA_ControlTypePropertyId, kind)
             for kind in (dll.UIA_ButtonControlTypeId, dll.UIA_PaneControlTypeId)]
    found = iuia.ElementFromHandle(window.handle).FindAllBuildCache(
        dll.TreeScope_Descendants, iuia.CreateOrCondition(*kinds), cache)
    after_close = False
    for index in range(found.Length):
        element = found.GetElement(index)
        if element.CachedControlType == dll.UIA_ButtonControlTypeId and element.CachedHelpText == CLOSE_TOOLTIP:
            after_close = True
        elif after_close and element.CachedControlType == dll.UIA_PaneControlTypeId:
            return element
    return None


def no_data_shown(values):
    """Every caption shown with "No data" and no unit after it."""
    return all(value == NO_DATA and unit not in UNITS for value, unit in values.values())


def numbers_shown(values):
    """Every caption shown with a number of DECIMALS decimals and UNIT after it."""
    return all(decimals_of(value) == DECIMALS and unit == UNIT for value, unit in values.values())


def describe(values):
    return ", ".join(f"{caption} {value}" + (f" {unit}" if unit in UNITS else "")
                     for caption, (value, unit) in values.items())


def main():
    row = Row(
        "GEN-036",
        "Values show \"No data\" without data",
        f"Right after connecting, before the first frame, every {VIEW} value reads \"{NO_DATA}\" without its unit; "
        f"then numbers with \"{UNIT}\" that change with each frame; when the simulator stops, \"{LOST_PREFIX}...\" and "
        f"\"{DISCONNECTED}\" are shown and {VIEW} closes.",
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
        if open_view(window, VIEW) is None:
            raise RuntimeError(f"{VIEW} did not open before connecting")
        locked = [name for name in window_texts(window) if name.startswith(f"{VIEW} is not available")]
        log.append(f"{VIEW} opened before connecting: " + (f"\"{locked[0]}\"." if locked else "no \"not available\" "
                                                          "text shown."))
        buttons = find(snapshot(window), control_type="Button", name="Connect", shown_only=True)
        if len(buttons) != 1:
            raise RuntimeError(f"{len(buttons)} shown buttons named \"Connect\"")

        # Connect, then read Velocity's content as fast as possible
        bring_to_front(window)
        pressed = time.monotonic()
        buttons[0].control.invoke()
        reads, content, frames_seen = [], None, []
        while time.monotonic() - pressed < CONNECT_WATCH and len(frames_seen) < 2:
            at = time.monotonic() - pressed
            try:
                content = content or view_content(window)
                names = element_texts(content) if content is not None else []
            except Exception as error:  # the window was rebuilt during the read: find its content again
                if not is_gone_error(error):
                    raise
                content = None
                continue
            values = {caption: value_and_unit(names, caption) for caption in CAPTIONS}
            reads.append((at, values))
            if numbers_shown(values) and tuple(values.values()) not in frames_seen:
                frames_seen.append(tuple(values.values()))
        link = StatusBar(window).link_text()
        no_data_reads = [at for at, values in reads if no_data_shown(values)]
        first_numbers = next((at for at, values in reads if numbers_shown(values)), None)
        log.append(f"Connect pressed; {len(reads)} reads of {VIEW}'s content in {reads[-1][0] if reads else 0:.2f} s; "
                   f"link text after: \"{link}\". Reads:\n" + "\n".join(
                       f"  {at:5.2f} s: " + (describe(values) if any(v for v, _ in values.values()) else
                                            "no Velocity values yet (window not rebuilt)") for at, values in reads))
        before_first = [at for at in no_data_reads if first_numbers is None or at < first_numbers]

        # Data flowing
        flow, flashes, previous = [], [], None
        start = time.monotonic()
        while content is not None and time.monotonic() - start < FLOW_TIMEOUT and len(flow) < FLOW_FRAMES:
            names = element_texts(content)
            values = {caption: value_and_unit(names, caption) for caption in CAPTIONS}
            if any(value == NO_DATA for value, _ in values.values()):
                flashes.append((round(time.monotonic() - start, 2),
                                [caption for caption, (value, _) in values.items() if value == NO_DATA]))
            # a frame counts once two reads in a row show the same numbers: a read during an update can show
            # NAV_PARA2's new Vel X/Y/Z with NAV_PARA1's old SPEED/North/East/Down (sent a few ms apart)
            elif numbers_shown(values) and values == previous and (not flow or values != flow[-1][1]):
                flow.append((time.monotonic() - start, values))
            previous = values
        log.append(f"Data flowing: {len(flow)} frames (sets of values read twice in a row) in "
                   f"{time.monotonic() - start:.1f} s:\n"
                   + "\n".join(f"  {at:5.2f} s: {describe(values)}" for at, values in flow))
        if flashes:
            log.append(f"Observation: \"{NO_DATA}\" read between frames at {RATE} Hz (s into the watch, captions): "
                       f"{flashes} (possible GUI defect: STALE_AFTER_MS = 1000 ms = the frame period; not failed).")

        # Stop the simulator
        bar = StatusBar(window)
        stopped_at = time.monotonic()
        stop_simulator(simulator)
        simulator = None
        watch_started = time.monotonic()  # stopping takes 1-2 s; AICS may already show the loss by then
        seconds, changes = bar.watch(lambda texts: DISCONNECTED in texts, LOSS_LIMIT + 5)
        texts_then = changes[-1][1] if changes else []
        disconnected_in = None if seconds is None else watch_started - stopped_at + seconds  # at most this
        lost = [text for text in texts_then if text.startswith(LOST_PREFIX)]
        titles = view_window_titles(window)
        opened = dialogs(window, running.process_id)
        time.sleep(MESSAGE_STAY)
        texts_later = bar.read()[0]
        still = [text for text in texts_later if text.startswith(LOST_PREFIX)]
        log.append("Simulator stopped; status bar " + (f"\"{DISCONNECTED}\" at most {disconnected_in:.2f} s after the "
                                                      "stop began" if disconnected_in is not None else
                                                      "never disconnected")
                   + f": {texts_then}; view windows: {titles}; dialogs: {[item.window_text() for item in opened]}; "
                   f"{MESSAGE_STAY} s later: {texts_later}.")

        checks = {
            f"Right after connecting, before the first frame, every {VIEW} value reads \"{NO_DATA}\" with no unit": (
                bool(before_first)),
            f"The first frame's values then show as numbers with \"{UNIT}\" and {DECIMALS} decimals within "
            f"{FIRST_FRAME_LIMIT} s of pressing Connect": (
                first_numbers is not None and first_numbers <= FIRST_FRAME_LIMIT and link == connected_text(PRODUCT)),
            f"While data flows the values change with each frame and show numbers with their unit ({FLOW_FRAMES} "
            "frames)": len(flow) >= FLOW_FRAMES,
            f"After the simulator stops: \"{LOST_PREFIX}...\" and \"{DISCONNECTED}\" within {LOSS_LIMIT} s": (
                disconnected_in is not None and disconnected_in <= LOSS_LIMIT and bool(lost)),
            f"{VIEW} is closed and no dialog opens": VIEW not in titles and not opened,
            f"The \"{LOST_PREFIX}...\" message is still shown {MESSAGE_STAY} s later": bool(still),
        }
        if before_first:
            log.append(f"\"{NO_DATA}\" without units read {before_first[0]:.2f} s after pressing Connect"
                       + (f", numbers {first_numbers:.2f} s." if first_numbers is not None else "; numbers never."))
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
