"""GEN-009: Move a view to a separate window and back.

Setup: simulator OCT3-NS7700T at 1 Hz; AICS v2 started and connected; only Raw Data open.
Steps: right-click the Raw Data window's title (the mouse: the menu is a context menu) and choose "Move to separate
window" (UIA Invoke); read the new window; press its "Back to main window" (UIA Invoke); move it out again the same
way and close the separate window (its title bar X: a posted WM_CLOSE).
Expected (ViewWindow.buildTitleBar, WorkArea.moveToSeparateWindow / moveBackToMain / forgetSeparate, SeparateWindow;
workbook GEN-009):
  - the title's context menu holds "Move to separate window";
  - a top-level window "Raw Data - Aeron INS Connect Suite" appears (owned by the main window), the Raw Data window
    leaves the main window, and the separate window keeps receiving lines (its frame count rises);
  - "Back to main window" (tooltip "Show this view inside the main window again.") closes the separate window and
    puts Raw Data back inside the main window at the same size (width: title Text to Close button; height: Close
    button to the bottom of its list of lines; each within 2 px of before), and it keeps receiving lines there;
  - closing the separate window closes the view: no separate window, no Raw Data window, the welcome panel shows.
Source note: moveBackToMain sizes the window from SeparateWindow.size(), which is the Stage's width and height; on
Windows these include the window frame, so the size check is where a difference would show.
"""

import sys
import traceback
from pathlib import Path

import win32con
import win32gui
from pywinauto import mouse

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.dialogs import find_dialog, owner_handle
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.raw_data import RAW_DATA, frames_rising
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.ui_find import bring_to_front, find, snapshot, wait_until
from Frame_Work_AICS2.helpers.views import WELCOME_TITLE, layout, open_view, window_texts

PRODUCT = "OCT3-NS7700T"
RATE = 1  # Hz
SEPARATE_TITLE = f"{RAW_DATA} - Aeron INS Connect Suite"
MOVE_OUT = "Move to separate window"
BACK = "Back to main window"
BACK_TOOLTIP = "Show this view inside the main window again."
MENU_TIMEOUT = 3  # s: from the right-click to the context menu's item
STATE_TIMEOUT = 5  # s: from a menu item, button or close to the windows in their new state
SIZE_TOLERANCE = 2  # px


def raw_data_frame(window):
    frames = [frame for frame in layout(window)[1] if frame.title == RAW_DATA]
    return frames[0] if len(frames) == 1 and frames[0].content_rect else None


def size_of(frame):
    """(width, height) of a view window as measured: title Text left to Close button right, Close button top to the
    bottom of its content."""
    return frame.close_rect[2] - frame.title_rect[0], frame.content_rect[3] - frame.close_rect[1]


def move_out(window, process_id, log):
    """Right-click the Raw Data title, choose "Move to separate window"; return (menu item names, separate window)."""
    frame = raw_data_frame(window)
    if frame is None:
        raise RuntimeError(f"No {RAW_DATA} window in the main window")
    before = {item.element_info.runtime_id for item in window.descendants(control_type="MenuItem")}
    bring_to_front(window)
    left, top, right, bottom = frame.title_rect
    mouse.right_click(coords=((left + right) // 2, (top + bottom) // 2))
    items = wait_until(lambda: [item for item in find(snapshot(window), control_type="MenuItem")
                                if item.control.element_info.runtime_id not in before], MENU_TIMEOUT) or []
    names = [item.name for item in items]
    chosen = [item for item in items if item.name == MOVE_OUT]
    if len(chosen) != 1:
        raise RuntimeError(f"The title's context menu shows {names}, not one \"{MOVE_OUT}\"")
    chosen[0].control.invoke()
    separate = wait_until(lambda: find_dialog(window, process_id, SEPARATE_TITLE), STATE_TIMEOUT)
    log.append(f"Right-clicked the {RAW_DATA} title: menu {names}; chose \"{MOVE_OUT}\": separate window "
               + (f"\"{SEPARATE_TITLE}\" shown." if separate else "not shown."))
    return names, separate


def main():
    row = Row(
        "GEN-009",
        "Move a view to a separate window and back",
        f"A top-level window \"{SEPARATE_TITLE}\" appears and keeps receiving lines; \"{BACK}\" (tooltip "
        f"\"{BACK_TOOLTIP}\") puts it back inside the main window at the same size; closing the separate window "
        "closes the view.",
    )
    running = simulator = None
    log, fatal_error, checks = [], None, {}
    try:
        try:
            simulator = start_simulator(PRODUCT, rate=RATE)
            running = launch_app()
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start.", str(error))
            return summarize({row.test_case_id: row})
        window, process_id = running.window, running.process_id
        wait_for_start_screen(window, log)
        seconds, _ = connect(window, PRODUCT)
        if seconds is None:
            raise RuntimeError(f"\"{connected_text(PRODUCT)}\" not shown after pressing Connect")
        if open_view(window, RAW_DATA) is None:
            raise RuntimeError(f"{RAW_DATA} did not open")
        inside = wait_until(lambda: raw_data_frame(window), STATE_TIMEOUT)
        if inside is None:
            raise RuntimeError(f"No {RAW_DATA} window with its list of lines")
        log.append(f"Connected in {seconds:.2f} s; {RAW_DATA} open: Close {inside.close_rect}, list "
                   f"{inside.content_rect}, size {size_of(inside)} px.")

        names, separate = move_out(window, process_id, log)
        checks[f"The title's context menu holds \"{MOVE_OUT}\""] = MOVE_OUT in names
        left_main = wait_until(lambda: raw_data_frame(window) is None, STATE_TIMEOUT)
        if separate is not None:
            client = win32gui.GetClientRect(separate.handle)
            first, higher = frames_rising(separate)
            owner = owner_handle(separate)
            log.append(f"Separate window: owner {'the main window' if owner == window.handle else owner}; client "
                       f"area {client[2]} x {client[3]} px; frame count {first} then {higher}.")
            checks[f"A top-level window \"{SEPARATE_TITLE}\" appears, owned by the main window, and {RAW_DATA} "
                   "leaves the main window"] = owner == window.handle and bool(left_main)
            checks["The separate window keeps receiving lines (frame count rises)"] = (
                first is not None and higher is not None)
            backs = find(snapshot(separate), control_type="Button", name=BACK)
            log.append(f"\"{BACK}\" buttons: {[(item.name, item.help) for item in backs]}.")
            if len(backs) != 1:
                raise RuntimeError(f"{len(backs)} \"{BACK}\" buttons in the separate window")
            back_tooltip = backs[0].help
            backs[0].control.invoke()
        else:
            checks[f"A top-level window \"{SEPARATE_TITLE}\" appears, owned by the main window, and {RAW_DATA} "
                   "leaves the main window"] = False
            raise RuntimeError(f"No \"{SEPARATE_TITLE}\" window")

        returned = wait_until(lambda: find_dialog(window, process_id, SEPARATE_TITLE) is None
                              and raw_data_frame(window), STATE_TIMEOUT)
        if returned:
            width, height = size_of(returned)
            before_width, before_height = size_of(inside)
            first, higher = frames_rising(window)
            log.append(f"Pressed \"{BACK}\": separate window gone; {RAW_DATA} back: Close {returned.close_rect}, list "
                       f"{returned.content_rect}, size {width} x {height} px (before {before_width} x "
                       f"{before_height}: {width - before_width:+d} / {height - before_height:+d} px); frame count "
                       f"{first} then {higher}.")
        else:
            log.append(f"Pressed \"{BACK}\": separate window still open or {RAW_DATA} not back in the main window.")
        checks[f"\"{BACK}\" (tooltip \"{BACK_TOOLTIP}\") closes the separate window and puts {RAW_DATA} back "
               "inside the main window"] = bool(returned) and back_tooltip == BACK_TOOLTIP
        checks[f"{RAW_DATA} comes back at the same size (width and height within {SIZE_TOLERANCE} px)"] = (
            bool(returned) and abs(width - before_width) <= SIZE_TOLERANCE
            and abs(height - before_height) <= SIZE_TOLERANCE)
        checks[f"Back in the main window {RAW_DATA} keeps receiving lines"] = (
            bool(returned) and first is not None and higher is not None)

        _, separate = move_out(window, process_id, log)
        if separate is None:
            raise RuntimeError(f"No \"{SEPARATE_TITLE}\" window the second time")
        win32gui.PostMessage(separate.handle, win32con.WM_CLOSE, 0, 0)
        closed = wait_until(lambda: find_dialog(window, process_id, SEPARATE_TITLE) is None
                            and raw_data_frame(window) is None and WELCOME_TITLE in window_texts(window),
                            STATE_TIMEOUT)
        log.append("Closed the separate window: "
                   + ("it is gone, no Raw Data window in the main window, welcome panel shown." if closed else
                      f"separate window {'gone' if find_dialog(window, process_id, SEPARATE_TITLE) is None else 'open'}"
                      f"; view windows {[frame.title for frame in layout(window)[1]]}; welcome panel "
                      f"{'shown' if WELCOME_TITLE in window_texts(window) else 'not shown'}."))
        checks["Closing the separate window closes the view (no window left, the welcome panel shows)"] = bool(closed)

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
