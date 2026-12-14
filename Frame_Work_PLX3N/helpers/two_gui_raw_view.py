"""Shared flow of the Raw Data View tests: the same packets must reach RS232 and USB.

``run(case)`` launches two GUIs side by side: the left one connects to the RS232
port, the right one to the UART/USB port. From the left GUI's Configuration View >
Output settings it selects the case's Output Type for both ports (even if one was
not on it), sets the case's packet rates (1 Hz) and saves. Raw Data Packet View is
opened in both GUIs; each must list every packet type of the case, and for 5
seconds every new line in one view must also be in the other. If either port is
not selected or not present the row fails with "<port> port not connected".

Saving changes the settings stored in the device; the values before the change
are written to the row's output.
"""

from dataclasses import dataclass

from Frame_Work_PLX3N.helpers import config_view, raw_data, view_checks
from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.dual_gui import close_guis, connect_both, launch_two_guis
from Frame_Work_PLX3N.helpers.scenario_runner import (
    Row,
    ensure_ports_selected,
    resolve_ports,
    summarize,
    write_rows,
)


CONFIG_VIEW = ("configViewButton", "configWindow")
RAW_DATA_VIEW = ("messageViewButton", "rawDataWindow")
OUTPUT_TAB = "Output settings"
OUTPUT_TYPE_BOXES = ("rs232OpTypeCb", "uartOpTypeCb")
SAVE_BUTTON = "outputSettingSaveBtn"
SAVED_STATUS = "Setting serial output configuration done."
SAVE_TIMEOUT = 60
PACKET_TIMEOUT = 20
COMPARE_SECONDS = 5
COMPARE_GRACE = 2  # extra seconds for the slower view to list a line the other listed


@dataclass
class RawViewCase:
    row: Row
    output_type: str  # "Binary" or "NMEA": the Output Type to select for both ports
    rate_boxes: tuple  # help texts of the rate boxes set to 1 Hz (every packet, both ports)
    packets: raw_data.PacketSet  # what the Raw Data view must list


def connect_guis(guis, ports, log):
    """Connect the left GUI to RS232 and the right GUI to USB; True if both connected."""
    left, right = guis
    plan = ((left, "RS232", ports["RS232"][0]), (right, "USB", ports["USB"][0]))
    results = connect_both([(gui, port) for gui, _, port in plan])
    connected = True
    for (gui, label, port), (final_status, _) in zip(plan, results):
        gui_connected, text = checks.check_connected(
            gui.window, gui.controls, final_status, port, checks.EXPECTED_DEVICE_NAME
        )
        connected = connected and gui_connected
        log.append(f"{gui.name} GUI - {label} ({port}):\n{text}")
    return connected


def select_output_type(pane, case, log):
    """Select the case's Output Type for RS232 and UART, whatever each was before."""
    before = config_view.shown_values(pane, OUTPUT_TYPE_BOXES)
    config_view.choose_many(pane, {box: case.output_type for box in OUTPUT_TYPE_BOXES})
    after = config_view.shown_values(pane, OUTPUT_TYPE_BOXES)
    log.append(f"Output Type before: {before}; selected {case.output_type} for both, now: {after}.")
    if any(shown != case.output_type for shown in after.values()):
        raise AssertionError(f"Output Type is not {case.output_type} on both ports: {after}.")
    # The rate boxes must be usable before they are set.
    config_view.wait_controls_enabled(pane, case.rate_boxes)


def save_output_settings(gui, case, log):
    """Select the Output Type and 1 Hz in the GUI's Configuration View and Save.

    Returns True once the status bar reports the save as done.
    """
    pane = view_checks.open_view(gui.window, *CONFIG_VIEW)
    config_view.select_tab(pane, OUTPUT_TAB)
    log.append(f"Rates before the change: {config_view.shown_values(pane, case.rate_boxes)}")

    select_output_type(pane, case, log)
    config_view.choose_many(pane, {box: "1" for box in case.rate_boxes})
    log.append(f"Chose 1 Hz for all {len(case.rate_boxes)} {case.packets.label} rate boxes (RS232 and UART).")

    config_view.click(pane, SAVE_BUTTON)
    saved = checks.wait_for_status(gui.controls, SAVED_STATUS, SAVE_TIMEOUT)
    log.append(
        f"Save: status bar {'shows' if saved else 'did not show'} '{SAVED_STATUS}' "
        f"(status now: {checks.get_field_text(gui.controls, 'device_status') or 'empty'})."
    )
    if saved:
        config_view.wait_enabled(pane, SAVE_BUTTON)
    view_checks.close_view_pane(gui.window, pane, CONFIG_VIEW[1])
    return saved


def open_raw_views(guis_with_labels):
    """Open Raw Data Packet View in each GUI; return ``{label: pane}``."""
    return {label: view_checks.open_view(gui.window, *RAW_DATA_VIEW) for gui, label in guis_with_labels}


def check_packets(panes, case, log):
    """Check every packet type of the case is listed in each of the open Raw Data views."""
    packets = case.packets
    results = raw_data.wait_for_packets(panes, packets, timeout=PACKET_TIMEOUT)

    all_received = True
    for label, (first_seen, others) in results.items():
        packet_checks = {
            f"{name} ({packets.describe(name)}) is listed": seen is not None
            for name, seen in first_seen.items()
        }
        details = [
            f"{name}: " + (f"first listed after {seen:.1f} s" if seen is not None else "not listed")
            for name, seen in first_seen.items()
        ]
        if others:
            details.append(f"other {packets.label} lines seen: {others}")
        passed, text = checks.report_checks(packet_checks, [f"{label}:"] + details)
        all_received = all_received and passed
        log.append(text)
    return all_received


def compare_packets(panes, case, log):
    """For COMPARE_SECONDS every new line in one Raw Data view must also be in the other."""
    (first_label, first_pane), (second_label, second_pane) = panes.items()
    result = raw_data.compare_views(first_pane, second_pane, case.packets, COMPARE_SECONDS, COMPARE_GRACE)

    def mismatch_lines(lines):
        shown = [f"  {line}" for line in lines[:5]]
        return shown + ([f"  ... and {len(lines) - 5} more"] if len(lines) > 5 else [])

    packet_checks = {
        f"new lines were listed in the {COMPARE_SECONDS} s ({result['new']} lines)": result["new"] > 0,
        "every packet type was among the new lines": all(result["matched_by_packet"].values()),
        f"every new line in the {first_label} view was also in the {second_label} view": not result["only_first"],
        f"every new line in the {second_label} view was also in the {first_label} view": not result["only_second"],
        "the views were read often enough (no lines missed between readings)": result["gaps"] == 0,
    }
    details = [
        f"compared {result['new']} new lines over {COMPARE_SECONDS} s (+{COMPARE_GRACE} s for the slower view); "
        f"{result['matched']} were identical in both views",
        "identical lines per packet type: " + ", ".join(f"{n} {c}" for n, c in result["matched_by_packet"].items()),
    ]
    if result["only_first"]:
        details.append(f"only in the {first_label} view:\n" + "\n".join(mismatch_lines(result["only_first"])))
    if result["only_second"]:
        details.append(f"only in the {second_label} view:\n" + "\n".join(mismatch_lines(result["only_second"])))
    passed, text = checks.report_checks(packet_checks, details)
    log.append(text)
    return passed


def run(case):
    """Run the case; write its row to the report and return the exit code."""
    row = case.row
    if not ensure_ports_selected():
        return 1

    guis = ()
    log = []
    fatal_error = None
    try:
        ports = resolve_ports()
        missing = [label for label, (_, problem) in ports.items() if problem is not None]
        if missing:
            for label in missing:
                print(f"[FAIL] {ports[label][1]}", flush=True)
            noun = "port" if len(missing) == 1 else "ports"
            row.fail(
                f"{' and '.join(missing)} {noun} not connected.",
                "\n".join(ports[label][1] for label in missing),
            )
        else:
            guis = launch_two_guis()
            left, right = guis
            if not connect_guis(guis, ports, log):
                row.fail("A GUI did not connect.", "\n\n".join(log))
            elif not save_output_settings(left, case, log):
                row.fail("The output settings were not saved.", "\n\n".join(log))
            else:
                panes = open_raw_views(
                    (
                        (left, f"left GUI - RS232 ({ports['RS232'][0]})"),
                        (right, f"right GUI - USB ({ports['USB'][0]})"),
                    )
                )
                received = check_packets(panes, case, log)
                same = compare_packets(panes, case, log)
                row.finish(received and same, "\n\n".join(log))
                problems = []
                if not received:
                    problems.append(f"not every {case.packets.label} packet type was listed in both Raw Data views")
                if not same:
                    problems.append("the two Raw Data views did not show the same lines")
                if problems:
                    row.remarks = "; ".join(problems).capitalize() + "."
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        print(f"[ERROR] {fatal_error}", flush=True)
        row.fail("Test did not complete.", "\n\n".join(log + [fatal_error]))
    finally:
        try:
            write_rows({row.test_case_id: row}, fatal_error)
        finally:
            close_guis(*guis)
    return summarize({row.test_case_id: row})
