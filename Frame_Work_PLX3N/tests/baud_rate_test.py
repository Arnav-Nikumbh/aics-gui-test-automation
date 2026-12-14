"""HW-024..HW-025: The PLX3N connects at every baud rate of its RS232 and UART (USB) ports.

Two GUIs run side by side: the left one (GUI 1) is connected to the RS232 port, the
right one (GUI 2) to the USB port.
HW-024 (RS232 baud rates): in GUI 2's Configuration View > Output settings the RS232
baud rate is chosen one by one and saved ("Notice: Baud rate" asks to reconnect);
after each one GUI 1 disconnects, connects to the RS232 port again and must connect,
with the status bar showing that baud rate.
HW-025 (UART baud rates): the same with the roles swapped: GUI 1's Configuration View
sets the UART baud rate, GUI 2 reconnects to the USB port over it.
Every baud rate in the port's drop-down is tried except the one the port had at the
start: the first connection already shows it in the status bar. RS232 offers 57600 to
2000000, UART 57600 to 921600. The port is left on the last baud rate tried. A baud rate
that fails does not stop the next one. The values before the change are written to the
row's output.
A port that is not selected or not present fails both rows with "<port> port not connected".
"""

import sys
import time
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import config_view, dialogs, view_checks
from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.connect_port import connect_device
from Frame_Work_PLX3N.helpers.dual_gui import close_guis, launch_two_guis
from Frame_Work_PLX3N.helpers.scenario_runner import (
    Row,
    ensure_ports_selected,
    resolve_ports,
    summarize,
    write_rows,
)
from Frame_Work_PLX3N.helpers.two_gui_raw_view import connect_guis


CONFIG_VIEW = ("configViewButton", "configWindow")
OUTPUT_TAB = "Output settings"
SAVE_BUTTON = "outputSettingSaveBtn"
SAVED_STATUS = "Setting serial output configuration done."
SAVE_TIMEOUT = 60
DIALOG_TITLES = ("Baud rate", "Invalid settings")  # "Notice: Baud rate" asks to reconnect
NOTICE_TITLE = "Baud rate"
DIALOG_TIMEOUT = 15
SETTLE_SECONDS = 1  # the device switches to the new baud rate after the save
RS232_BAUD_BOX = "baudRate232ChoiceBox"
UART_BAUD_BOX = "baudRateUartChoiceBox"
# The baud rates each drop-down offers (the UART one has no 2000000).
RS232_BAUD_RATES = checks.BAUD_RATES
UART_BAUD_RATES = tuple(baud for baud in checks.BAUD_RATES if baud != 2000000)

RS232_EXPECTED = (
    "Open two GUIs side by side, connect the left one (GUI 1) to the RS232 port and the right one "
    "(GUI 2) to the USB port; the status bar shows the baud rate each connected with. In GUI 2 open "
    "Configuration View > Output settings, choose each other RS232 baud rate one by one (of {rates}) "
    "and Save: the 'Notice: Baud rate' dialog asks to reconnect and "
    "the status bar shows '" + SAVED_STATUS + "'. After each one GUI 1 disconnects and connects to "
    "the RS232 port again: it connects (All settings retrieved., DUT name, COM port, green "
    "indicator) and the status bar shows that baud rate."
)
UART_EXPECTED = (
    "Open two GUIs side by side, connect the left one (GUI 1) to the RS232 port and the right one "
    "(GUI 2) to the USB port; the status bar shows the baud rate each connected with. In GUI 1 open "
    "Configuration View > Output settings, choose each other UART baud rate one by one (of {rates}) "
    "and Save: the 'Notice: Baud rate' dialog asks to reconnect and "
    "the status bar shows '" + SAVED_STATUS + "'. After each one GUI 2 disconnects and connects to "
    "the USB port again: it connects (All settings retrieved., DUT name, COM port, green indicator) "
    "and the status bar shows that baud rate."
)


def build():
    """Return the two rows by id."""
    rows = (
        Row(
            "HW-024",
            "Baud Rate Test - RS232 - every baud rate",
            RS232_EXPECTED.format(rates=", ".join(map(str, RS232_BAUD_RATES))),
        ),
        Row(
            "HW-025",
            "Baud Rate Test - UART (USB) - every baud rate",
            UART_EXPECTED.format(rates=", ".join(map(str, UART_BAUD_RATES))),
        ),
    )
    return {row.test_case_id: row for row in rows}


def baud_order(rates, original):
    """The baud rates to try: ``rates`` without the one the port had at the start (``original``)."""
    return [baud for baud in rates if str(baud) != original]


def shown_baud(gui):
    """``(COM port | baud rate text, baud rate)`` from the status bar."""
    text = checks.get_field_text(gui.controls, "comport_baudrate")
    return text, (text.rsplit("|", maxsplit=1)[-1].strip() if "|" in text else "")


def save_baud(gui, pane, box, baud):
    """Choose ``baud`` in ``box`` of the GUI's Configuration View and Save.

    Returns ``(dialog, status)``: the dialog the GUI showed (``(title, message)`` or None)
    and the status bar text once the save ended.
    """
    config_view.choose_many(pane, {box: str(baud)})
    config_view.click(pane, SAVE_BUTTON)
    dialog = dialogs.dismiss_dialog(gui.app, gui.window, DIALOG_TITLES, DIALOG_TIMEOUT)
    config_view.wait_enabled(pane, SAVE_BUTTON, SAVE_TIMEOUT)
    return dialog, checks.get_field_text(gui.controls, "device_status")


def reconnect(gui, port):
    """Disconnect the GUI if it is connected, connect it to ``port`` and wait for the attempt to end.

    Returns ``(final_status, seen)``.
    """
    checks.bring_to_front(gui.window)
    checks.ensure_disconnected(gui.window, gui.controls)
    initial_status = checks.get_field_text(gui.controls, "device_status")
    connect_device(gui.window, open_with="button", port_name=port)
    return checks.watch_connection(gui.controls, initial_status)


def try_baud(setter, pane, box, connector, port, label, baud):
    """Save ``baud`` from the ``setter`` GUI, then connect the ``connector`` GUI to ``port`` over it.

    Returns ``(passed, text)``.
    """
    dialog, status = save_baud(setter, pane, box, baud)
    saved = status.casefold() == SAVED_STATUS.casefold()
    notice = dialog is not None and NOTICE_TITLE.casefold() in dialog[0].casefold()
    dialog_line = f"dialog: '{dialog[0]}' - {dialog[1]}" if dialog else "no dialog appeared"
    header = [f"{label} baud rate {baud}:", f"Save: status '{status or 'empty'}'; {dialog_line}."]
    save_checks = {
        f"{label} baud rate {baud} was saved (status {SAVED_STATUS})": saved,
        "the 'Notice: Baud rate' dialog asked to reconnect": notice,
    }
    if not saved:
        passed, text = checks.report_checks(save_checks, header + ["Not connecting: the baud rate was not saved."])
        return False, text

    time.sleep(SETTLE_SECONDS)
    final_status, _seen = reconnect(connector, port)
    connected, connection_text = checks.check_connected(
        connector.window, connector.controls, final_status, port, checks.EXPECTED_DEVICE_NAME
    )
    _, shown_rate = shown_baud(connector)
    passed, text = checks.report_checks(
        {**save_checks, f"the status bar shows baud rate {baud}": shown_rate == str(baud)},
        header + [f"{connector.name} GUI after connecting to {port}:", connection_text],
    )
    return passed and connected, text


def run_phase(row, label, setter, connector, port, box, rates, log):
    """Try every baud rate in ``rates`` but the current one and fill the row.

    ``log`` collects the output.
    """
    pane = view_checks.open_view(setter.window, *CONFIG_VIEW)
    config_view.select_tab(pane, OUTPUT_TAB)
    original = config_view.shown_values(pane, (box,))[box]
    order = baud_order(rates, original)
    log.append(
        f"{label} baud rate before the test: {original} (the first connection already showed it); "
        f"trying {', '.join(map(str, order))}."
    )

    failed = []
    for baud in order:
        passed, text = try_baud(setter, pane, box, connector, port, label, baud)
        log.append(text)
        if not passed:
            failed.append(baud)
    view_checks.close_view_pane(setter.window, pane, CONFIG_VIEW[1])

    row.finish(not failed, "\n\n".join(log))
    if failed:
        row.remarks = f"{label} baud rate(s) that failed: {', '.join(map(str, failed))}."


def main():
    rows = build()
    if not ensure_ports_selected():
        return 1

    guis = ()
    fatal_error = None
    log = []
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
            left, right = guis
            rs232_port, usb_port = ports["RS232"][0], ports["USB"][0]
            if not connect_guis(guis, ports, log):
                for row in rows.values():
                    row.fail("A GUI did not connect.", "\n\n".join(log))
            else:
                # HW-024: GUI 2 (USB) changes the RS232 baud rate, GUI 1 (RS232) reconnects.
                phase_log = list(log)
                try:
                    run_phase(
                        rows["HW-024"], "RS232", right, left, rs232_port, RS232_BAUD_BOX, RS232_BAUD_RATES, phase_log
                    )
                except Exception as error:
                    error_line = f"{type(error).__name__}: {error}"
                    print(f"[ERROR] {error_line}", flush=True)
                    rows["HW-024"].fail("Test did not complete.", "\n\n".join(phase_log + [error_line]))

                # HW-025: GUI 1 (RS232) changes the UART baud rate, GUI 2 (USB) reconnects.
                phase_log = list(log)
                try:
                    # GUI 1 is still connected over the last RS232 baud rate; connect it again
                    # only if HW-024 left it without a connection.
                    status = checks.get_field_text(left.controls, "device_status")
                    if status.casefold() != "all settings retrieved.":
                        status, _seen = reconnect(left, rs232_port)
                        phase_log.append(f"GUI 1 reconnected to {rs232_port}: status '{status or 'empty'}'.")
                    if status.casefold() != "all settings retrieved.":
                        rows["HW-025"].fail(
                            "GUI 1 did not connect, so the UART baud rate could not be changed.",
                            "\n\n".join(phase_log),
                        )
                    else:
                        run_phase(
                            rows["HW-025"], "UART", left, right, usb_port, UART_BAUD_BOX, UART_BAUD_RATES, phase_log
                        )
                except Exception as error:
                    error_line = f"{type(error).__name__}: {error}"
                    print(f"[ERROR] {error_line}", flush=True)
                    rows["HW-025"].fail("Test did not complete.", "\n\n".join(phase_log + [error_line]))
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        print(f"[ERROR] {fatal_error}", flush=True)
        for row in rows.values():
            if not row.done:
                row.fail("Test did not complete.", "\n".join(log + [fatal_error]))
    finally:
        try:
            write_rows(rows, fatal_error)
        finally:
            close_guis(*guis)
    return summarize(rows)


if __name__ == "__main__":
    raise SystemExit(main())
