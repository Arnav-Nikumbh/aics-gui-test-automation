"""OCT-003: Views on OCT3-NS7700T: only Harmonisation locked (simulator).

Setup: run-simulator.ps1 for OCT3-NS7700T (10 Hz, its default software version, read from the simulator's first output
line); AICS v2 started.
Steps: connect; read every sidebar tooltip; open each of the 22 views from the sidebar (Harmonisation among them), wait
for its content, close it; disconnect.
Expected (workbook OCT-003, decision OP-12: harmonisation is not offered on this product):
  - the OCT3-NS7700T descriptor in the aics-core jar AICS runs from offers every view but Harmonisation at the
    simulator's software (its "harmonisation" capability is disabled);
  - Harmonisation's tooltip is its title, its description and "Not available on OCT3-NS7700T with firmware <x.y>.";
    its window shows "Harmonisation is not available" and that reason;
  - Pure Inertial, URFR (Orientation), Magnetic Calibration and External Aiding Simulator are available: tooltip with
    only title and description, window with content of its own (no "not available" or "Planned for milestone" text);
  - every other view opens the same way (helpers/product_views.check_views, as in GEN-010).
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
from Frame_Work_AICS2.helpers.product_views import check_views, locked_views, unavailable_title
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import reported_identity, start_simulator, stop_simulator

PRODUCT = "OCT3-NS7700T"
LOCKED = "Harmonisation"
AVAILABLE = ("Pure Inertial", "URFR (Orientation)", "Magnetic Calibration", "External Aiding Simulator")


def main():
    row = Row(
        "OCT-003",
        "Views on OCT3-NS7700T: only Harmonisation locked",
        f"Every view opens on {PRODUCT} except {LOCKED}, whose tooltip and window say \"Not available on {PRODUCT} "
        f"with firmware <x.y>.\"; {', '.join(AVAILABLE)} are available.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    try:
        try:
            simulator = start_simulator(PRODUCT)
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
        seconds, _ = connect(window, PRODUCT, bar=bar)
        if seconds is None:
            row.fail(f"\"{connected_text(PRODUCT)}\" not seen.", "\n\n".join(log))
            return summarize({row.test_case_id: row})
        log.append(f"\"{connected_text(PRODUCT)}\" {seconds:.2f} s after Connect.")

        descriptor = products()[PRODUCT]
        harmonisation = descriptor.get("capabilities", {}).get("harmonisation", {})
        log.append(f"Descriptor capability \"harmonisation\": enabled {harmonisation.get('enabled')}, notes "
                   f"\"{harmonisation.get('notes', '')}\".")
        reason = f"Not available on {PRODUCT} with firmware {software}."
        per_view = {}
        checks = {
            f"The {PRODUCT} descriptor offers every view but {LOCKED} at software {software}":
                sorted(locked_views(descriptor, software)) == [LOCKED],
        }
        checks.update(check_views(window, descriptor, software, log, per_view))

        locked = per_view[LOCKED]
        log.append(f"{LOCKED}: tooltip {locked['tooltip']}; window texts {locked['shown']}.")
        checks[f"{LOCKED}'s tooltip is its title, its description and \"{reason}\""] = (
            len(locked["tooltip"]) == 3 and locked["tooltip"][-1] == reason)
        checks[f"{LOCKED} opens showing \"{unavailable_title(LOCKED)}\" and \"{reason}\""] = (
            not locked["problems"] and {unavailable_title(LOCKED), reason} <= set(locked["shown"]))
        for view in AVAILABLE:
            result = per_view[view]
            log.append(f"{view}: tooltip {result['tooltip']}; window texts {result['shown'][:8]}"
                       + (f"; problems {result['problems']}." if result["problems"] else "."))
            checks[f"{view} is available: tooltip with only title and description, window with content of its own"] = (
                not result["problems"] and len(result["tooltip"]) == 2 and bool(result["shown"]))

        disconnect(window, bar=bar)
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
