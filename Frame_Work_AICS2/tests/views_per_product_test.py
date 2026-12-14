"""GEN-010: Every view opens after connecting, per product (simulator).

Setup: AICS v2 started once. For each product in turn (OCT3-NS7700T, PLX2-NS10, PLX3-N, OCT2-NS7300D-01A,
OCT3-NS7710-HP): run-simulator.ps1 for it (10 Hz, its default software version, read from the simulator's first output
line). For the first product only, before connecting: open Cockpit from the sidebar; it shows "Cockpit is not
available" and "Connect a supported device first."; leave it open.
Steps per product: connect; (first product) wait for the open Cockpit window to be rebuilt, then close it; read every
sidebar tooltip; open each of the 22 views from the sidebar, wait for its content, close it; disconnect; stop the
simulator.
Expected (helpers/product_views.py):
  - the Cockpit window opened before connecting stays open and loses "Cockpit is not available" (it is rebuilt with
    its real content: WorkArea.refreshUnavailableViews);
  - the locked views come from the product's descriptor capabilities (not hard-coded); at the simulator's default
    software: OCT3-NS7700T Harmonisation; PLX2-NS10 Pure Inertial and Harmonisation; the others none (workbook);
  - a locked view's tooltip ends with, and its window shows, "Not available on <product> with firmware <x.y>." and
    "<view> is not available"; every other view opens with content of its own (texts not on the main window before),
    without a "not available" or "Planned for milestone" text, and its tooltip has only title and description.
Side effects: none (simulator only).
"""

import sys
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.build_files import products
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import StatusBar, connect, connected_text, disconnect
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.product_views import check_views, unavailable_title
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import reported_identity, start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.ui_find import wait_until
from Frame_Work_AICS2.helpers.views import close_all_views, open_view, view_window_titles, window_texts

PRODUCTS = ("OCT3-NS7700T", "PLX2-NS10", "PLX3-N", "OCT2-NS7300D-01A", "OCT3-NS7710-HP")
EARLY_VIEW = "Cockpit"
NOT_CONNECTED = "Connect a supported device first."
REBUILD_TIMEOUT = 5  # s: from "Connected" to the early view losing its "not available" panel


def main():
    row = Row(
        "GEN-010",
        "Every view opens after connecting (per product)",
        f"{EARLY_VIEW} opened before connecting is rebuilt once connected; for every product every view opens; the "
        "views its descriptor does not offer show \"Not available on <product> with firmware <x.y>.\" (tooltip and "
        "window), the others show their content.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    all_checks, failed = {}, []
    descriptors = products()
    try:
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
        else:
            window = running.window
            wait_for_start_screen(window, log)
            bar = StatusBar(window)
            for index, product in enumerate(PRODUCTS):
                checks = {}
                try:
                    simulator = start_simulator(product)
                    serial, software = reported_identity(simulator)
                except RuntimeError as error:
                    all_checks[f"{product}: the simulator starts"] = False
                    log.append(f"{product}: {error}")
                    failed.append(product)
                    stop_simulator(simulator)
                    simulator = None
                    continue
                log.append(f"{product}: simulator ready (serial {serial}, software {software}).")
                if index == 0:
                    opened = open_view(window, EARLY_VIEW)
                    early_texts = window_texts(window)
                    checks[f"Before connecting, {EARLY_VIEW} opens with \"{unavailable_title(EARLY_VIEW)}\" and "
                           f"\"{NOT_CONNECTED}\""] = (opened is not None and unavailable_title(EARLY_VIEW) in
                                                    early_texts and NOT_CONNECTED in early_texts)
                seconds, _ = connect(window, product, bar=bar)
                checks[f"{product}: \"{connected_text(product)}\""] = seconds is not None
                if seconds is None:
                    all_checks.update(checks)
                    failed.append(product)
                    log.append(f"{product}: not connected.")
                    stop_simulator(simulator)
                    simulator = None
                    continue
                if index == 0:
                    rebuilt = wait_until(lambda: unavailable_title(EARLY_VIEW) not in window_texts(window),
                                         REBUILD_TIMEOUT)
                    titles = view_window_titles(window)
                    log.append(f"{EARLY_VIEW} after connecting: view windows {titles}; \"not available\" "
                               + ("gone." if rebuilt else f"still shown after {REBUILD_TIMEOUT} s."))
                    checks[f"The {EARLY_VIEW} window stays open and is rebuilt (\"{unavailable_title(EARLY_VIEW)}\" "
                           f"gone within {REBUILD_TIMEOUT} s)"] = bool(rebuilt) and titles == [EARLY_VIEW]
                    close_all_views(window)
                checks.update(check_views(window, descriptors[product], software, log))
                all_checks.update(checks)
                if not all(checks.values()):
                    failed.append(product)
                disconnect(window, bar=bar)
                stop_simulator(simulator)
                simulator = None
            passed, text = report_checks(all_checks, [])
            log.append(text)
            row.finish(passed, "\n\n".join(log))
            if failed:
                row.remarks = "Failed for: " + ", ".join(failed)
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
