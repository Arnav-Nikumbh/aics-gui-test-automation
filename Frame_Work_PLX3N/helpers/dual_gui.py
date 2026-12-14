"""Run two GUIs at the same time: one on the left half of the screen, one on the right.

``launch_two_guis`` starts and places them (the halves follow the screen size),
``connect_both`` connects each to its own port at the same time (``start_connections``
only starts them), and ``close_guis`` closes them again.
"""

from dataclasses import dataclass
from functools import cached_property

from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.connect_port import connect_device
from Frame_Work_PLX3N.helpers.launch_app import launch_app
from Frame_Work_PLX3N.helpers.ui_helpers import tile_side_by_side


@dataclass(eq=False)
class Gui:
    name: str  # "left" or "right"
    app: object
    window: object

    @cached_property
    def controls(self):
        """The status-bar controls, found on first use."""
        return checks.find_status_controls(self.window)

    def close(self):
        try:
            self.app.kill()
        except Exception:
            pass


def close_guis(*guis):
    for gui in guis:
        gui.close()


def launch_two_guis():
    """Launch two GUIs and tile them; return ``(left_gui, right_gui)``."""
    guis = []
    try:
        for name in ("left", "right"):
            print(f"[INFO] Launching the {name} GUI.", flush=True)
            app, window = launch_app()
            guis.append(Gui(name, app, window))
        tile_side_by_side(guis[0].window, guis[1].window)
    except BaseException:
        close_guis(*guis)
        raise
    return guis[0], guis[1]


def start_connections(connections, open_with="button"):
    """Start connecting each GUI to its port, without waiting for the attempts to end.

    ``connections`` is a list of ``(gui, port_name)``. There is one mouse, so the
    connections are started one after the other; they then run at the same time.
    Returns the status text each GUI showed before it started, in the same order.
    """
    initial_statuses = []
    for gui, port_name in connections:
        checks.bring_to_front(gui.window)
        initial_statuses.append(checks.get_field_text(gui.controls, "device_status"))
        print(f"[INFO] {gui.name} GUI: connecting to {port_name}.", flush=True)
        connect_device(gui.window, open_with=open_with, port_name=port_name)
    return initial_statuses


def connect_both(connections, open_with="button"):
    """Connect each GUI to its port and wait until every attempt ends.

    ``connections`` is a list of ``(gui, port_name)`` (see ``start_connections``).
    Returns ``[(final_status, seen)]`` in the same order.
    """
    initial_statuses = start_connections(connections, open_with)
    return checks.watch_connections(
        [(gui.controls, initial) for (gui, _), initial in zip(connections, initial_statuses)]
    )
