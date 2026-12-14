import time

from pywinauto import Desktop

from Frame_Work_PLX3N.helpers.ui_helpers import find_toolbar_button_by_help_text


def connect_device(main_win, open_with="file", port_name=None, timeout=10):
    """Open Connection Setup and click Connect using a menu or toolbar button."""
    try:
        main_process_id = main_win.process_id()
    except Exception:
        main_process_id = None

    if open_with == "file":
        file_menu = main_win.child_window(title="File", control_type="MenuItem")
        file_menu.wait("visible enabled ready", timeout=timeout)
        file_menu.click_input()

        menu_connect = main_win.child_window(
            title="Connect", control_type="MenuItem"
        )
        menu_connect.wait("visible enabled ready", timeout=timeout)
        menu_connect.click_input()
    elif open_with == "button":
        target = find_toolbar_button_by_help_text(main_win, "connectToggleButton")
        if target is None:
            raise RuntimeError("Toolbar button 'connectToggleButton' was not found.")
        target.invoke()
    else:
        raise ValueError("open_with must be either 'file' or 'button'.")

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        pane = next(
            (
                control
                for top_window in Desktop(backend="uia").windows()
                if main_process_id is None or top_window.process_id() == main_process_id
                for control in top_window.descendants()
                if _help_text(control) == "connectWindow"
            ),
            None,
        )
        if pane is not None:
            connect_button = next(
                (
                    button
                    for button in pane.descendants(control_type="Button")
                    if _help_text(button) == "connectButton"
                ),
                None,
            )
            if connect_button is None:
                raise RuntimeError("Connect button was not found in Connection Setup.")
            if port_name is not None:
                port_combo = next(
                    (
                        control
                        for control in pane.descendants(control_type="ComboBox")
                        if _help_text(control) == "serialPortDd"
                    ),
                    None,
                )
                if port_combo is None:
                    raise RuntimeError(
                        "Serial port combo box with HelpText 'serialPortDd' "
                        "was not found in Connection Setup."
                    )
                combo_rect = port_combo.rectangle()
                port_combo.click_input(
                    coords=(max(1, combo_rect.width() - 12), combo_rect.height() // 2)
                )
                port_deadline = time.monotonic() + 5
                port_option = None
                while time.monotonic() < port_deadline and port_option is None:
                    for top_window in Desktop(backend="uia").windows():
                        # Only the GUI's windows: walking a big window of another
                        # program (e.g. an IDE in front) can use up the whole wait.
                        if main_process_id is not None and top_window.process_id() != main_process_id:
                            continue
                        port_option = next(
                            (
                                item
                                for item in top_window.descendants(control_type="MenuItem")
                                if (item.window_text() or "").strip().casefold()
                                == port_name.casefold()
                                and item.is_visible()
                                and item.is_enabled()
                            ),
                            None,
                        )
                        if port_option is not None:
                            break
                    if port_option is None:
                        time.sleep(0.1)
                if port_option is None:
                    raise TimeoutError(
                        f"Port list did not expose an enabled '{port_name}' menu item."
                    )
                port_option.click_input()
            connect_button.invoke()
            return
        time.sleep(0.05)

    raise TimeoutError("Connection Setup pane did not appear.")


def _help_text(control):
    try:
        return (control.element_info.element.CurrentHelpText or "").strip()
    except Exception:
        return ""


