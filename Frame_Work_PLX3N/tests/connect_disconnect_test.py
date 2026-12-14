"""HW-001..HW-012: Connect, Connection Progress and Disconnect with the real PLX3N.

Two GUIs side by side, the left one on the RS232 port and the right one on the USB
port, run four scenarios in two rounds: RS232 and USB, each connected from the File
menu and from the toolbar icon. In a round both GUIs connect the same way at the
same time (the clicks one after the other, the connections together), then are
disconnected one after the other, each the way its scenario says. Every scenario
writes three report rows (Connect Button Test, Connection Progress Status Test,
Disconnect Button Test). A port that is not selected or not present fails its three
rows with "<port> port not connected"; the other port then runs alone in one GUI.
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.dual_gui import start_connections
from Frame_Work_PLX3N.helpers.scenario_runner import VIA_NAME, Row, Scenario, run_paired_scenarios


# (port, connect via, disconnect via). The scenario at position n (0..3) owns the
# rows HW-00(1+n) connect, HW-00(5+n) progress and HW-0(09+n) disconnect. The n-th
# RS232 and the n-th USB scenario run together (round 1: File menu, round 2: toolbar).
SCENARIOS = (
    ("RS232", "file", "file"),
    ("RS232", "button", "button"),
    ("USB", "file", "button"),
    ("USB", "button", "file"),
)

CONNECT_EXPECTED = (
    "Power on the PLX3N and connect it to the PC. Open two GUIs side by side (left on the RS232 "
    "port, right on the USB port) and connect both at the same time, this GUI to the port from "
    "{how}. The device connects, the Disconnect button is enabled, and the status bar shows "
    "'All settings retrieved.', the DUT name, the COM port, the baud rate, the copyright "
    "information, the date and time, and a green indicator."
)
PROGRESS_EXPECTED = (
    "With the RS232 and USB GUIs connecting at the same time, connect to the port from {how}. "
    "Connection progress messages are shown in the status bar while the connection is made, "
    "ending with 'All settings retrieved.'."
)
DISCONNECT_EXPECTED = (
    "With the RS232 and USB GUIs connecting at the same time, connect to the port from "
    "{connect}, then disconnect from {disconnect}. The device "
    "disconnects, the Connect button is enabled, and the status bar shows 'Device "
    "disconnected.', the copyright information, the date and time, and a grey indicator."
)


def build():
    """Return ``(rows, scenarios)``: all 12 rows by id, and the four scenarios."""
    rows, scenarios = {}, []
    for number, (port, connect_via, disconnect_via) in enumerate(SCENARIOS):
        how = f"{port} via {VIA_NAME[connect_via]}"
        where = f"the {VIA_NAME[connect_via]} ({port} port)"
        connect_id, progress_id, disconnect_id = (
            f"HW-{first + number:03d}" for first in (1, 5, 9)
        )
        scenario_rows = [
            Row(connect_id, f"Connect Button Test - {how}", CONNECT_EXPECTED.format(how=where)),
            Row(
                progress_id,
                f"Connection Progress Status Test - {how}",
                PROGRESS_EXPECTED.format(how=where),
            ),
            Row(
                disconnect_id,
                f"Disconnect Button Test - {port} - {VIA_NAME[connect_via]}",
                DISCONNECT_EXPECTED.format(
                    connect=where, disconnect=f"the {VIA_NAME[disconnect_via]}"
                ),
            ),
        ]
        rows.update({row.test_case_id: row for row in scenario_rows})
        scenarios.append(
            Scenario(
                port,
                f"connect from {VIA_NAME[connect_via]}, disconnect from {VIA_NAME[disconnect_via]}",
                scenario_rows,
                {"connect_via": connect_via, "disconnect_via": disconnect_via},
            )
        )
    return rows, scenarios


def run_round(entries):
    """Connect every entry's GUI at the same time, check each, then disconnect them one after the other."""
    for entry in entries:
        checks.bring_to_front(entry.gui.window)
        checks.ensure_disconnected(entry.gui.window, entry.gui.controls)

    initial_statuses = [
        start_connections([(entry.gui, entry.port)], entry.scenario.options["connect_via"])[0] for entry in entries
    ]
    results = checks.watch_connections(
        [(entry.gui.controls, initial) for entry, initial in zip(entries, initial_statuses)]
    )

    for entry, initial_status, (final_status, seen) in zip(entries, initial_statuses, results):
        connect_row, progress_row, _ = entry.scenario.rows
        progress_passed, progress_output = checks.check_progress(seen, initial_status, final_status)
        progress_row.finish(progress_passed, progress_output)

        connected, connected_output = checks.check_connected(
            entry.gui.window, entry.gui.controls, final_status, entry.port, checks.EXPECTED_DEVICE_NAME
        )
        connect_row.finish(connected, connected_output)

    for entry in entries:
        checks.disconnect_device(entry.gui.window, entry.scenario.options["disconnect_via"])
        disconnected, disconnected_output = checks.check_disconnected(entry.gui.window, entry.gui.controls)
        entry.scenario.rows[2].finish(disconnected, disconnected_output)


def main():
    rows, scenarios = build()
    return run_paired_scenarios(rows, scenarios, run_round)


if __name__ == "__main__":
    raise SystemExit(main())
