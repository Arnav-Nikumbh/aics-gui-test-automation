"""GEN-017: Unsupported product (simulator with an unknown serial number).

Setup: the simulator for OCT3-NS7700T started with --serial 99999000001 (a serial prefix no descriptor in the aics-core
jar lists, checked first); AICS v2 started.
Steps: connect; read the status bar, the top bar and every sidebar tooltip; open each view that needs a connection,
then Logging & CSV Export, from the sidebar (each closed again); disconnect.
Expected (ConnectionService.identify, Session, StatusBar, TopBar, ViewCatalog.unavailableReason, LoggingView):
  - the status bar shows "Product not supported in this version (serial number 99999000001)." and the link text
    "Connected · unsupported product", and the port "Simulator · <baud>" (the link stays open);
  - "Disconnect" is shown and enabled, "Connect" is not shown, the port list is disabled; no dialog opens;
  - device views stay locked: the tooltip of each of the 19 views that need a connection ends with "Connect a
    supported device first.", and its window shows "<view> is not available" and that reason; the 3 views that need no
    device have tooltips with only title and description;
  - Logging & CSV Export: "Start Log" is shown and enabled (an unsupported device can be logged, as v1.3), and "Connect
    a device first" is not shown. Start Log is not pressed (it would write a log file);
  - Disconnect returns to "Disconnected".
Side effects: none (simulator only).
"""

import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.build_files import products
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import (
    CONNECTED, DISCONNECTED, PORT_TOOLTIP, SEPARATOR, StatusBar, connect, describe_changes, disconnect,
)
from Frame_Work_AICS2.helpers.dialogs import dialogs, takes_input
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.product_views import unavailable_title
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import reported_identity, start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.ui_find import find, labels, snapshot, wait_until
from Frame_Work_AICS2.helpers.view_catalog import NO_DEVICE_VIEWS, VIEW_TITLES
from Frame_Work_AICS2.helpers.views import (
    SLOW_VIEW_OPEN_TIMEOUT, VIEW_OPEN_TIMEOUT, close_all_views, open_view, window_texts,
)

PRODUCT = "OCT3-NS7700T"  # what the simulator imitates; AICS must not recognise it by this serial number
SERIAL = "99999000001"
MESSAGE = f"Product not supported in this version (serial number {SERIAL})."
LINK_TEXT = f"{CONNECTED}{SEPARATOR}unsupported product"
REASON = "Connect a supported device first."
LOGGING = "Logging & CSV Export"
CONNECT_FIRST = "Connect a device first"
CONTENT_TIMEOUT = 5  # s: from a view window being seen to its "not available" panel being read


def check_locked_views(window, log):
    """Tooltips and windows of every view: the ones that need a connection locked with REASON. Return problems."""
    tooltips = {item.name: item.help for item in find(snapshot(window), control_type="Button")
                if item.name in VIEW_TITLES}
    problems, timings = [], []
    for view in VIEW_TITLES:
        lines = tooltips.get(view, "").split("\n")
        if view in NO_DEVICE_VIEWS:
            if len(lines) != 2:
                problems.append(f"{view}: tooltip {lines} (title and description only expected)")
            continue
        if lines[-1] != REASON:
            problems.append(f"{view}: tooltip ends with \"{lines[-1]}\"")
        start = time.monotonic()
        if open_view(window, view) is None:
            problems.append(f"{view}: window not seen within {VIEW_OPEN_TIMEOUT} s")
        elif not wait_until(lambda: {unavailable_title(view), REASON} <= set(window_texts(window)),
                            CONTENT_TIMEOUT):
            problems.append(f"{view}: \"{unavailable_title(view)}\" / \"{REASON}\" not shown")
        if not close_all_views(window):
            problems.append(f"{view}: its window did not close")
        timings.append(f"{view} {time.monotonic() - start:.1f} s")
    log.append("Device views opened and closed (open + panel + close): " + ", ".join(timings) + ".")
    return problems


def main():
    row = Row(
        "GEN-017",
        "Unsupported product",
        f"\"{MESSAGE}\"; link text \"{LINK_TEXT}\"; \"Disconnect\" shown; device views stay locked with \"{REASON}\"; "
        "Start Log is enabled.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    try:
        known = sorted(prefix for descriptor in products().values()
                       for prefix in descriptor["identity"]["serialPrefixes"])
        if any(SERIAL.startswith(prefix) for prefix in known):
            row.fail(f"Serial number {SERIAL} belongs to a supported product.", f"Known serial prefixes: {known}.")
            return summarize({row.test_case_id: row})
        log.append(f"Serial prefixes AICS knows: {known}; {SERIAL} matches none.")
        try:
            simulator = start_simulator(PRODUCT, serial=SERIAL)
            serial, software = reported_identity(simulator)
        except RuntimeError as error:
            row.fail("The simulator did not start.", str(error))
            return summarize({row.test_case_id: row})
        log.append(f"Simulator {PRODUCT} ready (serial {serial}, software {software}).")
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
            return summarize({row.test_case_id: row})
        window = running.window
        wait_for_start_screen(window, log)
        bar = StatusBar(window)
        dialogs_before = len(dialogs(window, running.process_id))

        seconds, changes = connect(window, None, bar=bar)
        _, more = bar.watch(lambda texts: MESSAGE in texts, CONTENT_TIMEOUT)
        texts, _ = bar.read()
        seen_texts = {text for _, shown, _ in changes + more for text in shown}
        seen = snapshot(window)
        connects = find(seen, control_type="Button", name="Connect", shown_only=True)
        disconnects = find(seen, control_type="Button", name="Disconnect", shown_only=True)
        ports = find(seen, control_type="ComboBox", help=PORT_TOOLTIP)
        port_texts = [text for text in texts if text.startswith(f"Simulator{SEPARATOR}")]
        log.extend([
            "Status bar from pressing Connect:\n" + describe_changes(changes + more),
            f"Status bar now: {texts}. Buttons: {[item.describe() for item in connects + disconnects]}; port list: "
            f"{[item.describe() for item in ports]}.",
        ])
        checks = {
            f"\"{MESSAGE}\" is shown": MESSAGE in seen_texts,
            f"The link text is \"{LINK_TEXT}\"": seconds is not None and LINK_TEXT in texts,
            f"The port is shown as \"Simulator{SEPARATOR}<baud>\"": len(port_texts) == 1,
            "\"Disconnect\" is shown and enabled, \"Connect\" is not shown":
                len(disconnects) == 1 and disconnects[0].enabled and not connects,
            "The port list is disabled": len(ports) == 1 and not ports[0].enabled,
        }

        problems = check_locked_views(window, log)
        if problems:
            log.append("Locked view problems: " + "; ".join(problems) + ".")
        checks[f"The {len(VIEW_TITLES) - len(NO_DEVICE_VIEWS)} views that need a connection stay locked (tooltip "
               f"and window: \"{REASON}\"); the {len(NO_DEVICE_VIEWS)} others have no reason in their tooltip"] = (
            not problems)

        opened_in = open_view(window, LOGGING)
        seen = snapshot(window) if opened_in is not None else []
        starts = find(seen, control_type="Button", name="Start Log", shown_only=True)
        stops = find(seen, control_type="Button", name="Stop Log", shown_only=True)
        logging_texts = [name for name, _ in labels(seen)]
        log.append(f"{LOGGING} " + (f"seen after {opened_in:.1f} s" if opened_in is not None
                                    else f"not seen within {SLOW_VIEW_OPEN_TIMEOUT} s")
                   + f"; buttons {[item.describe() for item in starts + stops]}.")
        checks[f"{LOGGING}: \"Start Log\" is shown and enabled"] = len(starts) == 1 and starts[0].enabled
        checks[f"{LOGGING}: \"{CONNECT_FIRST}\" is not shown"] = (
            opened_in is not None and CONNECT_FIRST not in logging_texts)
        close_all_views(window)

        opened = dialogs(window, running.process_id)
        log.append(f"Dialogs before / after: {dialogs_before} / {[item.window_text() for item in opened]}.")
        checks["No dialog opened and the main window takes input"] = not opened and takes_input(window)
        gone, _ = disconnect(window, bar=bar)
        checks[f"Disconnect returns to \"{DISCONNECTED}\""] = gone is not None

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
