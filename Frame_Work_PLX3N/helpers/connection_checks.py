"""Status-bar reading and connect / disconnect checks for the PLX3N hardware tests."""

import time

from PIL import ImageGrab

from Frame_Work_PLX3N.helpers.ui_helpers import find_toolbar_button_by_help_text, help_text


EXPECTED_DEVICE_NAME = "PLX3-N"
BAUD_RATES = (57600, 115200, 230400, 460800, 921600, 2000000)
STATUS_AUTO_IDS = {"device_status": "JavaFX13", "date": "JavaFX19"}
STATUS_HELP_TEXT = {
    "device_name": "Device_name",
    "comport_baudrate": "Com_port_and_baud_rate",
    "copyright": "copyright",
    "time": "Current_time",
}
# A connection attempt ends with one of these (compared in lower case).
TERMINAL_STATUSES = {
    "all settings retrieved.",
    "settings retrieval failed.",
    "device not detected.",
}
CONNECT_BUTTON_HELP_TEXTS = ("connectToggleButton",)
DISCONNECT_BUTTON_HELP_TEXTS = ("disconnectToggleButton", "Disconnect device")


def bring_to_front(window):
    """Put the GUI in front before a real mouse click or a pixel read."""
    try:
        window.set_focus()
    except Exception:
        pass


def find_status_controls(window):
    """Cache the status-bar controls once so polling does not rescan the UI tree."""
    window_rect = window.rectangle()
    controls = {}
    bottom_texts = []
    auto_id_matches = {auto_id: [] for auto_id in STATUS_AUTO_IDS.values()}

    for control in window.descendants():
        try:
            control_help_text = help_text(control)
            for field_name, target_help_text in STATUS_HELP_TEXT.items():
                if control_help_text == target_help_text:
                    controls[field_name] = control
            if control_help_text == "Device_status_indicator":
                controls["indicator"] = control

            auto_id = control.element_info.automation_id
            if auto_id in auto_id_matches:
                auto_id_matches[auto_id].append(control)

            if control.element_info.control_type != "Text":
                continue
            rect = control.rectangle()
            if rect.top >= window_rect.bottom - 50:
                bottom_texts.append((rect.left, rect.right, control))
        except Exception:
            continue

    if bottom_texts:
        controls.setdefault("device_status", min(bottom_texts, key=lambda item: item[0])[2])
        controls.setdefault("date", max(bottom_texts, key=lambda item: item[1])[2])

    for field_name, auto_id in STATUS_AUTO_IDS.items():
        candidates = auto_id_matches[auto_id]
        if candidates:
            try:
                controls.setdefault(
                    field_name,
                    max(candidates, key=lambda item: item.rectangle().bottom),
                )
            except Exception:
                controls.setdefault(field_name, candidates[-1])
    return controls


def get_field_text(controls, field_name):
    control = controls.get(field_name)
    try:
        return (control.window_text() or "").strip() if control is not None else ""
    except Exception:
        return ""


def get_indicator_state(window, controls):
    """Return green / red / grey, or unknown(...), from the status LED's pixels."""
    indicator = controls.get("indicator")
    if indicator is None:
        return "unknown(indicator control not found)"

    bring_to_front(window)
    try:
        rect = indicator.rectangle()
        if rect.width() <= 0 or rect.height() <= 0:
            return "unknown(indicator has empty bounds)"
        image = ImageGrab.grab(bbox=(rect.left, rect.top, rect.right, rect.bottom))
        red, green, blue = image.getpixel((image.width // 2, image.height // 2))
        if red < 60 and green > 100 and blue < 60:
            return "green"
        if red > 100 and green < 60 and blue < 60:
            return "red"
        if abs(red - green) < 25 and abs(green - blue) < 25:
            return "grey"
        return f"unknown({red}, {green}, {blue})"
    except Exception as error:
        return f"unknown({type(error).__name__}: {error})"


def toolbar_button(window, help_texts):
    """Return the first toolbar button found for any of the help texts, or None."""
    for text in help_texts:
        button = find_toolbar_button_by_help_text(window, text)
        if button is not None:
            return button
    return None


def _button_enabled(window, help_texts):
    """Return ``(enabled, detail)`` for a toolbar button."""
    button = toolbar_button(window, help_texts)
    if button is None:
        return False, "not found"
    try:
        enabled = button.is_enabled()
    except Exception as error:
        return False, f"{type(error).__name__}: {error}"
    return enabled, "enabled" if enabled else "disabled"


def disconnect_device(window, via):
    """Disconnect with the File menu (``via="file"``) or the toolbar (``via="button"``)."""
    bring_to_front(window)
    if via == "button":
        button = toolbar_button(window, DISCONNECT_BUTTON_HELP_TEXTS)
        if button is None:
            raise RuntimeError("Toolbar Disconnect button was not found.")
        if not button.is_enabled():
            raise RuntimeError("Toolbar Disconnect button is disabled.")
        button.invoke()
    elif via == "file":
        file_menu = window.child_window(title="File", control_type="MenuItem")
        file_menu.wait("visible enabled ready", timeout=10)
        file_menu.click_input()
        item = window.child_window(title="Disconnect", control_type="MenuItem")
        item.wait("visible ready", timeout=10)
        if not item.is_enabled():
            file_menu.click_input()  # close the menu again
            raise RuntimeError("File > Disconnect is disabled.")
        item.click_input()
    else:
        raise ValueError("via must be either 'file' or 'button'.")


def is_disconnected_status(status):
    """True for the status bar's "Device disconnected." text."""
    return status.casefold().rstrip(".") == "device disconnected"


def ensure_disconnected(window, controls, timeout=15):
    """Disconnect through the toolbar if the GUI is still connected."""
    enabled, _ = _button_enabled(window, DISCONNECT_BUTTON_HELP_TEXTS)
    if not enabled:
        return
    disconnect_device(window, "button")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if is_disconnected_status(get_field_text(controls, "device_status")):
            return
        time.sleep(0.1)


def wait_for_status(controls, expected, timeout=30, interval=0.1):
    """Wait until the status bar shows ``expected``; return True, or False on timeout."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if get_field_text(controls, "device_status").casefold() == expected.casefold():
            return True
        time.sleep(interval)
    return False


def wait_for_status_changes(controls, initial_status, changes, timeout=60, interval=0.05):
    """Wait until the status text has changed ``changes`` times since ``initial_status``.

    Stops early if the connection attempt ends (a terminal status) or on timeout.
    Returns ``(seen, reached)``: ``seen`` lists ``(seconds, text)`` for every
    change, in order; ``reached`` is True if ``changes`` changes were seen.
    """
    start = time.monotonic()
    seen = []
    last = initial_status
    while time.monotonic() - start < timeout:
        status = get_field_text(controls, "device_status")
        if status and status != last:
            seen.append((time.monotonic() - start, status))
            last = status
            if len(seen) >= changes:
                return seen, True
            if status.casefold() in TERMINAL_STATUSES:
                return seen, False
        time.sleep(interval)
    return seen, False


def watch_connections(guis, timeout=90, interval=0.05):
    """Poll the status bars of one or more GUIs until every connection attempt ends.

    ``guis`` is a list of ``(controls, initial_status)``. Returns a list of
    ``(final_status, seen)`` in the same order; ``seen`` lists ``(seconds, text)``
    for every distinct status text of that GUI, in order.
    """
    start = time.monotonic()
    seen = [[] for _ in guis]
    last = [""] * len(guis)
    done = [False] * len(guis)
    while time.monotonic() - start < timeout and not all(done):
        for index, (controls, initial_status) in enumerate(guis):
            if done[index]:
                continue
            status = get_field_text(controls, "device_status")
            if status and status != last[index]:
                seen[index].append((time.monotonic() - start, status))
                last[index] = status
            if (
                status.casefold() in TERMINAL_STATUSES
                and status.casefold() != initial_status.casefold()
            ):
                done[index] = True
        time.sleep(interval)
    return list(zip(last, seen))


def watch_connection(controls, initial_status, timeout=90, interval=0.05):
    """Poll the status bar until the connection attempt ends.

    Returns ``(final_status, seen)``; ``seen`` lists ``(seconds, text)`` for
    every distinct status text, in order.
    """
    return watch_connections([(controls, initial_status)], timeout, interval)[0]


def report_checks(checks, details):
    """Return ``(all_passed, text)`` for named checks plus the values read."""
    stamp = time.strftime("%H:%M:%S")
    lines = [f"[{stamp}] {detail}" for detail in details]
    lines.extend(
        f"[{stamp}] CHECK {'PASS' if passed else 'FAIL'}: {name}"
        for name, passed in checks.items()
    )
    text = "\n".join(lines)
    print(text)
    return all(checks.values()), text


def _wait_for_indicator(window, controls, wanted, timeout=5):
    deadline = time.monotonic() + timeout
    while True:
        state = get_indicator_state(window, controls)
        if state == wanted or time.monotonic() >= deadline:
            return state
        time.sleep(0.2)


def check_connected(window, controls, final_status, port_name, expected_device_name):
    """Connect Button Test checks: status bar content, Disconnect enabled, green LED."""
    device_name = get_field_text(controls, "device_name")
    comport_baudrate = get_field_text(controls, "comport_baudrate")
    parts = comport_baudrate.rsplit("|", maxsplit=1)
    shown_port = parts[0].strip() if len(parts) == 2 else ""
    shown_baud = parts[1].strip() if len(parts) == 2 else ""
    copyright_text = get_field_text(controls, "copyright")
    date_time = get_field_text(controls, "time") or get_field_text(controls, "date")
    disconnect_enabled, disconnect_detail = _button_enabled(window, DISCONNECT_BUTTON_HELP_TEXTS)
    indicator = _wait_for_indicator(window, controls, "green")

    checks = {
        "status is All settings retrieved.": final_status.casefold() == "all settings retrieved.",
        "Disconnect button is enabled": disconnect_enabled,
        f"DUT name is {expected_device_name}": device_name.casefold() == expected_device_name.casefold(),
        f"COM port is {port_name}": shown_port.upper() == port_name.upper(),
        f"baud rate is one of {', '.join(map(str, BAUD_RATES))}": shown_baud in map(str, BAUD_RATES),
        "copyright information is shown": bool(copyright_text),
        "date and time are shown": any(character.isdigit() for character in date_time),
        "indicator is green": indicator == "green",
    }
    return report_checks(
        checks,
        (
            f"status: {final_status or 'empty'}",
            f"Disconnect button: {disconnect_detail}",
            f"DUT name: {device_name or 'empty'}",
            f"COM port | baud rate: {comport_baudrate or 'empty'}",
            f"copyright: {copyright_text or 'empty'}",
            f"date/time: {date_time or 'empty'}",
            f"indicator: {indicator}",
        ),
    )


def check_progress(seen, initial_status, final_status):
    """Connection Progress Status Test: a progress message appears before the final one."""
    skip = {initial_status.casefold(), final_status.casefold()}
    progress = [(at, text) for at, text in seen if text.casefold() not in skip]
    checks = {
        "a progress message was shown before the final status": bool(progress),
        "the attempt ended with All settings retrieved.": final_status.casefold() == "all settings retrieved.",
    }
    return report_checks(
        checks,
        [f"+{at:5.2f}s status: {text}" for at, text in seen] or ["no status text was seen"],
    )


def check_disconnected(window, controls, timeout=5):
    """Disconnect Button Test checks: status, button states, cleared identity, grey LED."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if is_disconnected_status(get_field_text(controls, "device_status")):
            break
        time.sleep(0.1)
    status = get_field_text(controls, "device_status")
    device_name = get_field_text(controls, "device_name")
    comport_baudrate = get_field_text(controls, "comport_baudrate")
    copyright_text = get_field_text(controls, "copyright")
    date_time = get_field_text(controls, "time") or get_field_text(controls, "date")
    connect_enabled, connect_detail = _button_enabled(window, CONNECT_BUTTON_HELP_TEXTS)
    disconnect_enabled, disconnect_detail = _button_enabled(window, DISCONNECT_BUTTON_HELP_TEXTS)
    indicator = _wait_for_indicator(window, controls, "grey")

    def is_cleared(value):
        return value.strip() in {"", "-"}

    checks = {
        "status is Device disconnected.": is_disconnected_status(status),
        "Connect button is enabled": connect_enabled,
        "Disconnect button is disabled": disconnect_detail == "disabled",
        "DUT name is cleared": is_cleared(device_name),
        "COM port and baud rate are cleared": is_cleared(comport_baudrate),
        "copyright information is shown": bool(copyright_text),
        "date and time are shown": any(character.isdigit() for character in date_time),
        "indicator is grey": indicator == "grey",
    }
    return report_checks(
        checks,
        (
            f"status: {status or 'empty'}",
            f"Connect button: {connect_detail}",
            f"Disconnect button: {disconnect_detail}",
            f"DUT name: {device_name or 'empty'}",
            f"COM port | baud rate: {comport_baudrate or 'empty'}",
            f"copyright: {copyright_text or 'empty'}",
            f"date/time: {date_time or 'empty'}",
            f"indicator: {indicator}",
        ),
    )


def check_retrievals_stopped(guis, seconds=5, interval=0.1):
    """After a disconnect the status stays "Device disconnected." and the LED stays grey.

    A connection attempt that kept running would replace the status with
    "All settings retrieved." or "Settings retrieval failed." within this time.
    ``guis`` is a list of ``(window, controls)``, all watched during the same
    ``seconds``. Returns ``[(passed, text)]`` in the same order.
    """
    seen = [[] for _ in guis]
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        for statuses, (_, controls) in zip(seen, guis):
            status = get_field_text(controls, "device_status")
            if status and (not statuses or statuses[-1] != status):
                statuses.append(status)
        time.sleep(interval)

    results = []
    for statuses, (window, controls) in zip(seen, guis):
        indicator = get_indicator_state(window, controls)
        checks = {
            f"status stayed 'Device disconnected.' for {seconds} s": (
                bool(statuses) and all(is_disconnected_status(status) for status in statuses)
            ),
            "indicator is still grey": indicator == "grey",
        }
        results.append(
            report_checks(
                checks,
                (f"statuses seen after the disconnect: {', '.join(statuses) or 'none'}", f"indicator: {indicator}"),
            )
        )
    return results
