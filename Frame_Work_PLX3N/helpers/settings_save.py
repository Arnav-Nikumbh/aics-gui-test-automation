"""Save one tab of a GUI's Configuration View (Output settings, Platform settings).

``save_tab`` logs the values the tab's drop-downs had before, makes the choices step by step,
presses Save and checks the status bar. Nothing is restored afterwards.
"""

import time

from Frame_Work_PLX3N.helpers import config_view, dialogs, view_checks
from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.two_gui_raw_view import CONFIG_VIEW, SAVE_TIMEOUT
from Frame_Work_PLX3N.helpers.ui_helpers import help_text


INVALID_TITLES = ("Invalid settings",)  # the GUI refuses a save with this dialog (e.g. a duplicate priority)
INVALID_TIMEOUT = 1  # seconds to wait for it after Save
BUSY_TIMEOUT = 3  # seconds to see the Save button go busy; the save thread disables it
STATUS_TIMEOUT = 5  # seconds for the status bar to show the "done" text after the button is enabled again


def shown_before(pane, boxes):
    """``{box: shown text}`` for the drop-downs in ``boxes`` ("not found" for one that is not in the pane)."""
    combos = {}
    for control in pane.descendants(control_type="ComboBox"):
        text = help_text(control)
        if text in boxes and text not in combos:
            combos[text] = control
    return {
        box: (config_view.displayed_text(combos[box]) or "empty") if box in combos else "not found"
        for box in boxes
    }


def _wait_busy(button, timeout):
    deadline = time.monotonic() + timeout
    while button.is_enabled():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


def save_tab(gui, tab, steps, save_button, saved_status, before_boxes, log):
    """Open the Configuration View's ``tab``, choose the options of each of ``steps`` and Save.

    ``steps`` is a list of ``{help text: option}``, applied in order (a later step may need the
    drop-downs an earlier one enabled). The values of ``before_boxes`` before the change and the
    choices are appended to ``log``. Returns True once the status bar shows ``saved_status``;
    False if the GUI refused the save with an "Invalid settings" dialog or the status never came.
    """
    pane = view_checks.open_view(gui.window, *CONFIG_VIEW)
    try:
        config_view.select_tab(pane, tab)
        log.append(f"{tab} before the change: {shown_before(pane, before_boxes)}")
        chosen = {}
        for selections in steps:
            config_view.wait_controls_enabled(pane, list(selections))
            config_view.choose_many(pane, selections)
            chosen.update(selections)
        log.append(f"{tab} chosen: {chosen}")

        button = config_view.find_controls(pane, (save_button,), "Button")[save_button]
        config_view.bring_to_front(button)
        button.click_input()
        invalid = dialogs.dismiss_dialog(gui.app, gui.window, INVALID_TITLES, INVALID_TIMEOUT)
        if invalid is not None:
            log.append(f"{tab} Save was refused: '{invalid[0]}' - {invalid[1]}")
            return False
        busy = _wait_busy(button, BUSY_TIMEOUT)
        config_view.wait_enabled(pane, save_button, SAVE_TIMEOUT)
        saved = checks.wait_for_status(gui.controls, saved_status, STATUS_TIMEOUT)
        log.append(
            f"{tab} Save: button {'went busy' if busy else 'was never seen busy'}; status bar "
            f"'{checks.get_field_text(gui.controls, 'device_status') or 'empty'}' "
            f"({'as expected' if saved else 'expected ' + repr(saved_status)})."
        )
        return saved
    finally:
        try:
            view_checks.close_view_pane(gui.window, pane, CONFIG_VIEW[1])
        except Exception as error:
            print(f"[WARN] Could not close the Configuration View: {type(error).__name__}: {error}", flush=True)
