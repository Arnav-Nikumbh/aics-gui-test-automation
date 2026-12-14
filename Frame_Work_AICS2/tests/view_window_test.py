"""GEN-007: View window: open, no duplicate, minimise, maximise, close.

Setup: simulator OCT3-NS7700T at 1 Hz; AICS v2 started and connected; no view open (the welcome panel shows).
Steps: press "Velocity" in the sidebar twice (UIA Invoke); press its Minimise button; press "Velocity" in the sidebar
again; press Maximise; press it again (now Restore); double-click the window's title twice (the mouse: AICS reacts
to a real double-click only); press "Close this view.".
Expected (WorkArea.open / minimise / close, ViewWindow.toggleMaximise / buildTitleBar; workbook GEN-007):
  - two presses give one Velocity window (one title, one "Close this view." button);
  - Minimise ("Minimise. Click the view's sidebar icon to restore it.") hides it: no view window in the tree, and the
    welcome panel stays hidden (it shows only when no view is open, a minimised one counts as open);
  - the sidebar press brings it back at the same place and size (its content pane's rectangle unchanged);
  - Maximise ("Maximise: fill the work area.") makes it fill the work area (fullArea = the layer right of the
    sidebar, between the top bar and the status bar): its title bar at the top of the work area (Close button top
    within 12 px: border 1, padding 2, title padding 4, plus the button's own inset) and its content pane the same
    distance from the work area's left, right and bottom edges (within 2 px of each other, at most 24 px); the
    button's tooltip becomes "Restore the earlier size.";
  - Restore gives the earlier place and size back and the tooltip "Maximise: fill the work area." again;
  - a title double-click maximises (the same rectangle as Maximise), a second one restores;
  - "Close this view." removes the window and the welcome panel shows again.
The work area's edges are taken from the sidebar's rectangle (the first Pane) and the main window's right edge.
"""

import sys
import traceback
from pathlib import Path

import win32gui
from pywinauto import mouse

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.dialogs import is_foreground
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.ui_find import bring_to_front, find, snapshot, wait_until
from Frame_Work_AICS2.helpers.views import (
    CLOSE_TOOLTIP, MAXIMISE_TOOLTIP, MINIMISE_TOOLTIP, RESTORE_TOOLTIP, VIEW_CLOSE_TIMEOUT,
    WELCOME_TITLE, layout, window_button, window_texts,
)

PRODUCT = "OCT3-NS7700T"
RATE = 1  # Hz
VIEW = "Velocity"
STATE_TIMEOUT = 3  # s: from a press to the window's new state (tooltip, rectangle, gone or back)
TITLE_BAR_INSET = 12  # px: most from the work area's top to the maximised window's Close button top
EDGE_INSET = 24  # px: most from a work area edge to the maximised window's content pane
EDGE_SPREAD = 2  # px: most difference between the left, right and bottom insets


def frames_of(window):
    return [frame for frame in layout(window)[1] if frame.title == VIEW]


def one_frame(window):
    """The Velocity frame if exactly one view window is open and it is Velocity, else None."""
    sidebar, frames = layout(window)
    return frames[0] if len(frames) == 1 and frames[0].title == VIEW and frames[0].content_rect else None


def wait_for_frame(window, condition):
    """The Velocity frame once ``condition(frame)`` holds, or None after STATE_TIMEOUT."""
    return wait_until(lambda: (lambda frame: frame if frame and condition(frame) else None)(one_frame(window)),
                      STATE_TIMEOUT)


def press_sidebar(window):
    buttons = find(snapshot(window), control_type="Button", name=VIEW)
    if len(buttons) != 1:
        raise RuntimeError(f"{len(buttons)} sidebar buttons named \"{VIEW}\"")
    bring_to_front(window)
    buttons[0].control.invoke()


def press_window_button(window, tooltip):
    bring_to_front(window)
    window_button(window, VIEW, tooltip).invoke()


def double_click_title(window, frame, log):
    bring_to_front(window)
    left, top, right, bottom = frame.title_rect
    if not is_foreground(window):
        log.append("The main window was not in front before the double-click.")
    mouse.double_click(coords=((left + right) // 2, (top + bottom) // 2))


def work_area(window, sidebar):
    """(left, top, right, bottom) of the work area: right of the sidebar, as high as it, to the window's right."""
    _, _, client_width, _ = win32gui.GetClientRect(window.handle)
    client_right, _ = win32gui.ClientToScreen(window.handle, (client_width, 0))
    return sidebar[2], sidebar[1], client_right, sidebar[3]


def fills(frame, area):
    """(fills the work area, insets text): see the docstring."""
    left, top, right, bottom = frame.content_rect
    insets = (left - area[0], area[2] - right, area[3] - bottom)
    title_inset = frame.close_rect[1] - area[1]
    ok = (0 <= title_inset <= TITLE_BAR_INSET and all(0 <= inset <= EDGE_INSET for inset in insets)
          and max(insets) - min(insets) <= EDGE_SPREAD)
    return ok, (f"Close button {title_inset} px below the work area's top; content pane {insets[0]} / {insets[1]} / "
                f"{insets[2]} px from its left / right / bottom")


def main():
    row = Row(
        "GEN-007",
        "View window: open, no duplicate, minimise, maximise, close",
        "Two sidebar presses give one Velocity window; Minimise hides it and the welcome panel stays hidden; the "
        "sidebar brings it back at the same size; Maximise fills the work area (tooltip \"Restore the earlier "
        "size.\"); Restore and a title double-click toggle the same; Close removes it and the welcome panel returns.",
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
        window = running.window
        wait_for_start_screen(window, log)
        seconds, _ = connect(window, PRODUCT)
        if seconds is None:
            raise RuntimeError(f"\"{connected_text(PRODUCT)}\" not shown after pressing Connect")
        sidebar, frames = layout(window)
        area = work_area(window, sidebar)
        log.append(f"Connected in {seconds:.2f} s. Sidebar {sidebar}; work area {area}; view windows "
                   f"{[frame.title for frame in frames] or 'none'}; welcome panel "
                   + ("shown." if WELCOME_TITLE in window_texts(window) else "not shown."))
        checks["Before: no view window open and the welcome panel shown"] = (
            not frames and WELCOME_TITLE in window_texts(window))

        press_sidebar(window)
        opened = wait_for_frame(window, lambda frame: True)
        press_sidebar(window)
        wait_until(lambda: len(layout(window)[1]) > 1, 1)  # a second window would show within this
        sidebar, frames = layout(window)
        normal = one_frame(window)
        log.append(f"Pressed \"{VIEW}\" twice: view windows {[frame.title for frame in frames]}; content pane "
                   f"{normal.content_rect if normal else None}.")
        checks[f"Two sidebar presses give one \"{VIEW}\" window (one title, one \"{CLOSE_TOOLTIP}\")"] = (
            opened is not None and normal is not None)
        if normal is None:
            raise RuntimeError(f"Not exactly one \"{VIEW}\" window open")

        press_window_button(window, MINIMISE_TOOLTIP)
        gone = wait_until(lambda: not layout(window)[1], STATE_TIMEOUT)
        welcome = WELCOME_TITLE in window_texts(window)
        log.append(f"Pressed Minimise: view windows {[frame.title for frame in layout(window)[1]] or 'none'}; "
                   f"welcome panel {'shown' if welcome else 'not shown'}.")
        checks["Minimise hides the window and the welcome panel stays hidden"] = bool(gone) and not welcome

        press_sidebar(window)
        back = wait_for_frame(window, lambda frame: True)
        log.append(f"Pressed \"{VIEW}\" in the sidebar: content pane {back.content_rect if back else None}.")
        checks["The sidebar press brings it back at the same place and size"] = (
            back is not None and back.content_rect == normal.content_rect)

        press_window_button(window, MAXIMISE_TOOLTIP)
        maximised = wait_for_frame(window, lambda frame: frame.maximise_help == RESTORE_TOOLTIP)
        filled, insets = fills(maximised, area) if maximised else (False, "not maximised")
        log.append(f"Pressed Maximise: tooltip \"{maximised.maximise_help if maximised else one_frame(window)}\"; "
                   f"content pane {maximised.content_rect if maximised else None}; {insets}.")
        checks[f"Maximise fills the work area and the button's tooltip becomes \"{RESTORE_TOOLTIP}\""] = (
            maximised is not None and filled)

        press_window_button(window, RESTORE_TOOLTIP)
        restored = wait_for_frame(window, lambda frame: frame.maximise_help == MAXIMISE_TOOLTIP)
        log.append(f"Pressed Restore: content pane {restored.content_rect if restored else None}.")
        checks[f"Restore gives the earlier place and size and the tooltip \"{MAXIMISE_TOOLTIP}\" back"] = (
            restored is not None and restored.content_rect == normal.content_rect)

        double_click_title(window, restored or one_frame(window), log)
        clicked = wait_for_frame(window, lambda frame: frame.maximise_help == RESTORE_TOOLTIP)
        log.append(f"Double-clicked the title: content pane {clicked.content_rect if clicked else None}.")
        checks["A title double-click maximises it (as Maximise)"] = (
            clicked is not None and maximised is not None and clicked.content_rect == maximised.content_rect)

        double_click_title(window, clicked or one_frame(window), log)
        clicked_back = wait_for_frame(window, lambda frame: frame.maximise_help == MAXIMISE_TOOLTIP)
        log.append(f"Double-clicked the title again: content pane {clicked_back.content_rect if clicked_back else None}.")
        checks["A second title double-click restores the earlier place and size"] = (
            clicked_back is not None and clicked_back.content_rect == normal.content_rect)

        press_window_button(window, CLOSE_TOOLTIP)
        closed = wait_until(lambda: not layout(window)[1] and WELCOME_TITLE in window_texts(window),
                            VIEW_CLOSE_TIMEOUT)
        log.append(f"Pressed \"{CLOSE_TOOLTIP}\": view windows {[f.title for f in layout(window)[1]] or 'none'}; "
                   f"welcome panel {'shown' if WELCOME_TITLE in window_texts(window) else 'not shown'}.")
        checks["Close removes the window and the welcome panel shows again"] = bool(closed)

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
