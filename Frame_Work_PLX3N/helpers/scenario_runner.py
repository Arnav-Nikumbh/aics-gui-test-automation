"""Shared skeleton for the hardware tests that run one scenario per port / method.

A test file defines its report rows and scenarios and gives ``run_scenarios`` a
function that runs one scenario. This module launches the GUI once, fails the
rows of a port that is not connected with "<port> port not connected", keeps
going after a failed scenario, and writes every row to the report at the end.
``run_paired_scenarios`` does the same with two GUIs, RS232 and USB at the same time.
"""

from dataclasses import dataclass, field

from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers import hw_config
from Frame_Work_PLX3N.helpers.dual_gui import Gui, close_guis, launch_two_guis
from Frame_Work_PLX3N.helpers.launch_app import launch_app
from Frame_Work_PLX3N.helpers.report_helper import TestReport


VIA_NAME = {"file": "File menu", "button": "Toolbar"}


@dataclass
class Row:
    test_case_id: str
    name: str
    expected_output: str
    passed: bool = False
    output: str = ""
    remarks: str = "Test did not complete."
    done: bool = False

    def finish(self, passed, output):
        self.passed = passed
        self.output = output
        self.remarks = "Passed." if passed else "At least one check failed."
        self.done = True

    def fail(self, remarks, output=""):
        self.passed = False
        self.output = output
        self.remarks = remarks
        self.done = True


@dataclass
class Scenario:
    port_label: str  # "RS232" or "USB"
    title: str  # printed when the scenario starts
    rows: list  # the report Rows this scenario fills
    options: dict = field(default_factory=dict)  # passed to run_scenario as keywords


def resolve_ports():
    """Return ``{label: (port, problem)}``; a port that cannot be used has a problem text."""
    resolved = {}
    for label, getter in (("RS232", hw_config.get_rs232_port), ("USB", hw_config.get_usb_port)):
        try:
            resolved[label] = (getter(), None)
        except RuntimeError as error:
            resolved[label] = (None, str(error))
    return resolved


def _kill(app):
    try:
        app.kill()
    except Exception:
        pass


def ensure_ports_selected():
    """Open the port selection window if no ports were selected yet.

    Returns False (after saying so) if the user closed it without submitting.
    """
    if hw_config.load_selected_ports() is None:
        from Frame_Work_PLX3N.tools.select_ports import select_ports

        if not select_ports():
            print("No ports selected. Nothing was run.", flush=True)
            return False
    return True


def write_rows(rows, fatal_error=None):
    """Write every row (a dict by id) to the report, in id order.

    Rows that never finished get ``fatal_error`` appended to their output.
    """
    report = TestReport()
    for row_id in sorted(rows):
        row = rows[row_id]
        output = row.output
        if not row.done and fatal_error:
            output = f"{output}\n{fatal_error}".strip()
        report.add_result(
            test_case_id=row.test_case_id,
            name=row.name,
            passed=row.passed,
            output=output,
            remarks=row.remarks,
            expected_output=row.expected_output,
        )


def summarize(rows):
    """Print how many rows passed; return the exit code (0 if all passed)."""
    failed = [row_id for row_id in sorted(rows) if not rows[row_id].passed]
    print(f"\n{len(rows) - len(failed)} of {len(rows)} rows passed.", flush=True)
    if failed:
        print("Failed rows: " + ", ".join(failed), flush=True)
    return 1 if failed else 0


@dataclass
class Entry:
    """One port's part of a round: its GUI, its port name and its scenario."""

    gui: object  # dual_gui.Gui
    port: str
    scenario: Scenario


def _launch_for(count):
    """The GUIs for ``count`` usable ports: left (RS232) and right (USB), or one GUI for a single port."""
    if count == 2:
        return launch_two_guis()
    app, window = launch_app()
    return (Gui("only", app, window),)


def run_paired_scenarios(rows, scenarios, run_round):
    """Like ``run_scenarios``, but the RS232 and the USB scenarios run at the same time in two GUIs.

    The left GUI is on RS232 and the right one on USB; both are launched once. The n-th RS232
    scenario and the n-th USB scenario form round n, and ``run_round(entries)`` runs it with one
    ``Entry`` per port (it must fill every entry's rows with ``Row.finish`` / ``Row.fail``; an
    exception fails the rows it left open and the next round is tried). A port that is not
    selected or not present fails its scenarios' rows with "<port> port not connected."; the
    rounds of the other port then run alone, in one GUI. Returns the exit code.
    """
    if not ensure_ports_selected():
        return 1

    guis = ()
    fatal_error = None
    try:
        ports = resolve_ports()
        usable = {}  # label -> (port, its scenarios); RS232 first, so it gets the left GUI
        for label in ("RS232", "USB"):
            label_scenarios = [scenario for scenario in scenarios if scenario.port_label == label]
            port, problem = ports[label]
            if problem is not None:
                print(f"[FAIL] {problem}", flush=True)
                for scenario in label_scenarios:
                    for row in scenario.rows:
                        row.fail(f"{label} port not connected.", problem)
            else:
                usable[label] = (port, label_scenarios)

        if usable:
            guis = _launch_for(len(usable))
            gui_of = dict(zip(usable, guis))
            for number in range(max(len(label_scenarios) for _, label_scenarios in usable.values())):
                entries = [
                    Entry(gui_of[label], port, label_scenarios[number])
                    for label, (port, label_scenarios) in usable.items()
                    if number < len(label_scenarios)
                ]
                print(
                    f"\n[INFO] Round {number + 1}: "
                    + "; ".join(f"{e.scenario.port_label} ({e.port}): {e.scenario.title}" for e in entries)
                    + ".",
                    flush=True,
                )
                try:
                    run_round(entries)
                except Exception as error:
                    error_line = f"{type(error).__name__}: {error}"
                    print(f"[ERROR] {error_line}", flush=True)
                    for entry in entries:
                        for row in entry.scenario.rows:
                            if not row.done:
                                row.fail("Scenario did not complete.", error_line)
                        try:
                            checks.ensure_disconnected(entry.gui.window, entry.gui.controls)
                        except Exception:
                            pass
    except BaseException as error:
        fatal_error = f"{type(error).__name__}: {error}"
        raise
    finally:
        try:
            write_rows(rows, fatal_error)
        finally:
            close_guis(*guis)

    return summarize(rows)


def run_scenarios(rows, scenarios, run_scenario, fresh_gui=False):
    """Run every scenario and write all ``rows`` (a dict by id) to the report.

    ``run_scenario(window, controls, port, scenario_rows, **scenario.options)``
    must fill its rows with ``Row.finish`` / ``Row.fail``. The GUI is launched
    once for all scenarios, or anew for each one when ``fresh_gui`` is True (for
    tests that close the GUI; the scenario reaches its process as ``window.app``).
    Returns the exit code.
    """
    if not ensure_ports_selected():
        return 1

    app = None
    fatal_error = None
    try:
        ports = resolve_ports()
        window = controls = None
        for scenario in scenarios:
            port, problem = ports[scenario.port_label]
            if problem is not None:
                print(f"[FAIL] {problem}", flush=True)
                for row in scenario.rows:
                    row.fail(f"{scenario.port_label} port not connected.", problem)
                continue

            print(f"\n[INFO] {scenario.port_label} ({port}): {scenario.title}.", flush=True)
            try:
                if window is None:
                    app, window = launch_app()
                    controls = checks.find_status_controls(window)
                run_scenario(window, controls, port, scenario.rows, **scenario.options)
            except Exception as error:
                error_line = f"{type(error).__name__}: {error}"
                print(f"[ERROR] {error_line}", flush=True)
                for row in scenario.rows:
                    if not row.done:
                        row.fail("Scenario did not complete.", error_line)
                if window is None:
                    raise
                if not fresh_gui:
                    try:
                        checks.ensure_disconnected(window, controls)
                    except Exception:
                        pass
            finally:
                if fresh_gui and app is not None:
                    _kill(app)
                    app = window = controls = None
    except BaseException as error:
        fatal_error = f"{type(error).__name__}: {error}"
        raise
    finally:
        try:
            write_rows(rows, fatal_error)
        finally:
            if app is not None:
                _kill(app)

    return summarize(rows)
