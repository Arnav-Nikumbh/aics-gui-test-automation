"""OCT-013: Output tab - ports, baud rates and rate lists of OCT3-NS7700T (simulator).

Setup: simulator for OCT3-NS7700T at 1 Hz; AICS connects and opens Configuration on the Output tab (a port sheet:
columns RS232, RS422 CH1, RS422 CH2, Ethernet).
Steps: read each port's Output type choices; open every list (baud rates, GNSS RTK baud rate under WHOLE DEVICE, NMEA
and binary data rates of each port) and read its entries (config_view.list_entries; nothing is chosen).
Expected (workbook OCT-013; the lists written out here, not taken from the descriptor):
  - Output type NMEA / Binary for RS232, RS422 CH1, RS422 CH2 and Ethernet;
  - Baud rate lists for RS232, RS422 CH1 and RS422 CH2: 57600, 115200, 230400, 460800, 921600; GNSS RTK: 9600 to
    460800 (9600, 19200, 38400, 57600, 115200, 230400, 460800);
  - NMEA rates per port: GGA, RMC, AOATT, AOVEL, AOSTS, AOSEN: OFF, 1, 5, 10, 25, 50, 100; AOGPS: OFF, 1, 5;
  - binary rates per port: NAV_PARA1, NAV_PARA2, PURE_INS: OFF, 1, 5, 10, 25, 50, 100, 200; SENS_PARA the same and
    500 (only SENS_PARA, D-12 and Q-14); GPS_PARA: OFF, 1, 5;
  - no list is left open.
GEN-061 compares the rate lists with the descriptor for all products; this case checks the workbook's lists.
Side effects: none (nothing is saved; the simulator is stopped).
"""

import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_model as cm
from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows

PRODUCT = "OCT3-NS7700T"
PORTS = {"RS232": "RS232", "RS422CH1": "RS422 CH1", "RS422CH2": "RS422 CH2", "ETH": "Ethernet"}
SERIAL_PORTS = ("RS232", "RS422CH1", "RS422CH2")
OUTPUT_TYPES = ["NMEA", "Binary"]
BAUDS = ["57600", "115200", "230400", "460800", "921600"]
GNSS_RTK_BAUDS = ["9600", "19200", "38400", "57600", "115200", "230400", "460800"]
FAST_NMEA = ["OFF", "1", "5", "10", "25", "50", "100"]
SLOW = ["OFF", "1", "5"]
FAST_BINARY = ["OFF", "1", "5", "10", "25", "50", "100", "200"]
NMEA_RATES = {"GGA": FAST_NMEA, "RMC": FAST_NMEA, "AOATT": FAST_NMEA, "AOVEL": FAST_NMEA, "AOSTS": FAST_NMEA,
              "AOSEN": FAST_NMEA, "AOGPS": SLOW}
BINARY_RATES = {"NAV_PARA1": FAST_BINARY, "NAV_PARA2": FAST_BINARY, "SENS_PARA": FAST_BINARY + ["500"],
                "GPS_PARA": SLOW, "PURE_INS": FAST_BINARY}
NMEA_CAPTION, BINARY_CAPTION = "NMEA DATA RATE · HZ", "BINARY DATA RATE · HZ"


def main():
    row = Row(
        "OCT-013",
        "Output tab: ports, baud rates and rate lists",
        "Output type NMEA / Binary on 4 ports; baud 57600..921600 (GNSS RTK 9600..460800); NMEA rates OFF..100 "
        "(AOGPS OFF, 1, 5); binary OFF..200, SENS_PARA also 500, GPS_PARA OFF, 1, 5.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tab = cm.tabs(run.product, run.software)[0]
        read_text, _ = run.config.select_tab(tab.name)
        sheet = cm.port_sheet(run.product, tab)
        items = run.config.items()
        cells = cv.sheet_cells(items, sheet, cv.content_start(items), cv.end_of_content(items))
        log.append(f"{tab.name}: \"{read_text}\"; sheet cells found: {len(cells)}.")
        problems = {"type": [], "baud": [], "nmea": [], "binary": []}
        start, count = time.monotonic(), 0

        def entries_of(key, wanted, kind):
            nonlocal count
            combos = [item for item in cells.get(key, []) if item.kind == "ComboBox"]
            if len(combos) != 1:
                problems[kind].append(f"{key}: {len(combos)} lists in the cell")
                return
            entries = cv.list_entries(run.window, combos[0])
            count += 1
            if entries != wanted:
                problems[kind].append(f"{key[0]} / {PORTS.get(key[1], key[1])}: {entries}, expected {wanted}")

        for port in PORTS:
            key = next((key for key in cells if key[1] == port and key[0].startswith("Output type")), None)
            names = [item.name for item in cells.get(key, []) if item.kind == "Button"]
            log.append(f"Output type {PORTS[port]}: {names}.")
            if names != OUTPUT_TYPES:
                problems["type"].append(f"{PORTS[port]}: {names}")
        for port in SERIAL_PORTS:
            entries_of(("Baud rate", port, None), BAUDS, "baud")
        ethernet_baud = [item.kind for item in cells.get(("Baud rate", "ETH", None), [])]
        log.append(f"Baud rate Ethernet cell: {ethernet_baud or 'no input'}.")
        inputs, _ = cv.control_inputs(items, run.product, tab, run.software, "baud.gnssRtk")
        combos = [item for item in inputs or [] if item.kind == "ComboBox"]
        if len(combos) == 1:
            rtk = cv.list_entries(run.window, combos[0])
            count += 1
            log.append(f"GNSS RTK baud rate: {rtk}.")
            if rtk != GNSS_RTK_BAUDS:
                problems["baud"].append(f"GNSS RTK: {rtk}, expected {GNSS_RTK_BAUDS}")
        else:
            problems["baud"].append(f"GNSS RTK: {len(combos)} lists")
        for port in PORTS:
            for label, wanted in NMEA_RATES.items():
                entries_of((label, port, NMEA_CAPTION), wanted, "nmea")
            for label, wanted in BINARY_RATES.items():
                entries_of((label, port, BINARY_CAPTION), wanted, "binary")
        left_open = [entry.element_info.name for entry in run.window.descendants(control_type="ListItem")
                     if cv.open_list_still_shown(run.window, entry)]
        log.append(f"{count} lists read in {time.monotonic() - start:.1f} s; lists left open: {left_open or 'none'}.")
        for kind, found in problems.items():
            if found:
                log.append(f"Not as expected ({kind}):\n  " + "\n  ".join(found))
        checks = {
            "Output type NMEA / Binary for RS232, RS422 CH1, RS422 CH2 and Ethernet": not problems["type"],
            "baud rates 57600, 115200, 230400, 460800, 921600 on RS232, RS422 CH1, RS422 CH2; GNSS RTK 9600 to 460800": (
                not problems["baud"]),
            "NMEA rates on every port: GGA, RMC, AOATT, AOVEL, AOSTS, AOSEN OFF..100; AOGPS OFF, 1, 5": (
                not problems["nmea"]),
            "binary rates on every port: NAV_PARA1, NAV_PARA2, PURE_INS OFF..200; SENS_PARA also 500; GPS_PARA OFF, 1, "
            "5": not problems["binary"],
            f"every list was read ({count} of {3 + 1 + 4 * (len(NMEA_RATES) + len(BINARY_RATES))}) and none is left "
            "open": count == 3 + 1 + 4 * (len(NMEA_RATES) + len(BINARY_RATES)) and not left_open,
        }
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
            if run is not None:
                run.close()
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
