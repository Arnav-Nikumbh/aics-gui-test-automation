"""HW-013..HW-016: Disconnect the PLX3N while the GUI is still connecting.

Two GUIs side by side, the left one on the RS232 port and the right one on the USB
port, run four scenarios in two rounds, one report row each: RS232 and USB, each
connected from the File menu and from the toolbar icon. In a round both GUIs connect
the same way at the same time (the clicks one after the other, the connections
together). After its own random 10 to 20 status-bar message changes of the settings
retrieval, each GUI has the toolbar Disconnect button clicked. Settings retrieval
must stop and the status bar must show 'Device disconnected.' and keep showing it.
A port that is not selected or not present fails its row with "<port> port not
connected"; the other port then runs alone in one GUI.
"""

import random
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.dual_gui import start_connections
from Frame_Work_PLX3N.helpers.scenario_runner import VIA_NAME, Row, Scenario, run_paired_scenarios


# (port, connect via); each scenario owns the row HW-013 + its position. The n-th RS232
# and the n-th USB scenario run together (round 1: File menu, round 2: toolbar).
SCENARIOS = (
    ("RS232", "file"),
    ("RS232", "button"),
    ("USB", "file"),
    ("USB", "button"),
)
# Disconnect after this many status-bar message changes, chosen at random each time.
MIN_CHANGES, MAX_CHANGES = 10, 20
WATCH_TIMEOUT = 60  # seconds for every GUI to reach its planned number of changes
POLL = 0.05

EXPECTED = (
    "Power on the PLX3N and connect it to the PC. Open two GUIs side by side (left on the RS232 "
    "port, right on the USB port) and connect both at the same time, this GUI to the {port} port "
    "from the {via}. While the settings are being fetched (after a random 10 to 20 status "
    "message changes), click the Disconnect button in the toolbar. Settings retrieval stops and "
    "the status bar shows 'Device disconnected.' (and keeps showing it), with a grey indicator."
)


def build():
    """Return ``(rows, scenarios)``: the four rows by id, and the four scenarios."""
    rows, scenarios = {}, []
    for number, (port, connect_via) in enumerate(SCENARIOS):
        row = Row(
            f"HW-{13 + number:03d}",
            f"Disconnect while the device is in connecting phase - {port} via {VIA_NAME[connect_via]}",
            EXPECTED.format(port=port, via=VIA_NAME[connect_via]),
        )
        rows[row.test_case_id] = row
        scenarios.append(
            Scenario(
                port,
                f"connect from {VIA_NAME[connect_via]}, disconnect from the Toolbar mid-connection",
                [row],
                {"connect_via": connect_via},
            )
        )
    return rows, scenarios


def _history(seen):
    return "\n".join(f"+{at:5.2f}s status {number}: {text}" for number, (at, text) in enumerate(seen, 1))


@dataclass
class Watch:
    """One GUI's connection while it is watched for its planned number of status changes."""

    entry: object
    initial_status: str
    wanted: int
    plan: str
    seen: list = field(default_factory=list)  # (seconds, text) of every status change
    last: str = None  # the status text read last (the initial one until the first change)
    outcome: str = None  # None while waiting; then "clicked", "finished" or "refused"
    clicked: str = ""

    def __post_init__(self):
        self.last = self.initial_status

    @property
    def row(self):
        return self.entry.scenario.rows[0]


def _click_disconnect(watch, status):
    """Click the toolbar Disconnect button of the GUI that has just reached its planned status change."""
    watch.clicked = f"{watch.plan}\n{_history(watch.seen)}\nDisconnect clicked at status: {status}"
    print(f"{watch.entry.gui.name} GUI: {watch.clicked}", flush=True)
    try:
        checks.disconnect_device(watch.entry.gui.window, "button")
    except RuntimeError as error:
        watch.row.fail("Disconnect was not possible while connecting.", f"{watch.clicked}\n{error}")
        watch.outcome = "refused"
    else:
        watch.outcome = "clicked"


def watch_and_disconnect(watches):
    """Poll every GUI's status bar; click Disconnect in each as soon as it has seen its planned changes.

    The GUIs connect at the same time but there is one mouse, so the clicks come one after the other,
    each when its own GUI is due. A GUI whose connection ends first, or whose status stops changing,
    is left with ``outcome`` None or "finished" (the row fails in ``run_round``).
    """
    start = time.monotonic()
    while time.monotonic() - start < WATCH_TIMEOUT and any(watch.outcome is None for watch in watches):
        for watch in watches:
            if watch.outcome is not None:
                continue
            status = checks.get_field_text(watch.entry.gui.controls, "device_status")
            if not status or status == watch.last:
                continue
            watch.last = status
            watch.seen.append((time.monotonic() - start, status))
            if status.casefold() in checks.TERMINAL_STATUSES:
                watch.outcome = "finished"
            elif len(watch.seen) >= watch.wanted:
                _click_disconnect(watch, status)
        time.sleep(POLL)


def run_round(entries):
    """Connect every entry's GUI at the same time and disconnect each one mid-connection."""
    for entry in entries:
        checks.bring_to_front(entry.gui.window)
        checks.ensure_disconnected(entry.gui.window, entry.gui.controls)

    watches = []
    initial_statuses = [
        start_connections([(entry.gui, entry.port)], entry.scenario.options["connect_via"])[0] for entry in entries
    ]
    for entry, initial_status in zip(entries, initial_statuses):
        wanted = random.randint(MIN_CHANGES, MAX_CHANGES)
        plan = f"Disconnect planned after {wanted} status message changes ({MIN_CHANGES}..{MAX_CHANGES})."
        print(f"{entry.gui.name} GUI: {plan}", flush=True)
        watches.append(Watch(entry, initial_status, wanted, plan))

    watch_and_disconnect(watches)

    stopped_checks = []
    for watch in watches:
        if watch.outcome == "clicked":
            stopped_checks.append(watch)
        elif watch.outcome != "refused":
            if not watch.seen:
                remarks = "The connection did not start."
            elif watch.outcome == "finished":
                remarks = "The connection finished before it could be interrupted."
            else:
                remarks = "The status stopped changing before the planned disconnect."
            watch.row.fail(
                remarks, f"{watch.plan}\n{len(watch.seen)} status change(s) were seen.\n{_history(watch.seen)}"
            )
        if watch.outcome != "clicked":
            checks.ensure_disconnected(watch.entry.gui.window, watch.entry.gui.controls)

    disconnected = [
        checks.check_disconnected(watch.entry.gui.window, watch.entry.gui.controls) for watch in stopped_checks
    ]
    stopped = checks.check_retrievals_stopped(
        [(watch.entry.gui.window, watch.entry.gui.controls) for watch in stopped_checks]
    )
    for watch, (disconnected_passed, disconnected_output), (stopped_passed, stopped_output) in zip(
        stopped_checks, disconnected, stopped
    ):
        watch.row.finish(
            disconnected_passed and stopped_passed,
            f"{watch.clicked}\n{disconnected_output}\n{stopped_output}",
        )


def main():
    rows, scenarios = build()
    return run_paired_scenarios(rows, scenarios, run_round)


if __name__ == "__main__":
    raise SystemExit(main())
