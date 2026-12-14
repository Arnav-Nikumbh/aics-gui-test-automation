"""The PLX3N's two physical USB serial ports and the user's choice of which is which.

tools/select_ports.py asks the user once at the start of a run and writes the
choice into RS232_PORT / USB_PORT below; every test then reads it with
get_rs232_port() / get_usb_port().
"""

import re
from pathlib import Path

from serial.tools import list_ports


# Written by tools/select_ports.py when the user clicks Submit; do not edit by
# hand. None means that port is not used (or nothing was selected yet).
RS232_PORT = 'COM9'
USB_PORT = 'COM22'

_VIRTUAL_PORT_MARKERS = (
    "com0com",
    "virtual",
    "emulator",
    "loopback",
)


def list_physical_ports():
    """Return ``[(port_name, label)]`` for the physical USB serial ports.

    The label adds the adapter description and serial number so two identical
    adapters can be told apart in a drop-down.
    """
    ports = []

    for port in list_ports.comports():
        metadata = " ".join(
            value or ""
            for value in (port.description, port.manufacturer, port.hwid)
        ).casefold()

        if any(marker in metadata for marker in _VIRTUAL_PORT_MARKERS):
            continue
        if port.vid is None or port.pid is None:
            continue
        if "usb" not in (port.hwid or "").casefold():
            continue

        label = port.description or f"{port.device} - USB serial port"
        if port.device not in label:
            label = f"{port.device} - {label}"
        if port.serial_number:
            label += f" (S/N {port.serial_number})"
        ports.append((port.device, label))

    return sorted(ports, key=lambda item: int(item[0][3:]) if item[0][3:].isdigit() else 0)


def save_selected_ports(rs232_port, usb_port):
    """Save the user's choice for the tests to read.

    Either port may be ``None`` when only one port is used in this run.
    """
    if rs232_port is None and usb_port is None:
        raise ValueError("Select at least one port.")
    if rs232_port == usb_port:
        raise ValueError("The RS232 port and the USB port must be different ports.")
    global RS232_PORT, USB_PORT
    source = Path(__file__)
    text = source.read_text(encoding="utf-8")
    for name, value in (("RS232_PORT", rs232_port), ("USB_PORT", usb_port)):
        text, replaced = re.subn(
            rf"^{name} = .*$", f"{name} = {value!r}", text, flags=re.MULTILINE
        )
        if replaced != 1:
            raise RuntimeError(f"Could not find the {name} line in {source.name}.")
    source.write_text(text, encoding="utf-8")
    RS232_PORT, USB_PORT = rs232_port, usb_port


def load_selected_ports():
    """Return the saved ``(rs232_port, usb_port)``, or ``None`` if nothing is saved.

    A port that is not used in this run is ``None`` in the pair.
    """
    if RS232_PORT is None and USB_PORT is None:
        return None
    return RS232_PORT, USB_PORT


def _selected_port(index, name):
    saved = load_selected_ports()
    if saved is None:
        raise RuntimeError(
            "No ports selected. Run Frame_Work_PLX3N/tools/select_ports.py "
            "(run_tests.py does this first) and choose the RS232 and USB ports."
        )
    port = saved[index]
    if port is None:
        raise RuntimeError(
            f"{name} port not connected: it was set to 'Not used' in the port "
            "selection, but this test needs it. Select the ports again."
        )
    if port not in {device for device, _ in list_physical_ports()}:
        raise RuntimeError(
            f"{name} port not connected: the selected {port} is not present. "
            "Reconnect the PLX3N and select the ports again."
        )
    return port


def get_rs232_port():
    """Return the port the user selected as the RS232 port, for example ``"COM5"``."""
    return _selected_port(0, "RS232")


def get_usb_port():
    """Return the port the user selected as the USB port, for example ``"COM9"``."""
    return _selected_port(1, "USB")
