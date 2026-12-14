"""HW-017..HW-018: Exiting the GUI while the PLX3N is connected.

Two scenarios, one report row each: RS232 exits from File > Exit and USB exits
from the window's X button. A fresh GUI is launched for each scenario and
connected from the toolbar. The exit must ask "Do you want to close application?"
(checked: title, question, OK and Cancel buttons); OK must end the GUI and
release the COM port. A port that is not selected or not present fails its row
with "<port> port not connected".
"""

import sys
import time
from pathlib import Path

import serial

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.connect_port import connect_device
from Frame_Work_PLX3N.helpers.scenario_runner import Row, Scenario, run_scenarios
from Frame_Work_PLX3N.helpers.ui_helpers import dialog_buttons, press_dialog_button, wait_for_dialog


DIALOG_TITLE = "Exit Confirmation"
QUESTION = "Do you want to close application?"
EXIT_WAYS = {"menu": "File > Exit", "x": "window X button"}

# (port, how the exit is started); each scenario owns the row HW-017 + its position.
SCENARIOS = (
    ("RS232", "menu"),
    ("USB", "x"),
)

EXPECTED = (
    "Power on the PLX3N, open the GUI and connect to the {port} port from the toolbar. Exit "
    "with the {way}. The 'Exit Confirmation' pop-up asks 'Do you want to close application?' "
    "with OK and Cancel buttons. After OK the GUI terminates, its window closes and the COM "
    "port is released."
)


def build():
    """Return ``(rows, scenarios)``: the two rows by id, and the two scenarios."""
    rows, scenarios = {}, []
    for number, (port, way) in enumerate(SCENARIOS):
        row = Row(
            f"HW-{17 + number:03d}",
            f"Exit GUI Test - {port} - {EXIT_WAYS[way]}",
            EXPECTED.format(port=port, way=EXIT_WAYS[way]),
        )
        rows[row.test_case_id] = row
        scenarios.append(
            Scenario(
                port,
                f"connect from the Toolbar, exit with the {EXIT_WAYS[way]}",
                [row],
                {"way": way},
            )
        )
    return rows, scenarios


def click_exit_menu(window):
    file_menu = window.child_window(title="File", control_type="MenuItem")
    file_menu.wait("visible enabled ready", timeout=10)
    file_menu.click_input()
    exit_item = window.child_window(title="Exit", control_type="MenuItem")
    exit_item.wait("visible enabled", timeout=5)
    exit_item.click_input()
    return "File > Exit clicked"


def click_window_x(window):
    """Click the title bar's Close (X) button; fall back to a close message."""
    top = window.rectangle().top
    for button in window.descendants(control_type="Button"):
        try:
            if (button.window_text() or "").strip().casefold() == "close" and button.rectangle().top <= top + 60:
                button.click_input()
                return "window X button clicked"
        except Exception:
            continue
    window.close()
    return "window X button not found; a window close message was sent instead"


def wait_for_exit(app, timeout=15):
    deadline = time.monotonic() + timeout
    while app.is_process_running():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.2)
    return True


def port_is_free(port_name, timeout=5):
    deadline = time.monotonic() + timeout
    while True:
        try:
            serial.Serial(port_name).close()
            return True
        except serial.SerialException:
            if time.monotonic() > deadline:
                return False
            time.sleep(0.5)


def run_scenario(window, controls, port, scenario_rows, way):
    (row,) = scenario_rows
    app = window.app
    checks.bring_to_front(window)
    initial_status = checks.get_field_text(controls, "device_status")

    connect_device(window, open_with="button", port_name=port)
    final_status, _ = checks.watch_connection(controls, initial_status)
    if final_status.casefold() != "all settings retrieved.":
        row.fail(
            "The device did not connect, so the exit could not be tested while connected.",
            f"Status after connecting from the toolbar: {final_status or 'empty'}",
        )
        return

    checks.bring_to_front(window)
    started = click_exit_menu(window) if way == "menu" else click_window_x(window)
    try:
        dialog, title, text = wait_for_dialog(app, window, DIALOG_TITLE)
    except TimeoutError as error:
        row.fail("No exit confirmation pop-up appeared.", f"{started}\n{error}")
        return

    buttons = dialog_buttons(dialog)
    ok_name = next((label for label in buttons if label.casefold() == "ok"), None)
    cancel_name = next((label for label in buttons if label.casefold() == "cancel"), None)
    popup_passed, popup_output = checks.report_checks(
        {
            f"pop-up title is '{DIALOG_TITLE}'": DIALOG_TITLE.casefold() in title.casefold(),
            f"pop-up asks '{QUESTION}'": QUESTION.casefold() in " ".join(text.split()).casefold(),
            "pop-up has an enabled OK button": ok_name is not None and buttons[ok_name],
            "pop-up has an enabled Cancel button": cancel_name is not None and buttons[cancel_name],
        },
        (f"{started}", f"pop-up title: {title!r}", f"pop-up text: {text!r}", f"pop-up buttons: {buttons}"),
    )
    if ok_name is None:
        row.fail("The exit pop-up has no OK button.", popup_output)
        return

    press_dialog_button(dialog, ok_name)
    closed = wait_for_exit(app)
    released = closed and port_is_free(port)
    close_passed, close_output = checks.report_checks(
        {
            "the GUI terminated within 15 s of OK": closed,
            f"{port} was released": released,
        },
        (),
    )
    row.finish(popup_passed and close_passed, f"{popup_output}\n{close_output}")


def main():
    rows, scenarios = build()
    return run_scenarios(rows, scenarios, run_scenario, fresh_gui=True)


if __name__ == "__main__":
    raise SystemExit(main())
