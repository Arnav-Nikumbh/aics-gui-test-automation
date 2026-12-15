"""GEN-052: Configuration opens and reads the first tab, then every tab on its first visit.

Setup: one AICS v2 session; for each product of the build (build_files.products(): PLX2-NS10, PLX3-N,
OCT2-NS7300D-01A, OCT3-NS7700T, OCT3-NS7710-HP) a simulator at RATE (1 Hz). Before connecting, the payload the
simulator stores for every readable setting Configuration shows is read directly (helpers/device_link.py), then AICS
connects (the previous simulator is disconnected and stopped first).
Steps per product: open Configuration; wait for the first tab's message; select every other tab once, in order.
Expected (workbook GEN-052; the model is helpers/config_model.py, a Python copy of ConfigurationLayout, SettingsTab
and the editors, built from the product's descriptor and the software the simulator reports):
  - one tab button per descriptor tab (configTabs without separate windows and empty tabs), in order: UIA name =
    the full tab name, visible text = the name without " settings" (Output, Magnetometer, Platform, Lever arm,
    Sensor; Octantis also Ethernet and CAN; Maintenance), tooltip = "<full name>: <its group names>";
  - Configuration opens on the first tab, selected, which reads with "Read <n> settings";
  - every tab with settings reads on its first visit with "Read <n> settings" ("1 setting"), n = the settings it reads
    (not the commands, not the WMM calculator), within READ_TIMEOUT;
  - after reading, every setting has one mark: a tick with the tooltip "Read from the device"; nothing else;
  - every input shows the simulator's stored value: text boxes the value as SettingText formats it, lists the entry
    (port sheet without unit), segmented buttons / chips / switches the selected state, measurement sequences the
    priority of each source; the port sheet cell by cell (row label and port column);
  - a tab of commands only (Maintenance) has no message and no Reset / Retrieve / Save.
Side effects: none (nothing is saved; the simulators are stopped).
"""

import sys
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_model as cm
from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.build_files import products
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text, disconnect
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import reported_identity, start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.views import close_all_views

RATE = 1  # Hz: the output frames do not matter here (keep the load low)


def check_product(window, product_name, product, software, values, log):
    """Open Configuration and visit every tab; return the named checks of this product."""
    if cv.open_configuration(window) is None:
        raise RuntimeError("Configuration did not open")
    config = cv.ConfigWindow(window)
    tabs = cm.tabs(product, software)
    first_text, first_seconds = config.wait_message(lambda text: not text.startswith("Reading") and text != "",
                                                    cv.READ_TIMEOUT)
    buttons = config.tabs()
    expected_buttons = [(tab.name, cm.short_tab_name(tab.name), cm.tab_tooltip(tab)) for tab in tabs]
    shown_buttons = [(button.name, button.shown, button.help) for button in buttons]
    first_selected = [button.name for button in buttons if button.selected]
    log.append(f"  Tab buttons: {', '.join(f'{name} (shows \"{shown}\")' for name, shown, _ in shown_buttons)}; "
               f"selected {first_selected}.")
    if shown_buttons != expected_buttons:
        log.append(f"  Expected tab buttons: {expected_buttons}; shown {shown_buttons}.")
    first_count = sum(prop.readable for prop in cm.settings_of(tabs[0], product, software))
    log.append(f"  First tab \"{tabs[0].name}\": \"{first_text}\""
               + (f" {first_seconds:.2f} s after opening" if first_seconds is not None else " (no final message)")
               + f"; {first_count} settings expected.")

    read_problems, mark_problems, value_problems, command_problems, compared = [], [], [], [], 0
    for index, tab in enumerate(tabs):
        settings = cm.settings_of(tab, product, software)
        readable = sum(prop.readable for prop in settings)
        if index == 0:
            text, seconds = first_text, first_seconds
        else:
            text, seconds = config.select_tab(tab.name)
        items = config.items()
        if not settings:
            has_line = cv.button(items, cv.RESET_TOOLTIP) or cv.button(items, cv.RETRIEVE_TOOLTIP) \
                or cv.button(items, cv.SAVE_TOOLTIP)
            commands = [prop.name for prop in tab.properties if cm.is_command(prop)]
            shown_commands = [item.name for item in items if item.kind == "Button" and item.name in commands]
            log.append(f"  {tab.name}: commands only; buttons {shown_commands}"
                       + ("; an action line is shown" if has_line else "; no message, Reset, Retrieve or Save") + ".")
            if has_line or cv.message(items) is not None:
                command_problems.append(f"{tab.name}: shows an action line")
            continue
        wanted = cm.read_message(readable)
        if text != wanted or seconds is None:
            read_problems.append(f"{tab.name}: \"{text}\", expected \"{wanted}\""
                                 + ("" if seconds is not None else f" within {cv.READ_TIMEOUT} s"))
        marks = cv.marks(items)
        summary = cv.mark_summary(marks)
        if summary != {("tick", cm.READ_MARK): readable}:
            mark_problems.append(f"{tab.name}: marks {summary}, expected {readable} ticks \"{cm.READ_MARK}\"")
        problems, count = cv.compare_values(items, product, tab, software, values)
        compared += count
        value_problems += problems
        log.append(f"  {tab.name}: \"{text}\"" + (f" in {seconds:.2f} s" if seconds is not None else "")
                   + f"; {len(marks)} marks; {count} settings compared, "
                   + (f"{len(problems)} differ." if problems else "all as stored."))
    for problems, title in ((read_problems, "Read messages"), (mark_problems, "Marks"),
                            (value_problems, "Values"), (command_problems, "Commands")):
        if problems:
            log.append(f"  {title} not as expected:\n    " + "\n    ".join(problems))
    close_all_views(window)
    return {
        f"{product_name}: one tab button per descriptor tab: full name, short text, tooltip with the groups": (
            shown_buttons == expected_buttons),
        f"{product_name}: Configuration opens on the first tab, which reads with "
        f"\"{cm.read_message(first_count)}\"": (
            first_selected == [tabs[0].name] and first_text == cm.read_message(first_count)
            and first_seconds is not None),
        f"{product_name}: every tab reads on its first visit with \"Read <n> settings\"": not read_problems,
        f"{product_name}: every read setting has one tick \"{cm.READ_MARK}\" and nothing else": not mark_problems,
        f"{product_name}: every input shows the simulator's stored value ({compared} settings)": (
            not value_problems and compared > 0),
        f"{product_name}: a tab of commands only has no message, Reset, Retrieve or Save": not command_problems,
    }


def main():
    row = Row(
        "GEN-052",
        "Configuration opens and reads the first tab",
        "For every product: one tab button per descriptor tab, named without \" settings\" (Output, Magnetometer, "
        "Platform, Lever arm, Sensor, ...; Octantis also Ethernet and CAN; Maintenance); each tab reads on its first "
        "visit with \"Read <n> settings\" and a tick \"Read from the device\" on every setting; the shown values "
        "equal the simulator's stored values.",
    )
    running, simulator, log, fatal_error, checks = None, None, [], None, {}
    try:
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
            return summarize({row.test_case_id: row})
        window = running.window
        wait_for_start_screen(window, log)
        connected = False
        for product_name, product in products().items():
            if connected:
                seconds, _ = disconnect(window)
                if seconds is None:
                    raise RuntimeError("\"Disconnected\" not shown after pressing Disconnect")
                connected = False
            stop_simulator(simulator)
            simulator = start_simulator(product_name, rate=RATE)
            serial, software = reported_identity(simulator)
            payloads = cv.stored_payloads(product, software)
            silent = [key for key, payload in payloads.items() if payload is None]
            values = cv.shown_values_of(product, software, payloads)
            seconds, _ = connect(window, product_name)
            if seconds is None:
                raise RuntimeError(f"\"{connected_text(product_name)}\" not shown after pressing Connect")
            connected = True
            log.append(f"{product_name} (software {software}): read {len(payloads)} stored settings from the "
                       f"simulator" + (f" ({len(silent)} did not answer: {silent})" if silent else "")
                       + f"; connected in {seconds:.2f} s.")
            checks.update(check_product(window, product_name, product, software, values, log))
            if silent:
                checks[f"{product_name}: the simulator answered every read before connecting"] = False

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
