"""GEN-008: Windows menu: Tile, Cascade, Minimise all, Restore all, Close all.

Setup: simulator OCT3-NS7700T at 1 Hz; AICS v2 started and connected; Cockpit, Heading, Velocity and Raw Data open.
Steps: open the Windows menu (the icon-only button with the tooltip "Windows: arrange, minimise, restore or close the
open views.", UIA Invoke) and choose each item in turn (UIA Invoke): "Tile", "Cascade", "Minimise all",
"Restore all", "Close all".
Expected (TopBar.windowsMenu, WorkArea, ArrangeRules; workbook GEN-008):
  - the menu holds exactly Tile, Cascade, Minimise all, Restore all, Close all;
  - Tile: the four windows do not overlap and stay inside the work area; beyond the workbook, each sits in its own
    cell of ArrangeRules.tile (2 x 2, gap 8): its Close button 7 JavaFX px (border 1, padding 2, title padding 4) inside
    the cell's top and right edge, +/- 2 screen px, and its content (Pane, or Raw Data's List) inside the cell;
  - Cascade: they overlap with growing offsets: each window overlaps the next, and their Close buttons step right
    and down by the cascade step (28 JavaFX px) each, +/- 1 screen px; beyond the workbook, at the places of
    ArrangeRules.cascade (offsets 28, 56, 84, 112; 60 % of the work area) as for Tile;
  - Minimise all: no view window visible, and the welcome panel stays hidden (minimised views are still open);
  - Restore all: all four visible again, each at the place it had before (Close button and content unchanged);
  - Close all: no view open and the welcome panel shows.
What is measured: a view window is not a UIA element, so it is seen through its title bar band (title Text to Close
button) and its content (its first Pane, or Raw Data's List). JavaFX px are converted with the window's display scale
(DPI / 96).
The work area is right of the sidebar, as high as it (views.layout).
"""

import math
import sys
import traceback
from pathlib import Path

import win32gui

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.ui_find import wait_until
from Frame_Work_AICS2.helpers.views import (
    WELCOME_TITLE, choose_in_windows_menu, display_scale, layout, open_view, overlap,
    visible_parts, window_texts,
)

PRODUCT = "OCT3-NS7700T"
RATE = 1  # Hz
VIEWS = ("Cockpit", "Heading", "Velocity", "Raw Data")
MENU_ITEMS = ["Tile", "Cascade", "Minimise all", "Restore all", "Close all"]
GAP = 8  # JavaFX px between tiles (WorkArea.GAP)
CASCADE_STEP = 28  # JavaFX px (WorkArea.CASCADE_STEP)
CASCADE_SIZE_FRACTION = 0.6  # ArrangeRules.CASCADE_SIZE_FRACTION
TITLE_BAR_INSET = 7  # JavaFX px from a window's top / right edge to its Close button (border 1, padding 2, title 4)
INSET_TOLERANCE = 2  # screen px
STEP_TOLERANCE = 1  # screen px
STATE_TIMEOUT = 3  # s: from choosing an item to the windows in their new state


def tile_cells(count, width, height, gap):
    """ArrangeRules.tile in Python: (x, y, width, height) per window, in JavaFX px of the work area."""
    columns = math.ceil(math.sqrt(count))
    rows = math.ceil(count / columns)
    cell_height = (height - gap * (rows + 1)) / rows
    cells, placed = [], 0
    for row in range(rows):
        in_row = min(columns, count - placed)
        cell_width = (width - gap * (in_row + 1)) / in_row
        for column in range(in_row):
            cells.append((gap + column * (cell_width + gap), gap + row * (cell_height + gap), cell_width,
                          cell_height))
        placed += in_row
    return cells


def cascade_cells(count, width, height, step):
    """ArrangeRules.cascade in Python."""
    cell_width, cell_height = width * CASCADE_SIZE_FRACTION, height * CASCADE_SIZE_FRACTION
    room = min(width - cell_width, height - cell_height) - step
    fit = max(1, math.floor(room / step) + 1)
    return [(step + (index % fit) * step,) * 2 + (cell_width, cell_height) for index in range(count)]


def on_screen(cell, area, scale):
    x, y, width, height = cell
    left, top = area[0] + x * scale, area[1] + y * scale
    return left, top, left + width * scale, top + height * scale


def placement_problems(frames, cells, area, scale):
    """For each window, match the cell its Close button belongs to; list what is off. Each cell used once."""
    problems, used = [], set()
    inset = TITLE_BAR_INSET * scale
    for frame in frames:
        match = None
        for index, cell in enumerate(cells):
            left, top, right, bottom = on_screen(cell, area, scale)
            if (index not in used and abs(frame.close_rect[1] - (top + inset)) <= INSET_TOLERANCE
                    and abs(frame.close_rect[2] - (right - inset)) <= INSET_TOLERANCE):
                match = index
                break
        if match is None:
            problems.append(f"{frame.title}: Close button {frame.close_rect} is in no free cell")
            continue
        used.add(match)
        left, top, right, bottom = on_screen(cells[match], area, scale)
        if frame.content_rect and not (left <= frame.content_rect[0] and top <= frame.content_rect[1]
                                    and frame.content_rect[2] <= right and frame.content_rect[3] <= bottom):
            problems.append(f"{frame.title}: content {frame.content_rect} not inside its cell "
                            f"{tuple(round(value) for value in (left, top, right, bottom))}")
    return problems


def overlaps(first, second):
    return any(overlap(a, b) for a in visible_parts(first) for b in visible_parts(second))


def inside(frame, area):
    return all(area[0] <= left and area[1] <= top and right <= area[2] and bottom <= area[3]
               for left, top, right, bottom in visible_parts(frame))


def describe(frames):
    return "; ".join(f"{frame.title}: Close {frame.close_rect}, content {frame.content_rect}" for frame in frames)


def choose(window, item, log):
    """Choose ``item`` in the Windows menu; return the item names the menu showed."""
    names = choose_in_windows_menu(window, item)
    log.append(f"Chose \"{item}\" in the Windows menu ({names}).")
    return names


def wait_for_frames(window, condition):
    """The view frames once ``condition(frames)`` holds, or the last read after STATE_TIMEOUT."""
    return wait_until(lambda: (lambda frames: frames if condition(frames) else None)(layout(window)[1]),
                      STATE_TIMEOUT) or layout(window)[1]


def work_area(window, sidebar):
    _, _, client_width, _ = win32gui.GetClientRect(window.handle)
    client_right, _ = win32gui.ClientToScreen(window.handle, (client_width, 0))
    return sidebar[2], sidebar[1], client_right, sidebar[3]


def main():
    row = Row(
        "GEN-008",
        "Windows menu: Tile, Cascade, Minimise all, Restore all, Close all",
        "Tile: the four windows do not overlap and stay inside the work area; Cascade: they overlap with growing "
        "offsets; Minimise all: none visible; Restore all: all four visible again; Close all: no view open and the "
        "welcome panel shows.",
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
        for view in VIEWS:
            if open_view(window, view) is None:
                raise RuntimeError(f"{view} did not open")
        sidebar, frames = layout(window)
        area, scale = work_area(window, sidebar), display_scale(window)
        width, height = (area[2] - area[0]) / scale, (area[3] - area[1]) / scale
        log.append(f"Connected in {seconds:.2f} s; opened {', '.join(VIEWS)}. Work area {area} = {width:.1f} x "
                   f"{height:.1f} JavaFX px at display scale {scale:g}. Windows: {describe(frames)}.")

        names = choose(window, "Tile", log)
        checks["The Windows menu holds " + ", ".join(MENU_ITEMS)] = names == MENU_ITEMS
        cells = tile_cells(len(VIEWS), width, height, GAP)
        tiled = wait_for_frames(window, lambda found: not placement_problems(found, cells, area, scale))
        problems = placement_problems(tiled, cells, area, scale)
        crossing = [f"{a.title} / {b.title}" for i, a in enumerate(tiled) for b in tiled[i + 1:] if overlaps(a, b)]
        outside = [frame.title for frame in tiled if not inside(frame, area)]
        log.append(f"Tile: {describe(tiled)}. Overlapping: {crossing or 'none'}; outside the work area: "
                   f"{outside or 'none'}; placement: {'; '.join(problems) or 'each window in its own tile cell'}.")
        checks["Tile: the four windows do not overlap and stay inside the work area"] = (
            len(tiled) == len(VIEWS) and not crossing and not outside)
        checks["Tile: each window in its own cell of ArrangeRules.tile (2 x 2, gap 8)"] = (
            len(tiled) == len(VIEWS) and not problems)

        choose(window, "Cascade", log)
        cells = cascade_cells(len(VIEWS), width, height, CASCADE_STEP)
        cascaded = wait_for_frames(window, lambda found: not placement_problems(found, cells, area, scale))
        ordered = sorted(cascaded, key=lambda frame: frame.close_rect[1])
        steps = [(b.close_rect[2] - a.close_rect[2], b.close_rect[1] - a.close_rect[1])
                 for a, b in zip(ordered, ordered[1:])]
        step = CASCADE_STEP * scale
        growing = all(abs(dx - step) <= STEP_TOLERANCE and abs(dy - step) <= STEP_TOLERANCE for dx, dy in steps)
        chained = all(overlaps(a, b) for a, b in zip(ordered, ordered[1:]))
        problems = placement_problems(cascaded, cells, area, scale)
        log.append(f"Cascade: {describe(ordered)}. Close button steps (right, down) {steps} px, expected "
                   f"{step:g}; each overlaps the next: {chained}; placement: "
                   f"{'; '.join(problems) or 'each window at its cascade place'}.")
        checks["Cascade: each window overlaps the next, the Close buttons stepping right and down by 28 JavaFX px"] = (
            len(ordered) == len(VIEWS) and chained and growing)
        checks["Cascade: the windows at the places of ArrangeRules.cascade (60 % size, offsets 28 .. 112)"] = (
            len(cascaded) == len(VIEWS) and not problems)

        choose(window, "Minimise all", log)
        hidden = wait_for_frames(window, lambda found: not found)
        welcome = WELCOME_TITLE in window_texts(window)
        log.append(f"Minimise all: view windows {[frame.title for frame in hidden] or 'none'}; welcome panel "
                   f"{'shown' if welcome else 'not shown'}.")
        checks["Minimise all: no view window visible and the welcome panel stays hidden"] = not hidden and not welcome

        choose(window, "Restore all", log)
        back = wait_for_frames(window, lambda found: len(found) == len(VIEWS))
        before = {frame.title: (frame.close_rect, frame.content_rect) for frame in cascaded}
        moved = [frame.title for frame in back if before.get(frame.title) != (frame.close_rect, frame.content_rect)]
        log.append(f"Restore all: {describe(back)}; not where they were: {moved or 'none'}.")
        checks["Restore all: all four visible again"] = sorted(frame.title for frame in back) == sorted(VIEWS)
        checks["Restore all: each at the place it had before"] = len(back) == len(VIEWS) and not moved

        choose(window, "Close all", log)
        closed = wait_until(lambda: not layout(window)[1] and WELCOME_TITLE in window_texts(window), STATE_TIMEOUT)
        log.append(f"Close all: view windows {[frame.title for frame in layout(window)[1]] or 'none'}; welcome "
                   f"panel {'shown' if WELCOME_TITLE in window_texts(window) else 'not shown'}.")
        checks["Close all: no view open and the welcome panel shows"] = bool(closed)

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
