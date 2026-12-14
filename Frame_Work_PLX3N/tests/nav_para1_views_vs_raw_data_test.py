"""HW-043..HW-048: Each view that shows NAV_PARA1 shows the values of 5 consecutive Raw Data View frames - one GUI, 1 Hz.

One GUI is connected to the RS232 port. Setup (not a row): from its Configuration View > Output settings it selects
Output Type Binary for RS232, NAV_PARA1 at 1 Hz and every other RS232 packet OFF, Save; the values before the change
are written to the output of HW-043. UART is not touched and nothing is restored, so the unit ends with only
NAV_PARA1 at 1 Hz on RS232. All of it in the same GUI session (connect, save, test): the Raw Data Packet View is
opened, dragged to the right edge of the GUI window and stays open. Then the views are checked one by one, one row each: Velocity (HW-043), Heading, Cockpit, Altitude, Position and
Maps Position View (HW-048). The view is opened, its fields are found by help text, and for FRAMES consecutive new
frames the Raw Data View lists (about 5 s) the frame is decoded and the fields of the view are read until each shows
that frame's value (to the last digit the view shows), for at most VIEW_TIMEOUT s. Then the view is closed and the
next one is opened.
Which fields carry NAV_PARA1 data (roll, pitch, heading, VN, VE, VD, latitude, longitude, altitude) follows from the
packet and the GUI's view definitions; the other fields of a view are not read.
Each row checks:
- every field of the view was found by its help text;
- the Raw Data View listed FRAMES new frames, each a whole NAV_PARA1 frame with a valid CRC;
- the frames' own time stamps are 1 s +/- PERIOD_TOLERANCE s apart, so the FRAMES frames are consecutive (none lost);
- every frame was held against the view (none arrived together with a newer one, so that only the newest could be read);
- every field showed the value of every one of the FRAMES frames within VIEW_TIMEOUT s;
- the GUI is still connected (Disconnect button enabled, status LED green) and no dialog is open.
A view whose value does not change from one frame to the next is not an error: it shows the same value again.
The views that do not show NAV_PARA1 data are not read.
If the setup fails every row fails with "Setup failed: <reason>"; if one view cannot be read its row fails with
"Sampling failed: <reason>" and the next view is tried. A missing or unselected RS232 port fails every row with
"RS232 port not connected."
"""

import sys
import time
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import config_view, nav_para1, packet_log, raw_data, settings_save, view_checks
from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.nav_para1_views import (
    Field, View, decimals, decode_line, find_fields, open_view, raw_lines, read_fields, wait_for_nav_para1,
)
from Frame_Work_PLX3N.helpers.packet_views import connect, start_gui
from Frame_Work_PLX3N.helpers.scenario_runner import (
    Row, ensure_ports_selected, resolve_ports, summarize, write_rows,
)
from Frame_Work_PLX3N.helpers.two_gui_raw_view import OUTPUT_TAB, RAW_DATA_VIEW, SAVE_BUTTON, SAVED_STATUS
from Frame_Work_PLX3N.helpers.ui_helpers import dialogs, help_text, visible_frame


RATE = "1"
RATE_HZ = int(RATE)
FRAMES = 5  # consecutive frames compared for each view
SETTLE_TIMEOUT = 15  # seconds for the Raw Data View to list a NAV_PARA1 frame after the Save
SAMPLE_GRACE = 10  # seconds beyond FRAMES / RATE_HZ for the frames to arrive
RAW_POLL = 0.1  # seconds between two readings of the Raw Data View
VIEW_TIMEOUT = 0.8  # seconds a view has to show a frame (the next frame is 1 / RATE_HZ s behind it)
VIEW_POLL = 0.05
PERIOD_TOLERANCE = 0.01  # seconds a step between two time stamps may differ from 1 / RATE_HZ
LAYOUT_GAP = 10  # pixels between the Raw Data View and the right edge of the GUI window
DEFAULT_DECIMALS = 6  # decimals of the expected value when the field shows no number
SHOWN = 5  # items listed in the output before "... and n more"

# The views that show NAV_PARA1 data, with the fields that carry it (fx:id of the TextField), one row each.
VIEWS = (
    View("Velocity View", "velocityViewButton", "velocityWindow", (
        Field("VNData", "VN", ("vn",)),
        Field("VEData", "VE", ("ve",)),
        Field("VDData", "VD", ("vd",)),
    )),
    View("Heading View", "headingViewButton", "headingWindow", (
        Field("headingData", "heading", ("heading", "yaw"), 360),
    )),
    View("Cockpit View", "cockpitViewButton", "cockpitWindow", (
        Field("rollData", "roll", ("roll",), 360),
        Field("pitchData", "pitch", ("pitch",), 360),
        Field("headingData", "heading", ("heading", "yaw"), 360),
    )),
    View("Altitude View", "altitudeViewButton", "altitudeWindow", (
        Field("altitudeTextView", "altitude", ("altitude",)),
    )),
    View("Position View", "chartViewButton", "chartWindow", (
        Field("xValues1", "latitude", ("latitude",)),
        Field("yValues1", "longitude", ("longitude",)),
        Field("altitudeValues1", "altitude", ("altitude",)),
    )),
    View("Maps Position View", "positionViewButton", "positionWindow", (
        Field("xValues", "latitude", ("latitude",)),
        Field("yValues", "longitude", ("longitude",)),
        Field("altitudeValues", "altitude", ("altitude",)),
    )),
)  # fmt: skip


def build():
    return {
        f"HW-{43 + number:03d}": Row(
            f"HW-{43 + number:03d}",
            f"NAV_PARA1 at {RATE_HZ} Hz: the {view.name} shows the values of {FRAMES} consecutive Raw Data View frames on RS232",
            f"With only NAV_PARA1 at {RATE_HZ} Hz on RS232, the Raw Data View lists {FRAMES} NAV_PARA1 frames {1 / RATE_HZ:.0f} s "
            f"apart and the {view.name} shows, within {VIEW_TIMEOUT} s of each frame, the values that frame carries.",
        )
        for number, view in enumerate(VIEWS)
    }


# --- Setup ------------------------------------------------------------------------------------
def rate_boxes():
    """Every RS232 binary packet's rate box: NAV_PARA1 at 1 Hz, the rest OFF."""
    return {
        f"rs232{box}Cb": RATE if packet == "NAV_PARA1" else packet_log.RATE_OFF
        for packet, box in packet_log.BOXES.items()
    }


def setup(gui, port, log):
    """Connect, save Binary with only NAV_PARA1 at 1 Hz on RS232, open the Raw Data View at the right; returns its text field."""
    connect(gui, port, log)
    checks.bring_to_front(gui.window)
    steps = [{"rs232OpTypeCb": "Binary"}, rate_boxes()]
    if not settings_save.save_tab(gui, OUTPUT_TAB, steps, SAVE_BUTTON, SAVED_STATUS, packet_log.OUTPUT_BEFORE_BOXES, log):
        raise packet_log.RowFailure("The Output settings were not saved.")
    log.append(f"Output settings saved: RS232 Binary, NAV_PARA1 {RATE} Hz, every other RS232 packet {packet_log.RATE_OFF}.")
    checks.bring_to_front(gui.window)
    pane = open_view(gui.window, *RAW_DATA_VIEW)
    raw = config_view.find_controls(pane, (raw_data.RAW_TEXT_HELP_TEXT,), "Edit")[raw_data.RAW_TEXT_HELP_TEXT]
    size = view_checks.settled_rectangle(pane)
    left = visible_frame(gui.window)[2] - LAYOUT_GAP - size.width()
    moved = view_checks.move_view_to(pane, left, size.top)
    log.append(f"Raw Data View moved to the right: from ({size.left}, {size.top}) to ({moved.left}, {moved.top}).")
    wait_for_nav_para1(raw, log, SETTLE_TIMEOUT)
    return raw


# --- One view ---------------------------------------------------------------------------------
def close_view(gui, view):
    """Close the view with its title pane's Close button; one that is already closed is left."""
    try:
        checks.bring_to_front(gui.window)
        pane = next((item for item in view_checks.title_panes(gui.window) if help_text(item) == view.pane_help_text), None)
        if pane is not None:
            view_checks.close_view_pane(gui.window, pane, view.pane_help_text)
    except Exception as error:
        print(f"[WARN] Could not close the {view.name}: {type(error).__name__}: {error}", flush=True)


def sample(raw, fields):
    """Until FRAMES new frames are listed: read each one's fields. Returns ``(frames, skipped)``.

    ``frames`` has one dict per frame the Raw Data View listed (``line``, ``values``, ``problem``, and ``shown`` as
    ``read_fields`` gives it, None if the frame was not read); ``skipped`` counts frames that were listed together with
    a newer one, so only the newest of them could be read.
    """
    stream = raw_data.Stream(raw_lines(raw))
    frames, skipped = [], 0
    began = time.monotonic()
    deadline = began + FRAMES / RATE_HZ + SAMPLE_GRACE
    while len(frames) < FRAMES and time.monotonic() < deadline:
        known = len(stream.entries)
        stream.update(raw_lines(raw), time.monotonic() - began)
        new = stream.entries[known:]
        if not new:
            time.sleep(RAW_POLL)
            continue
        decoded = [decode_line(line) for line, _ in new]
        skipped += len(new) - 1
        for (line, _), (values, problem) in zip(new, decoded):
            frames.append({"line": line, "values": values, "problem": problem, "shown": None})
        newest = frames[-1]
        if newest["values"] is not None:
            newest["shown"] = read_fields(fields, newest["values"], VIEW_TIMEOUT, VIEW_POLL)
    return frames[:FRAMES], skipped


# --- Checks -----------------------------------------------------------------------------------
def checks_of(view, found, missing, frames, skipped):
    """``(checks, details)`` of the frames listed while the view was open and what its fields showed."""
    problems = [f"  frame {k}: {frame['line'][:40]}...: {frame['problem']}" for k, frame in enumerate(frames, start=1) if frame["problem"]]
    times = [nav_para1.frame_key(frame["values"]) / 1e6 for frame in frames if frame["values"] is not None]
    smallest, largest, bad = nav_para1.period_problems(times, 1 / RATE_HZ, PERIOD_TOLERANCE)
    unread = [k for k, frame in enumerate(frames, start=1) if frame["values"] is not None and frame["shown"] is None]
    named = {
        f"every field of the {view.name} was found by its help text": not missing,
        f"the Raw Data View listed {FRAMES} new frames in {FRAMES / RATE_HZ + SAMPLE_GRACE:.0f} s ({len(frames)} listed)": len(frames) == FRAMES,
        "the Raw Data View lists only whole NAV_PARA1 frames with a valid CRC": bool(frames) and not problems,
        f"the frames' time stamps are {1 / RATE_HZ:.0f} s apart +/- {PERIOD_TOLERANCE} s (consecutive, no frame lost)": len(times) > 1 and not bad,
        f"every frame was held against the view, none arrived together with a newer one ({skipped} skipped)": not unread,
    }
    details = [f"{len(frames)} new frames listed" + (f"; time stamp steps {smallest:.3f} .. {largest:.3f} s" if times[1:] else "")]
    if missing:
        details.append(f"Fields not found: {missing}")
    if problems:
        details += ["Lines that are not NAV_PARA1 frames:"] + problems[:SHOWN]
    if bad:
        details.append(f"Steps that are not {1 / RATE_HZ:.0f} s: " + ", ".join(f"step {number}: {step:.3f} s" for number, step in bad[:SHOWN]))
    if unread:
        details.append(f"Frames that were not read against the view: {unread}")
    for index, (field, _) in enumerate(found):
        name = f"{view.name} {field.name} ({field.help_text})"
        results = [(k, frame, frame["shown"][index]) for k, frame in enumerate(frames, start=1) if frame["shown"] is not None]
        wrong = [(k, frame, text) for k, frame, (text, seconds) in results if seconds is None]
        named[f"{name} shows the value of every one of the {FRAMES} frames within {VIEW_TIMEOUT} s"] = len(results) == FRAMES and not wrong
        for k, frame, (text, seconds) in results:
            places = decimals(text)  # the expected value is printed with the decimals the GUI shows
            expected = [f"{frame['values'][key]:.{DEFAULT_DECIMALS if places is None else places}f}" for key in field.keys]
            details.append(
                f"  {name}, frame {k}: expected {expected}, shown '{text}'"
                + (f" after {seconds:.2f} s" if seconds is not None else " - NOT shown within the time")
            )
    return named, details


def run_view(row, view, gui, raw, log):
    """Open the view, compare FRAMES consecutive frames with its fields, close it, and finish the row."""
    view_log = list(log)
    try:
        checks.bring_to_front(gui.window)
        pane = open_view(gui.window, view.toolbar_help_text, view.pane_help_text)
        controls = find_fields(pane, [item.help_text for item in view.fields])
        found = [(item, controls[item.help_text]) for item in view.fields if item.help_text in controls]
        missing = [item.help_text for item in view.fields if item.help_text not in controls]
        view_log.append(f"{view.name} opened; {len(found)} of {len(view.fields)} fields found" + (f", missing {missing}" if missing else "") + ".")
        frames, skipped = sample(raw, found)
        view_log.append(f"{len(frames)} new frames of the Raw Data View read against the {view.name}.")
    finally:
        close_view(gui, view)
    named, details = checks_of(view, found, missing, frames, skipped)
    connected, state = packet_log.connection_state(gui)
    open_dialogs = [(window.window_text() or "").strip() for window in dialogs(gui.app, gui.window)]
    named["the GUI is still connected"] = connected
    named["no dialog is open"] = not open_dialogs
    details.append(f"{state}; dialogs: {open_dialogs or 'none'}")
    packet_log.finish(row, view_log, named, details)


def main():
    rows = build()
    if not ensure_ports_selected():
        return 1
    gui, log, fatal_error = None, [], None
    try:
        port, problem = resolve_ports()["RS232"]
        if problem is not None:
            print(f"[FAIL] {problem}", flush=True)
            packet_log.fail_all(rows.values(), "RS232 port not connected.", problem)
        else:
            gui = start_gui()
            try:
                raw = setup(gui, port, log)
            except Exception as error:
                packet_log.fail_all(rows.values(), f"Setup failed: {packet_log.reason(error)}", "\n\n".join(log + [packet_log.reason(error)]))
            else:
                jobs = [(row, view.name, lambda row=row, view=view: run_view(row, view, gui, raw, log)) for row, view in zip(rows.values(), VIEWS)]
                for row, name, job in jobs:
                    try:
                        job()
                    except Exception as error:
                        print(f"[ERROR] {name}: {type(error).__name__}: {error}", flush=True)
                        row.fail(f"Sampling failed: {packet_log.reason(error)}", "\n\n".join(log + [f"{type(error).__name__}: {error}"]))
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        packet_log.fail_all([row for row in rows.values() if not row.done], "Test did not complete.", "\n\n".join(log + [fatal_error]))
    finally:
        try:
            write_rows(rows, fatal_error)
        finally:
            if gui is not None:
                gui.close()
    return summarize(rows)


if __name__ == "__main__":
    raise SystemExit(main())
