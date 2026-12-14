"""HW-019..HW-021: The PLX3N's views are available and open.

Two GUIs run side by side: the left one is connected to the RS232 port, the right
one to the USB port, both from the toolbar.
Every view in VIEWS is opened in both GUIs from the toolbar (HW-019) and from
View > Show windows (HW-020). Each must open its title pane (checked by help text)
in both GUIs; the view is then closed by clicking the same toolbar button / choosing
the same View > Show windows entry again. The Firmware Update View only closes through
its title pane's Close button, so that one is closed with it.
HW-021 checks in the USB GUI that every view in VIEWS has an enabled toolbar button
and an enabled View > Show windows entry; nothing is opened.
Every row also fails if a toolbar or menu shows anything beyond VIEWS (the Connect
and Disconnect toolbar buttons and the toolbar's Overflow button are ignored).
A port that is not selected or not present fails all rows with "<port> port not connected".
"""

import sys
import time
from pathlib import Path

from pywinauto import mouse

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import view_checks
from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.dual_gui import close_guis, launch_two_guis
from Frame_Work_PLX3N.helpers.scenario_runner import (
    Row,
    ensure_ports_selected,
    resolve_ports,
    summarize,
    write_rows,
)
from Frame_Work_PLX3N.helpers.two_gui_raw_view import connect_guis
from Frame_Work_PLX3N.helpers.ui_helpers import help_text


# (view name in View > Show windows, title pane help text, toolbar button help text).
# Delete a line to leave that view out of the test.
VIEWS = (
    ("Raw Data Packet View", "rawDataWindow", "messageViewButton"),
    ("Velocity View", "velocityWindow", "velocityViewButton"),
    ("Heading View", "headingWindow", "headingViewButton"),
    ("Cockpit View", "cockpitWindow", "cockpitViewButton"),
    ("Altitude View", "altitudeWindow", "altitudeViewButton"),
    ("Position View", "chartWindow", "chartViewButton"),
    ("Maps Position View", "positionWindow", "positionViewButton"),
    ("GNSS View", "GPSWindow", "GPSViewButton"),
    ("ECEF Position and Quaternion View", "dataWindow", "dataViewButton"),
    ("IMU View", "imuWindow", "imuViewButton"),
    ("Diagnostic View", "diagnosticsWindow", "diagnosticsViewButton"),
    ("Product Info View", "productInfoWindow", "productInfoViewButton"),
    ("Magnetic Calibration View", "calibWindow", "magCalibViewButton"),
    ("INS URFR View", "UFRFWindow", "ufrfViewButton"),
    ("Configuration View", "configWindow", "configViewButton"),
    ("Distance Calculator View", "distanceWindow", "distanceCalB"),
    ("External Aiding Simulator View", "dataSimWin", "dataSimViewCb"),
    ("Firmware Update View", "firmwareWindow", "firmwareUpdateButton"),
    ("Pure Inertial Output View", "pureInsWindow", "pureInsButton"),
    ("External Magnetometer URFR View", "UFRFExtMagWindow", "ufrfExtMagViewButton"),
    #("Harmonization View", "harmonizationWindow", "harmonizationViewButton"), #>1.1
)
FIRMWARE_VIEW = "Firmware Update View"
# Toolbar buttons that are not views; they are ignored by the "only the listed views" check.
CONNECTION_BUTTONS = ("connectToggleButton", "disconnectToggleButton")
# The toolbar shows this button when it is too narrow for all its buttons (GUI on half the screen).
OVERFLOW_BUTTON_NAMES = ("Overflow button",)

TOOLBAR_OPEN_EXPECTED = (
    "Open two GUIs side by side. Power on the PLX3N, connect it to the PC, connect the left GUI "
    "to the RS232 port and the right GUI to the USB port from the toolbar. Each toolbar has only "
    "the {count} listed view buttons (besides Connect and Disconnect). Click each of them one by "
    "one in both GUIs. Each view opens its title pane (right help text) in both GUIs and is "
    "closed again by clicking the same toolbar button."
)
MENU_OPEN_EXPECTED = (
    "Open two GUIs side by side. Power on the PLX3N, connect it to the PC, connect the left GUI "
    "to the RS232 port and the right GUI to the USB port from the toolbar. In both GUIs View > "
    "Show windows has only the {count} listed views. Choose each of them one by one in both "
    "GUIs. Each view opens its title pane (right help text) in both GUIs and is closed again "
    "by choosing the same View > Show windows entry."
)
AVAILABLE_EXPECTED = (
    "Open two GUIs side by side. Power on the PLX3N, connect it to the PC, connect the left GUI "
    "to the RS232 port and the right GUI to the USB port from the toolbar. In the USB GUI all "
    "{count} listed views have an enabled button in the toolbar and an enabled entry in View > "
    "Show windows, and no other view button or entry is present."
)


def build():
    """Return the three rows by id."""
    count = len(VIEWS)
    rows = (
        Row("HW-019", "Views Open Test - RS232 and USB - Toolbar", TOOLBAR_OPEN_EXPECTED.format(count=count)),
        Row("HW-020", "Views Open Test - RS232 and USB - View menu", MENU_OPEN_EXPECTED.format(count=count)),
        Row(
            "HW-021",
            "Views Availability Test - USB - Toolbar and View menu",
            AVAILABLE_EXPECTED.format(count=count),
        ),
    )
    return {row.test_case_id: row for row in rows}


def only_listed(kind, unexpected):
    """Return ``(errors, output)`` for "nothing beyond VIEWS is present"."""
    if not unexpected:
        return [], [f"PASS: no {kind} other than the listed views is present."]
    errors = [f"unexpected {kind} {item!r} is present (not in VIEWS)." for item in unexpected]
    return errors, [f"FAIL: {error}" for error in errors]


def unexpected_toolbar_buttons(window):
    expected = {toolbar_help_text for _, _, toolbar_help_text in VIEWS} | set(CONNECTION_BUTTONS)
    labels = view_checks.visible_toolbar_button_labels(window, ignored_names=OVERFLOW_BUTTON_NAMES)
    return [label for label in labels if label not in expected]


def unexpected_menu_views(entries):
    return [name for name in entries if name not in {view_name for view_name, _, _ in VIEWS}]


def toolbar_trigger(window):
    """Return a function that clicks a view's toolbar button (opens the view, or closes it again)."""
    buttons = view_checks.toolbar_buttons(window)

    def trigger(name, toolbar_help_text):
        button = buttons.get(toolbar_help_text)
        if button is None:
            raise LookupError(f"no visible toolbar button (HelpText {toolbar_help_text!r})")
        if not button.is_enabled():
            raise RuntimeError("the toolbar button is disabled")
        checks.bring_to_front(window)
        button.click_input()

    return trigger


class MenuTrigger:
    """Chooses a view in View > Show windows (opens the view, or closes it again).

    The entries are read once when it is created; the menu is reopened for every choice.
    """

    def __init__(self, window):
        self.window = window
        checks.bring_to_front(window)
        self.view_menu, self.center, self.entries = view_checks.open_show_windows(window)
        self.close()

    def __call__(self, name, toolbar_help_text):
        entry = self.entries.get(name)
        if entry is None:
            raise LookupError("no entry in View > Show windows")
        if not entry["enabled"]:
            raise RuntimeError("the View > Show windows entry is disabled")
        checks.bring_to_front(self.window)
        self.view_menu.click_input()
        mouse.move(coords=self.center)
        time.sleep(0.3)
        mouse.click(button="left", coords=entry["center"])

    def close(self):
        try:
            self.window.type_keys("{ESC}")
        except Exception:
            pass


def close_leftover(window, pane_help_text):
    """Close a view that did not close by itself with its title pane's Close button."""
    pane = next((item for item in view_checks.title_panes(window) if help_text(item) == pane_help_text), None)
    if pane is not None:
        view_checks.close_view_pane(window, pane, pane_help_text)


def open_all(targets, kind):
    """Open every view in VIEWS in every GUI with its trigger, then close it with the same trigger.

    ``targets`` is a list of ``(gui, label, trigger)``. A view is opened in each GUI one
    after the other, so it is open in all of them together, and then closed in each.
    Returns ``(errors, output_lines)``.
    """
    errors, output = [], []

    def fail(message):
        errors.append(message)
        output.append(f"FAIL: {message}")

    for name, pane_help_text, toolbar_help_text in VIEWS:
        opened = []
        for gui, label, trigger in targets:
            where = f"{kind} {label} '{name}'"
            try:
                before = view_checks.open_pane_help_texts(gui.window)
                trigger(name, toolbar_help_text)
                _pane, shown = view_checks.wait_for_new_view(gui.window, before)
                if shown == pane_help_text:
                    output.append(f"PASS: {where} opened title pane '{shown}'.")
                else:
                    fail(f"{where}: title pane '{shown}' opened, expected '{pane_help_text}'.")
                if name == FIRMWARE_VIEW:
                    output.append(f"{where}: " + view_checks.dismiss_firmware_popup(gui.app, gui.window))
                opened.append((gui, where, trigger, shown))
            except Exception as error:
                fail(f"{where}: {type(error).__name__}: {error}")

        for gui, where, trigger, shown in opened:
            try:
                if name == FIRMWARE_VIEW:
                    # This view only closes through its title pane's Close button.
                    close_leftover(gui.window, shown)
                    output.append(f"PASS: {where} closed with its Close button.")
                    continue
                trigger(name, toolbar_help_text)
                if view_checks.wait_for_view_closed(gui.window, shown):
                    output.append(f"PASS: {where} closed again by the same {kind} click.")
                else:
                    fail(f"{where}: '{shown}' did not close when the {kind} was used again.")
                    close_leftover(gui.window, shown)
            except Exception as error:
                fail(f"{where}: closing: {type(error).__name__}: {error}")
    return errors, output


def check_available(window):
    """Check every view's toolbar button and menu entry is present and enabled."""
    errors, output = [], []
    buttons = view_checks.toolbar_buttons(window)
    for name, _pane_help_text, toolbar_help_text in VIEWS:
        button = buttons.get(toolbar_help_text)
        if button is None:
            errors.append(f"toolbar '{name}': no visible button (HelpText {toolbar_help_text!r}).")
        elif not button.is_enabled():
            errors.append(f"toolbar '{name}': the button is disabled.")
        else:
            output.append(f"PASS: toolbar '{name}' button is available and enabled.")

    checks.bring_to_front(window)
    _view_menu, _center, entries = view_checks.open_show_windows(window)
    try:
        for name, _pane_help_text, _toolbar_help_text in VIEWS:
            entry = entries.get(name)
            if entry is None:
                errors.append(f"menu '{name}': no entry in View > Show windows.")
            elif not entry["enabled"]:
                errors.append(f"menu '{name}': the entry is disabled.")
            else:
                output.append(f"PASS: menu '{name}' entry is available and enabled.")
    finally:
        try:
            window.type_keys("{ESC}")
        except Exception:
            pass
    for kind, unexpected in (
        ("toolbar button", unexpected_toolbar_buttons(window)),
        ("View > Show windows entry", unexpected_menu_views(entries)),
    ):
        extra_errors, extra_output = only_listed(kind, unexpected)
        errors.extend(extra_errors)
        output.extend(extra_output)
    output.extend(f"FAIL: {error}" for error in errors if f"FAIL: {error}" not in output)
    return errors, output


def finish(row, errors, output):
    row.finish(not errors, "\n".join(output))
    if errors:
        row.remarks = f"{len(errors)} check(s) failed."


def run_views(guis, ports, rows, connection_log):
    """Fill the three rows with both GUIs connected (left: RS232, right: USB)."""
    left, right = guis
    left_label = f"left GUI (RS232 {ports['RS232'][0]})"
    right_label = f"right GUI (USB {ports['USB'][0]})"
    header = connection_log

    # HW-021: the USB GUI only; nothing is opened.
    errors, output = check_available(right.window)
    finish(rows["HW-021"], errors, header + [f"{right_label}:"] + output)

    # HW-019: toolbar.
    errors, output = [], []
    for gui, label in ((left, left_label), (right, right_label)):
        only_errors, only_output = only_listed(f"toolbar button in the {label}", unexpected_toolbar_buttons(gui.window))
        errors += only_errors
        output += only_output
    open_errors, open_output = open_all(
        [(left, left_label, toolbar_trigger(left.window)), (right, right_label, toolbar_trigger(right.window))],
        "toolbar",
    )
    finish(rows["HW-019"], errors + open_errors, header + output + open_output)

    # HW-020: View > Show windows.
    menus = [(left, left_label, MenuTrigger(left.window)), (right, right_label, MenuTrigger(right.window))]
    errors, output = [], []
    for _gui, label, menu in menus:
        only_errors, only_output = only_listed(f"View > Show windows entry in the {label}", unexpected_menu_views(menu.entries))
        errors += only_errors
        output += only_output
    open_errors, open_output = open_all(menus, "menu")
    finish(rows["HW-020"], errors + open_errors, header + output + open_output)


def main():
    rows = build()
    if not ensure_ports_selected():
        return 1

    guis = ()
    fatal_error = None
    connection_log = []
    try:
        ports = resolve_ports()
        missing = [label for label, (_, problem) in ports.items() if problem is not None]
        if missing:
            for label in missing:
                print(f"[FAIL] {ports[label][1]}", flush=True)
            noun = "port" if len(missing) == 1 else "ports"
            for row in rows.values():
                row.fail(
                    f"{' and '.join(missing)} {noun} not connected.",
                    "\n".join(ports[label][1] for label in missing),
                )
        else:
            guis = launch_two_guis()
            if not connect_guis(guis, ports, connection_log):
                for row in rows.values():
                    row.fail("A GUI did not connect.", "\n\n".join(connection_log))
            else:
                run_views(guis, ports, rows, connection_log)
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        print(f"[ERROR] {fatal_error}", flush=True)
        for row in rows.values():
            if not row.done:
                row.fail("Test did not complete.", "\n".join(connection_log + [fatal_error]))
    finally:
        try:
            write_rows(rows, fatal_error)
        finally:
            close_guis(*guis)
    return summarize(rows)


if __name__ == "__main__":
    raise SystemExit(main())
