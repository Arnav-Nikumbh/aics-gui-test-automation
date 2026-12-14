"""OCT-001: Connect identifies OCT3-NS7700T (simulator).

Setup: run-simulator.ps1 -Product OCT3-NS7700T (10 Hz, the simulator's default serial number: the product's first
serial prefix + "000001"), AICS v2 started, disconnected.
Steps: press Connect, watch the status bar (helpers/connect_checks.py, the same checks as GEN-011), open Product Info.
Expected:
  - "OCT3-NS7700T detected at <baud> baud" is the last message; link text "Connected · OCT3-NS7700T"; port
    "Simulator · <baud>"; "Disconnect" replaces "Connect"; port list disabled; the final message gone after ~5 s;
  - Product Info shows MODEL "OCT3-NS7700T" and a serial number starting with the product's serial prefix from its
    descriptor (19029 for OCT3-NS7700T: AICS identifies the product by that prefix).
Not checked here (hardware only): the factory baud 460800 (the simulator answers at the first baud tried).
Side effects: none (simulator only). If the simulator or AICS does not start, the row fails with the reason.
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.build_files import products
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connect_checks import connect_and_check
from Frame_Work_AICS2.helpers.connection import StatusBar
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.product_info import MODEL, VIEW, wait_for_product_info
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.views import VIEW_OPEN_TIMEOUT, open_view

PRODUCT = "OCT3-NS7700T"


def main():
    row = Row(
        "OCT-001",
        "Connect identifies OCT3-NS7700T",
        f"\"{PRODUCT} detected at <baud> baud\"; link text \"Connected · {PRODUCT}\"; port \"Simulator · <baud>\"; "
        f"Product Info shows MODEL \"{PRODUCT}\" and a serial number starting with the product's serial prefix "
        "(19029).",
    )
    running, simulator, log, fatal_error = None, None, [], None
    try:
        try:
            simulator = start_simulator(PRODUCT)
            running = launch_app()
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start.", str(error))
        else:
            window = running.window
            log.append(f"Simulator ready after {simulator.start_seconds:.1f} s; window \"{window.window_text()}\" "
                       f"ready {running.start_seconds:.1f} s after launch.")
            wait_for_start_screen(window, log)
            prefixes = products()[PRODUCT]["identity"]["serialPrefixes"]
            checks, details, summary = connect_and_check(window, StatusBar(window), PRODUCT)
            log.extend(details)
            opened_in = open_view(window, VIEW)
            info = wait_for_product_info(window) if opened_in is not None else {}
            log.append(f"{VIEW} " + (f"opened in {opened_in:.1f} s" if opened_in is not None
                                     else f"not open within {VIEW_OPEN_TIMEOUT} s") + f"; it shows {info}.")
            serial = info.get("Serial number", "")
            checks[f"{VIEW} shows MODEL \"{PRODUCT}\""] = info.get(MODEL) == PRODUCT
            checks[f"The serial number starts with the descriptor's serial prefix {prefixes}"] = (
                any(serial.startswith(prefix) for prefix in prefixes))
            passed, text = report_checks(checks, [summary, f"Serial number shown: \"{serial}\"."])
            log.append(text)
            row.finish(passed, "\n\n".join(log))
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
