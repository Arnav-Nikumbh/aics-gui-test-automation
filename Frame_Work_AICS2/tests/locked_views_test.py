"""GEN-002: Views locked before connecting - with no device, only the three views that need no device open.

Steps: start AICS v2 with run-app.ps1 (no device and no simulator needed), wait for the start screen, read the
sidebar tooltips, then for each of the 22 views in sidebar order: click its sidebar button, read the view window,
close it with its "Close this view." button. Only one view window is open at a time.
Expected:
  - the 19 views that need a device are locked: each sidebar tooltip starts with the view title and ends with
    "Connect a supported device first."; a click opens a view window (its title between the sidebar and its "Close
    this view." button) within VIEW_OPEN_TIMEOUT that shows "<view> is not available" and "Connect a supported device
    first."; closing it removes that panel and shows "Welcome to INS Connect Suite" again within VIEW_CLOSE_TIMEOUT;
  - the 3 views that need no device are not locked: their tooltips do not contain that reason, and they open within
    NO_DEVICE_VIEW_OPEN_TIMEOUT (Logging & CSV Export: views.SLOW_VIEW_OPEN_TIMEOUT) with their normal content and no
    "<view> is not available" panel:
      Health Byte Decoder: "Product code" and the "Open" button;
      Logging & CSV Export: "RECORD LOG", "CONVERT LOG TO CSV", "Connect a device first", "Start Log" disabled;
      Firmware Update: "BEFORE YOU START", "Browse..." enabled, "Update" disabled;
    closing them shows the welcome panel again within VIEW_CLOSE_TIMEOUT;
  - no other window of the application appears at any point (no error dialog);
  - the status bar still shows "Disconnected" at the end.
Times run from the click until the test has read the content (or the welcome panel), so they include the UIA reads,
and a time over its limit fails even if the last read only finished late. While Logging & CSV Export is open every
read of the window takes seconds (likely GUI defect; the view itself shows in about 0.1 s): its content was read 5-6 s
after the click on the team PC (2026-12-10) and 40.5-41.2 s on the user's PC (2026-12-15), hence its own limit of
60 s; over views.SLOW_VIEW_NOTE_AFTER (15 s) the time is logged as an observation and named in the remarks, not
failed (user's decision, 2026-12-15).
Not checked: the greyed look of locked buttons (a colour); a "not available" window being rebuilt once a device
connects (GEN-010, which connects to the simulator); the other lock reasons (firmware update in progress, view not
supported by the product), which need a device.
Side effects: if the sidebar starts collapsed (AICS remembers it), the test expands it first and logs that. Each view
is opened and closed again. AICS is ended at the end by killing java.exe, so the exit question does not appear.
If a view window does not close, the remaining views are not tried (they would no longer open one at a time) and the
row fails. If AICS2_ROOT is not set, run-app.ps1 fails, or AICS is already open, the row fails with the reason.
"""

import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import (
    bring_to_front, find, help_text, is_shown, name_of, process_windows, shown_texts, snapshot, wait_until,
)
from Frame_Work_AICS2.helpers.view_catalog import NO_DEVICE_VIEWS, VIEW_TITLES
from Frame_Work_AICS2.helpers.views import SLOW_VIEW_NOTE_AFTER, SLOW_VIEW_OPEN_TIMEOUT

REASON = "Connect a supported device first."
LOGGING_VIEW = "Logging & CSV Export"
CLOSE_TOOLTIP = "Close this view."
WELCOME_TITLE = "Welcome to INS Connect Suite"
LOCKED_VIEWS = tuple(view for view in VIEW_TITLES if view not in NO_DEVICE_VIEWS)
NORMAL_CONTENT = {  # view -> (texts shown, {button: required enabled state, None = either})
    "Health Byte Decoder": (("Product code",), {"Open": None}),
    "Logging & CSV Export": (("RECORD LOG", "CONVERT LOG TO CSV", "Connect a device first"), {"Start Log": False}),
    "Firmware Update": (("BEFORE YOU START",), {"Browse...": True, "Update": False}),
}

VIEW_OPEN_TIMEOUT = 5  # s: from the sidebar click to a locked view's window showing its content
NO_DEVICE_VIEW_OPEN_TIMEOUT = 15  # s: the same for Health Byte Decoder and Firmware Update (0.4-0.5 s seen);
# Logging & CSV Export has views.SLOW_VIEW_OPEN_TIMEOUT (60 s)
VIEW_CLOSE_TIMEOUT = 5  # s: from "Close this view." to the welcome panel being shown again


@dataclass
class ViewResult:
    """What the test saw for one view."""

    view: str
    tooltip: str = ""
    note: str = ""  # why the view was not tried, if it was not
    opened_in: Optional[float] = None  # s until its content was read (may exceed the limit); None if never seen
    title_bar: list = field(default_factory=list)
    new_texts: list = field(default_factory=list)
    new_buttons: list = field(default_factory=list)
    problems: list = field(default_factory=list)
    closed_in: Optional[float] = None  # s until the welcome panel was read again (may exceed the limit); None if not

    @property
    def locked(self):
        return self.view not in NO_DEVICE_VIEWS

    @property
    def open_limit(self):
        if self.locked:
            return VIEW_OPEN_TIMEOUT
        return SLOW_VIEW_OPEN_TIMEOUT if self.view == LOGGING_VIEW else NO_DEVICE_VIEW_OPEN_TIMEOUT

    @property
    def opened(self):
        """A view window with this view's title showed its content within the view's limit."""
        return self.opened_in is not None and self.opened_in <= self.open_limit and self.view in self.title_bar

    @property
    def closed(self):
        """The welcome panel was back within VIEW_CLOSE_TIMEOUT after closing."""
        return self.closed_in is not None and self.closed_in <= VIEW_CLOSE_TIMEOUT

    def describe(self):
        kind = "locked" if self.locked else "needs no device"
        tooltip = self.tooltip.replace("\n", "\\n")
        if self.note:
            return f"{self.view} ({kind}): tooltip \"{tooltip}\"; {self.note}."
        opened = (f"no window showing its content within {self.open_limit} s" if self.opened_in is None else
                  f"content read {self.opened_in:.1f} s after the click"
                  + (f" (over the {self.open_limit} s limit)" if self.opened_in > self.open_limit else ""))
        closed = (f"welcome panel not back within {VIEW_CLOSE_TIMEOUT} s" if self.closed_in is None else
                  f"welcome panel back {self.closed_in:.1f} s after closing"
                  + (f" (over the {VIEW_CLOSE_TIMEOUT} s limit)" if self.closed_in > VIEW_CLOSE_TIMEOUT else ""))
        return (f"{self.view} ({kind}): tooltip \"{tooltip}\"; {opened}; title bar {self.title_bar}; new texts "
                f"{self.new_texts}; new buttons {self.new_buttons or 'none'}; problems {self.problems or 'none'}; "
                f"{closed}.")


def not_available(view):
    return f"{view} is not available"


def close_buttons_shown(window):
    return [button for button in window.descendants(control_type="Button")
            if help_text(button) == CLOSE_TOOLTIP and is_shown(button)]


def text_shown(window, text):
    return any(name_of(item) == text and is_shown(item) for item in window.descendants(control_type="Text"))


def ready_marker(view):
    """The text that shows the view window has its content: the "not available" title, or the first normal text."""
    return not_available(view) if view not in NO_DEVICE_VIEWS else NORMAL_CONTENT[view][0][0]


def open_view(window, sidebar_button, view, timeout):
    """Click a view's sidebar button and wait up to ``timeout`` s for its window and content; return the seconds until
    the content was read (more than ``timeout`` if the last read finished late), or None."""
    bring_to_front(window)
    start = time.monotonic()
    sidebar_button.invoke()
    if wait_until(lambda: close_buttons_shown(window) and text_shown(window, ready_marker(view)), timeout):
        return time.monotonic() - start
    return None


def close_view(window, view):
    """Press the one "Close this view." button and wait for the welcome panel; return the seconds until it was read
    (more than VIEW_CLOSE_TIMEOUT if the last read finished late), or None."""
    buttons = close_buttons_shown(window)
    if len(buttons) != 1:
        return None
    bring_to_front(window)
    start = time.monotonic()
    buttons[0].invoke()
    closed = wait_until(lambda: not close_buttons_shown(window) and not text_shown(window, not_available(view))
                        and text_shown(window, WELCOME_TITLE), VIEW_CLOSE_TIMEOUT)
    return time.monotonic() - start if closed else None


def title_bar_texts(seen):
    """Shown texts on the row of the one shown "Close this view." button, between the sidebar and that button (the
    view window's title). The sidebar's own labels share that row (a heading and a view name), so texts left of the
    sidebar's right edge are left out."""
    closes = find(seen, control_type="Button", help=CLOSE_TOOLTIP, shown_only=True)
    if len(closes) != 1:
        return []
    button = closes[0].control.rectangle()
    sidebar_right = max((item.control.rectangle().right for item in find(seen, control_type="Button", shown_only=True)
                         if item.name in VIEW_TITLES), default=0)
    texts = []
    for item in find(seen, control_type="Text", shown_only=True):
        rect = item.control.rectangle()
        if (item.name and button.top <= rect.mid_point().y <= button.bottom
                and sidebar_right <= rect.left and rect.right <= button.left):
            texts.append(item.name)
    return texts


def content_problems(seen, view):
    """What is wrong with the content of an open view window ([] if nothing)."""
    texts = shown_texts(seen)
    if view not in NO_DEVICE_VIEWS:
        return [f"\"{text}\" not shown" for text in (not_available(view), REASON) if text not in texts]
    expected_texts, expected_buttons = NORMAL_CONTENT[view]
    problems = [f"\"{text}\" not shown" for text in expected_texts if text not in texts]
    for name, enabled in expected_buttons.items():
        found = find(seen, control_type="Button", name=name, shown_only=True)
        if len(found) != 1:
            problems.append(f"{len(found)} shown \"{name}\" buttons")
        elif enabled is not None and found[0].enabled != enabled:
            problems.append(f"\"{name}\" is {'enabled' if found[0].enabled else 'disabled'}")
    if not_available(view) in texts:
        problems.append(f"\"{not_available(view)}\" shown")
    return problems


def content_description(view):
    """The expected normal content of a view that needs no device, for the check name."""
    expected_texts, expected_buttons = NORMAL_CONTENT[view]
    parts = [f"\"{text}\"" for text in expected_texts]
    for name, enabled in expected_buttons.items():
        parts.append(f"\"{name}\"" + {None: "", True: " enabled", False: " disabled"}[enabled])
    return ", ".join(parts)


def note_other_windows(running, when, windows_seen):
    """Add to ``windows_seen`` the other shown windows of the application (title and first texts), if any."""
    found = [f"\"{other.window_text()}\" showing {shown_texts(snapshot(other))[:5]}"
             for other in process_windows(running.process_id) if other.handle != running.window.handle]
    if found:
        windows_seen.append(f"{when}: " + ", ".join(found))


def try_views(running, start_seen, windows_seen):
    """Open and close each view in sidebar order, one at a time; return {view: ViewResult}."""
    window = running.window
    start_texts = set(shown_texts(start_seen))
    start_buttons = {(item.name, item.help) for item in find(start_seen, control_type="Button", shown_only=True)}
    results = {}
    stopped_after = None
    for view in VIEW_TITLES:
        buttons = find(start_seen, control_type="Button", name=view, shown_only=True)
        result = results[view] = ViewResult(view, buttons[0].help if len(buttons) == 1 else "")
        if stopped_after:
            result.note = f"not tried: the {stopped_after} window did not close"
            continue
        if len(buttons) != 1:
            result.note = f"not tried: {len(buttons)} shown sidebar buttons named \"{view}\""
            continue

        result.opened_in = open_view(window, buttons[0].control, view, result.open_limit)
        seen = snapshot(window)
        result.title_bar = title_bar_texts(seen)
        result.new_texts = [text for text in shown_texts(seen) if text not in start_texts]
        result.new_buttons = [item.describe() for item in find(seen, control_type="Button", shown_only=True)
                              if (item.name, item.help) not in start_buttons]
        result.problems = content_problems(seen, view)
        note_other_windows(running, f"with {view} open", windows_seen)

        if find(seen, control_type="Button", help=CLOSE_TOOLTIP, shown_only=True):
            result.closed_in = close_view(window, view)
            if result.closed_in is None:
                stopped_after = view
    return results


def main():
    row = Row(
        "GEN-002",
        "Views locked before connecting",
        f"With no device connected, the {len(LOCKED_VIEWS)} views that need a device are locked: each sidebar "
        f"tooltip ends with \"{REASON}\", and a click opens a window \"<view> is not available\" with that reason, "
        f"which closes back to the welcome panel. Health Byte Decoder and Firmware Update open within "
        f"{NO_DEVICE_VIEW_OPEN_TIMEOUT} s, Logging & CSV Export within {SLOW_VIEW_OPEN_TIMEOUT} s, with their normal "
        "content. No other window appears, and the status bar still shows \"Disconnected\".",
    )
    running, log, fatal_error = None, [], None
    try:
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
        else:
            window = running.window
            log.append(f"Window \"{window.window_text()}\" ready {running.start_seconds:.1f} s after launch "
                       f"(run-app.ps1 output: {running.output_path.name}).")
            wait_for_start_screen(window, log)

            start_seen = snapshot(window)
            windows_seen = []
            note_other_windows(running, "at the start", windows_seen)
            open_at_start = find(start_seen, control_type="Button", help=CLOSE_TOOLTIP, shown_only=True)
            if open_at_start:
                log.append(f"{len(open_at_start)} view windows were already open at the start.")

            results = try_views(running, start_seen, windows_seen)
            end_texts = shown_texts(snapshot(window))
            note_other_windows(running, "at the end", windows_seen)

            locked = [results[view] for view in LOCKED_VIEWS]
            free = [results[view] for view in NO_DEVICE_VIEWS]
            bad_locked_tooltips = [result.view for result in locked
                                   if not (result.tooltip.startswith(result.view) and result.tooltip.endswith(REASON))]
            bad_free_tooltips = [result.view for result in free if not result.tooltip or REASON in result.tooltip]
            not_opened = [result.view for result in locked if not result.opened]
            no_reason = [result.view for result in locked if result.note or result.problems]
            not_closed = [result.view for result in locked if not result.closed]
            free_not_closed = [result.view for result in free if not result.closed]

            details = [
                f"Locked views with a wrong tooltip: {bad_locked_tooltips or 'none'}; views needing no device with "
                f"no tooltip or the reason in it: {bad_free_tooltips or 'none'}.",
                f"Locked views with no window with their title within {VIEW_OPEN_TIMEOUT} s: {not_opened or 'none'}; "
                "without the reason shown: "
                f"{no_reason or 'none'}; not closed back to the welcome panel: {not_closed or 'none'}.",
                f"Views needing no device not closed back to the welcome panel: {free_not_closed or 'none'}.",
                f"Other windows of the application: {'; '.join(windows_seen) or 'none'}.",
                f"Shown texts at the end: {end_texts}.",
            ] + [results[view].describe() for view in VIEW_TITLES]
            checks = {
                f"The {len(locked)} locked views' sidebar tooltips start with the view title and end with "
                f"\"{REASON}\"": not bad_locked_tooltips,
                f"The sidebar tooltips of {', '.join(NO_DEVICE_VIEWS)} do not contain \"{REASON}\"":
                    not bad_free_tooltips,
                f"Each locked view opens a view window with its title within {VIEW_OPEN_TIMEOUT} s": not not_opened,
                f"Each locked view's window shows \"<view> is not available\" and \"{REASON}\"": not no_reason,
                f"Closing each locked view shows \"{WELCOME_TITLE}\" again within {VIEW_CLOSE_TIMEOUT} s":
                    not not_closed,
            }
            for result in free:
                checks[f"{result.view} opens within {result.open_limit} s with "
                       f"{content_description(result.view)} and no \"not available\" panel"] = (
                    result.opened and not result.note and not result.problems)
            checks.update({
                f"Closing each of {', '.join(NO_DEVICE_VIEWS)} shows \"{WELCOME_TITLE}\" again within "
                f"{VIEW_CLOSE_TIMEOUT} s": not free_not_closed,
                "No other window of the application appeared (no error dialog)": not windows_seen,
                "Status bar still shows \"Disconnected\" at the end": "Disconnected" in end_texts,
            })
            logging_read = results[LOGGING_VIEW].opened_in
            observation = None
            if logging_read is not None and logging_read > SLOW_VIEW_NOTE_AFTER:
                observation = (f"{LOGGING_VIEW}'s content was read {logging_read:.1f} s after the click (over "
                               f"{SLOW_VIEW_NOTE_AFTER} s; 5-6 s on the team PC): the slow UIA reads while this view "
                               "is open, likely AICS defect")
                log.append(f"Observation (not failed): {observation}.")
            passed, text = report_checks(checks, details)
            log.append(text)
            row.finish(passed, "\n\n".join(log))
            if observation:
                row.remarks += f" Observation: {observation}."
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
