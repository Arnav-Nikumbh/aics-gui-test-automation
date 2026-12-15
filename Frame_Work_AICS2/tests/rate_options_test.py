"""GEN-061: Data-rate lists offer the product's rates.

Setup: one AICS v2 session; for each product of the build (PLX2-NS10, PLX3-N, OCT2-NS7300D-01A, OCT3-NS7700T,
OCT3-NS7710-HP) a simulator at RATE (1 Hz), connected (the previous one disconnected and stopped first);
Configuration opens on the Output tab.
Steps per product: in the port sheet, for every data-rate group (NMEA data rate, Binary data rate), every message row
and every port column: find the cell's list by its row (message label under the group's caption) and column (port
header), open it, read its entries, close it.
Expected (workbook GEN-061; PortSheet / PortSheetCard.rateEditor: a ChoiceEditor with every option of the field and the
unit left to the caption):
  - each group's caption is "<GROUP NAME> · HZ" and each list is found in its row and column;
  - each list offers exactly the rates the descriptor gives that message on that port, in its order ("OFF", "1",
    "5", ... the option labels, without unit);
  - after reading every list, no list entry is left shown.
Side effects: none (nothing is saved; the simulators are stopped).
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
from Frame_Work_AICS2.helpers.build_files import products
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text, disconnect
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import reported_identity, start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.views import close_all_views

RATE = 1  # Hz


def check_lists(window, product, software, log):
    """Open every rate list of the Output tab; return (lists read, problems, captions missing, lists left open)."""
    if cv.open_configuration(window) is None:
        raise RuntimeError("Configuration did not open")
    config = cv.ConfigWindow(window)
    tab = cm.tabs(product, software)[0]
    read_text, _ = config.wait_message(lambda text: text != "" and not text.startswith("Reading"), cv.READ_TIMEOUT)
    sheet = cm.port_sheet(product, tab)
    items = config.items()
    cells = cv.sheet_cells(items, sheet, cv.content_start(items), cv.end_of_content(items))
    count, problems, missing_captions, start = 0, [], [], time.monotonic()
    for group, by_port in sheet.rates:
        units = {field.unit for prop in by_port.values() for field in cm.shown_fields(prop)}
        caption = group.upper() + (" · " + next(iter(units)).upper() if len(units) == 1 and next(iter(units)) else "")
        if cv.find_text(items, caption) is None:
            missing_captions.append(caption)
        for port, prop in by_port.items():
            for field in cm.shown_fields(prop):
                wanted = [cm.option_text(field, option.value * field.scale + field.offset, unit="")
                          for option in field.options]
                combos = [item for item in cells.get((field.label, port, caption), []) if item.kind == "ComboBox"]
                if len(combos) != 1:
                    problems.append(f"{caption} / {field.label} / {port}: {len(combos)} lists in the cell")
                    continue
                entries = cv.list_entries(window, combos[0])
                count += 1
                if entries != wanted:
                    problems.append(f"{caption} / {field.label} / {port}: {entries}, expected {wanted}")
    left_open = [entry.element_info.name for entry in window.descendants(control_type="ListItem")
                 if cv.open_list_still_shown(window, entry)]
    log.append(f"  {tab.name}: \"{read_text}\"; {count} lists read in {time.monotonic() - start:.1f} s over "
               f"{len(sheet.columns)} ports ({', '.join(label for _, label in sheet.columns)}) and groups "
               + ", ".join(f"{group} ({sum(len(cm.shown_fields(prop)) for prop in by_port.values())})"
                           for group, by_port in sheet.rates) + ".")
    examples = {}
    for group, by_port in sheet.rates:
        for port, prop in by_port.items():
            for field in cm.shown_fields(prop):
                examples.setdefault(" ".join(option.label for option in field.options), []).append(field.label)
    for offered, labels in examples.items():
        log.append(f"    \"{offered}\": {', '.join(sorted(set(labels)))}.")
    close_all_views(window)
    return count, problems, missing_captions, left_open


def main():
    row = Row(
        "GEN-061",
        "Data-rate lists offer the product's rates",
        "For every product, every data-rate list of every port in the Output tab offers exactly the rates the "
        "descriptor allows for that message and port, in Hz.",
    )
    running, simulator, log, fatal_error, checks = None, None, [], None, {}
    try:
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
            return summarize({row.test_case_id: row})
        window = running.window
        wait_for_start_screen(window, log)
        connected = False
        for product_name, product in products().items():
            if connected:
                seconds, _ = disconnect(window)
                if seconds is None:
                    raise RuntimeError("\"Disconnected\" not shown after pressing Disconnect")
                connected = False
            stop_simulator(simulator)
            simulator = start_simulator(product_name, rate=RATE)
            _, software = reported_identity(simulator)
            seconds, _ = connect(window, product_name)
            if seconds is None:
                raise RuntimeError(f"\"{connected_text(product_name)}\" not shown after pressing Connect")
            connected = True
            log.append(f"{product_name} (software {software}): connected in {seconds:.2f} s.")
            count, problems, missing_captions, left_open = check_lists(window, product, software, log)
            if problems:
                log.append("  Not as expected:\n    " + "\n    ".join(problems))
            checks.update({
                f"{product_name}: every rate group has its caption \"<GROUP> · HZ\" and every list is in its row and "
                f"column ({count} lists)": count > 0 and not missing_captions
                and not any("lists in the cell" in problem for problem in problems),
                f"{product_name}: every list offers exactly the descriptor's rates for its message and port": (
                    count > 0 and not any("expected" in problem for problem in problems)),
                f"{product_name}: no list entry is left shown after reading": not left_open,
            })
            if missing_captions or left_open:
                log.append(f"  Captions missing: {missing_captions}; lists left open: {left_open}.")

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
