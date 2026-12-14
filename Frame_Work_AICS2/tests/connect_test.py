"""GEN-011: Connect - progress messages and connected state, for every product on the simulator.

Setup: AICS v2 started once, disconnected, the port list on "Device simulator (127.0.0.1:47001)". For each product
(OCT3-NS7700T first, then PLX2-NS10, PLX3-N, OCT2-NS7300D-01A, OCT3-NS7710-HP): start run-simulator.ps1 for it
(10 Hz), press Connect, watch the status bar, read the top bar, watch the status bar 8 s more, press Disconnect, stop
the simulator.
Expected per product (helpers/connect_checks.py; texts from Session, ConnectionService and StatusBar):
  - "Connected · <product>" within 30 s;
  - the messages seen are expected ones in their order: "Opening Simulator (127.0.0.1:47001)...", "Searching for
    device at <baud> baud (n of 6)...", "Device detected at <baud> baud", "Reading firmware information...",
    "<product> detected at <baud> baud"; the last one seen is "<product> detected at <baud> baud";
  - the port reads "Simulator · <baud>" with the same baud; "Disconnect" replaces "Connect"; the port list is disabled;
  - the search progress bar is not shown before Connect nor 0.3 s after "Connected";
  - the final message is gone 4-6.5 s after "Connected" (5 s in StatusBar), the link text and port staying.
Measurement limit: a status bar read takes about 0.05-0.1 s and the simulator answers within 0.3 s, so messages shown
for less than one read (always "Opening ...", often others) cannot be seen; the report lists which were seen and the
test does not fail a message it could not see. UIA change events were tried and arrive late and incomplete.
Side effects: none on a device (simulator only); the simulator's last baud is remembered by AICS (Preferences).
If AICS2_ROOT is not set, run-app.ps1 or run-simulator.ps1 fails, AICS is already open, or the simulator port is in
use, the row fails with the reason.
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connect_checks import connect_and_check
from Frame_Work_AICS2.helpers.connection import DISCONNECT_TIMEOUT, StatusBar, disconnect
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator

PRODUCTS = ("OCT3-NS7700T", "PLX2-NS10", "PLX3-N", "OCT2-NS7300D-01A", "OCT3-NS7710-HP")


def main():
    row = Row(
        "GEN-011",
        "Connect: progress messages and connected state",
        "For every product on the simulator: \"Connected · <product>\" within 30 s; the progress messages seen are in "
        "the order Opening, Searching for device at <baud> baud (n of 6), Device detected at <baud> baud, Reading "
        "firmware information, <product> detected at <baud> baud; port \"Simulator · <baud>\"; \"Disconnect\" "
        "replaces \"Connect\"; port list disabled; search progress bar only while connecting; the final message "
        "gone after about 5 s.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    all_checks, failed_products, summaries = {}, [], []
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
            bar = StatusBar(window)
            for product in PRODUCTS:
                try:
                    simulator = start_simulator(product)
                except RuntimeError as error:
                    all_checks[f"{product}: the simulator starts"] = False
                    log.append(f"{product}: the simulator did not start: {error}")
                    failed_products.append(product)
                    continue
                log.append(f"{product}: simulator ready {simulator.start_seconds:.1f} s after start "
                           f"(output: {simulator.output_path.name}).")
                checks, details, summary = connect_and_check(window, bar, product)
                all_checks.update(checks)
                log.extend(details)
                summaries.append(summary)
                if not all(checks.values()):
                    failed_products.append(product)
                try:
                    seconds, _ = disconnect(window, bar=bar)
                    log.append(f"{product}: disconnected after " + (f"{seconds:.2f} s." if seconds is not None
                                                                    else f"more than {DISCONNECT_TIMEOUT} s."))
                except RuntimeError as error:
                    log.append(f"{product}: could not disconnect: {error}")
                stopped = stop_simulator(simulator)
                simulator = None
                if not stopped:
                    log.append(f"{product}: the simulator port was still open 10 s after stopping it.")
            passed, text = report_checks(all_checks, summaries)
            log.append(text)
            row.finish(passed, "\n\n".join(log))
            if failed_products:
                row.remarks = "Failed for: " + ", ".join(failed_products)
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        row.fail("Test did not complete.", "\n\n".join(log + [fatal_error]))
    finally:
        try:
            write_rows({row.test_case_id: row}, fatal_error)
        finally:
            close_app(running)
            stop_simulator(simulator)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
