"""GEN-023: Features that depend on the firmware version (simulator).

Setup: the version limits come from the descriptors in the aics-core jar AICS runs from: every view capability
(view_catalog.VIEW_CAPABILITY) with a minSw or maxSw. They must be the ones the workbook names (PLX3-N Harmonisation
1.1, OCT2-NS7300D-01A Harmonisation 2.5, OCT3-NS7710-HP Harmonisation 1.1). AICS v2 started once.
Steps per limit: the simulator for that product started with --sw just outside the limit (below minSw: minor - 1,
e.g. 1.0 for 1.1; above maxSw: minor + 1), then at the limit itself; each time: connect; read the view's sidebar
tooltip; open the view; close it; disconnect; stop the simulator.
Expected (ProductDescriptor.Capability.isAvailableOn, SwVersion.isWithin: both limits inclusive;
ViewCatalog.unavailableReason; helpers/product_views.check_view):
  - outside the limit the view is locked: its tooltip ends with, and its window shows, "Not available on <product> with
    firmware <x.y>." and "<view> is not available";
  - at the limit it is available: tooltip with only title and description, window with content of its own.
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
from Frame_Work_AICS2.helpers.connection import StatusBar, connect, disconnect
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.product_views import check_view, sidebar_tooltips
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import reported_identity, start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.view_catalog import VIEW_CAPABILITY
from Frame_Work_AICS2.helpers.views import window_texts

# The limits the workbook names: (product, view, minSw).
WORKBOOK_LIMITS = {
    ("PLX3-N", "Harmonisation", "1.1"),
    ("OCT2-NS7300D-01A", "Harmonisation", "2.5"),
    ("OCT3-NS7710-HP", "Harmonisation", "1.1"),
}


def version_limits(descriptors):
    """[(product, view, minSw or None, maxSw or None)] of every view capability with a software limit."""
    limits = []
    for product, descriptor in descriptors.items():
        capabilities = descriptor.get("capabilities", {})
        for view, capability in VIEW_CAPABILITY.items():
            found = capabilities.get(capability)
            if found and found.get("enabled") and (found.get("minSw") or found.get("maxSw")):
                limits.append((product, view, found.get("minSw"), found.get("maxSw")))
    return limits


def next_minor(version, step):
    """The version ``step`` minor versions away ("1.1", -1 -> "1.0"; "2.5", +1 -> "2.6")."""
    major, minor = (int(part) for part in version.split(".")[:2])
    minor += step
    if minor < 0:
        raise ValueError(f"No version just below {version}")
    return f"{major}.{minor}"


def runs_for(limits):
    """[(product, view, software, locked)]: just outside each limit (locked) and at it (available)."""
    runs = []
    for product, view, minimum, maximum in limits:
        if minimum:
            runs += [(product, view, next_minor(minimum, -1), True), (product, view, minimum, False)]
        if maximum:
            runs += [(product, view, maximum, False), (product, view, next_minor(maximum, +1), True)]
    return runs


def main():
    row = Row(
        "GEN-023",
        "Features that depend on the firmware version",
        "Below a view's minimum software version (and above its maximum) the view is locked with \"Not available on "
        "<product> with firmware <x.y>.\"; at the limit it opens. Limits from the descriptors: PLX3-N, "
        "OCT3-NS7710-HP Harmonisation 1.1; OCT2-NS7300D-01A Harmonisation 2.5.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    checks, failed = {}, []
    try:
        limits = version_limits(products())
        log.append(f"View version limits in the descriptors: {limits}.")
        checks["The descriptors' view version limits are the ones the workbook names"] = (
            {(product, view, minimum) for product, view, minimum, maximum in limits if not maximum}
            == WORKBOOK_LIMITS and all(not maximum for *_, maximum in limits))
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
            return summarize({row.test_case_id: row})
        window = running.window
        wait_for_start_screen(window, log)
        bar = StatusBar(window)
        for product, view, software, locked in runs_for(limits):
            label = f"{product} {software}"
            reason = f"Not available on {product} with firmware {software}." if locked else None
            try:
                simulator = start_simulator(product, software=software)
                _, reported = reported_identity(simulator)
            except RuntimeError as error:
                checks[f"{label}: the simulator starts"] = False
                log.append(f"{label}: {error}")
                failed.append(label)
                stop_simulator(simulator)
                simulator = None
                continue
            seconds, _ = connect(window, product, bar=bar)
            ok = reported == software and seconds is not None
            if ok:
                before = set(window_texts(window))
                result = check_view(window, view, reason, sidebar_tooltips(window).get(view, ""), before)
                problems = result["tooltip_problems"] + result["view_problems"]
                log.append(f"{label}: {view} tooltip {result['tooltip']}; window texts {result['shown'][:8]}"
                           + (f"; problems {problems}." if problems else "."))
                ok = not problems
                disconnect(window, bar=bar)
            else:
                log.append(f"{label}: simulator reports software {reported}; connected: {seconds is not None}.")
            name = (f"{label}: {view} is locked with \"{reason}\" (tooltip and window)" if locked else
                    f"{label}: {view} is available (tooltip without reason, window with content)")
            checks[name] = ok
            if not ok:
                failed.append(label)
            stop_simulator(simulator)
            simulator = None
        passed, text = report_checks(checks, [])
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
