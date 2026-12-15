"""GEN-050: CSV export of a log whose name does not tell the product.

Setup: simulator for OCT3-NS7700T at RATE (5 Hz); AICS v2 started and connected; "deg" selected (the saved unit is
put back at the end); Logging & CSV Export opened; a LOG_SECONDS log recorded and converted as it is (its name starts
with the serial, so the product comes from the name: GEN-048's CSV); the log copied to
AICS2 TEST REPORT\\Logs\\GEN-050\\test.log (git-ignored; the copy's CSV from an earlier run is deleted first).
Steps: choose test.log; read the card; open the product list and pick OCT3-NS7700T; Convert.
Expected (workbook GEN-050; CsvExportCard: ProductCatalog.findBySerialNumber reads the name's first 5 characters):
  - after choosing: Log file "test.log", the message "The file name does not tell the product: choose it.", no
    "(from the file name)" product, a product list shown, Convert disabled, Cancel disabled;
  - the list holds every product of the build (build_files.products()); after picking OCT3-NS7700T the card shows it
    and Convert is enabled;
  - the conversion gives "Saved test.csv (<n> rows).", test.csv next to the copy, equal to AICS's conversion rules
    line by line, and byte for byte the same as the CSV of the original log.
Side effects: the recorded log and its CSV stay in the logs folder; test.log and test.csv stay in the test folder.
"""

import shutil
import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.build_files import products
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.log_files import csv_of, logs_folder, remove_outputs, test_folder
from Frame_Work_AICS2.helpers.logging_view import (
    FROM_FILE_NAME, PRODUCT_UNKNOWN, SAVED, LoggingView, choose_log, choose_product, convert, converted_checks,
    cut_texts, describe, product_lists, record,
)
from Frame_Work_AICS2.helpers.main_window import (
    REPAINT_SETTLE, angle_unit_buttons, press_angle_unit, selected_angle_units, wait_for_start_screen,
)
from Frame_Work_AICS2.helpers.preferences import ANGLE_UNIT, read_raw, restore
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.ui_find import bring_to_front, wait_until

PRODUCT = "OCT3-NS7700T"
RATE = 5  # Hz
LOG_SECONDS = 10  # s (GEN-042's log)
COPY_NAME = "test.log"  # workbook
CHOICE_TIMEOUT = 3  # s: for the card to show the picked product
CARD = ("Log file", "Product", "csv message")


def main():
    row = Row(
        "GEN-050",
        "CSV export of a log whose name does not tell the product",
        "Choosing test.log shows \"The file name does not tell the product: choose it.\" and a product list; Convert "
        "is disabled until a product is chosen; then the conversion gives the same CSV as the original log.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    saved_unit = read_raw(ANGLE_UNIT)
    try:
        try:
            simulator = start_simulator(PRODUCT, rate=RATE)
            running = launch_app()
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start.", "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        window = running.window
        wait_for_start_screen(window, log)
        buttons = angle_unit_buttons(window)
        if selected_angle_units(buttons) != ["deg"]:
            log.append(f"Started with {selected_angle_units(buttons)} selected; pressed \"deg\".")
            press_angle_unit(window, buttons, "deg")
        seconds, _ = connect(window, PRODUCT)
        if seconds is None:
            raise RuntimeError(f"\"{connected_text(PRODUCT)}\" not shown after pressing Connect")
        log.append(f"Simulator {PRODUCT} at {RATE} Hz; connected in {seconds:.2f} s.")
        view = LoggingView(window, log)
        name, _, _ = record(view, LOG_SECONDS, log)
        original = logs_folder() / name
        chosen, _ = choose_log(view, running.process_id, original)
        done, _, _, _ = convert(view)
        original_csv = csv_of(original)
        log.append(f"The original log converted: {describe(chosen, ('Product',))}, {describe(done, ('csv message',))}.")

        copy = test_folder("GEN-050") / COPY_NAME
        remove_outputs(copy)
        shutil.copyfile(original, copy)
        log.append(f"Copied it to {copy}.")

        cut_before = cut_texts(view)
        chosen, chosen_in = choose_log(view, running.process_id, copy)
        lists = product_lists(view)
        enabled_before = view.enabled()
        cut_with_list = cut_texts(view)
        log.append(f"Chose {copy.name}: {describe(chosen, CARD)}"
                   + (f" ({chosen_in:.1f} s after Open)" if chosen_in is not None else " (the name never showed)")
                   + f"; product lists shown: {len(lists)}; buttons enabled {enabled_before}.")
        if cut_with_list != cut_before:
            picture = copy.parent / "product_list_shown.png"
            bring_to_front(window)
            time.sleep(REPAINT_SETTLE)
            window.capture_as_image().save(picture)
            log.append(f"Observation: texts shown cut off without the product list {cut_before}, with it "
                       f"{cut_with_list} (the card's layout squeezes its captions and buttons while the list is shown; "
                       f"possible AICS layout defect, not failed here). Screenshot: {picture}.")

        listed = choose_product(view, PRODUCT)
        picked = {}

        def shows_product():
            nonlocal picked
            picked = view.read()
            return picked["Product"] == PRODUCT
        product_shown = wait_until(shows_product, CHOICE_TIMEOUT)
        enabled_picked = view.enabled()
        log.append(f"The open product list showed {listed}; picked {PRODUCT}: {describe(picked, CARD)}; buttons "
                   f"enabled {enabled_picked}.")

        converted, converted_in, changes, _ = convert(view)
        log.append(f"Convert: {describe(converted, ('csv message', 'Progress'))}"
                   + (f" after {converted_in:.2f} s" if converted_in is not None else " (did not end)")
                   + "; reads (s, message, progress): " + "; ".join(f"{at} s \"{m}\" \"{p}\"" for at, m, p in changes)
                   + f"; the view's texts: {view.names()}.")
        csv_checks, text = converted_checks(copy, PRODUCT, False, converted)
        log.append(text)
        same = (csv_of(copy).exists() and original_csv.exists()
                and csv_of(copy).read_bytes() == original_csv.read_bytes())
        log.append(f"{csv_of(copy).name} against {original_csv.name}: " + ("the same bytes." if same else "different."))

        checks = {
            f"After choosing {COPY_NAME}: \"{PRODUCT_UNKNOWN}\", no product from the file name, one product list, "
            "Convert and Cancel disabled": (
                chosen_in is not None and chosen["csv message"] == PRODUCT_UNKNOWN
                and FROM_FILE_NAME not in (chosen["Product"] or "") and len(lists) == 1
                and not enabled_before["Convert"] and not enabled_before["Cancel"]),
            f"The product list holds every product of the build ({', '.join(products())})": (
                sorted(listed) == sorted(products())),
            f"After picking {PRODUCT} the card shows it and Convert is enabled": (
                product_shown and enabled_picked["Convert"]),
            **csv_checks,
            f"test.csv is byte for byte the CSV of the original log ({original_csv.name}, product from its name)": (
                same and bool(SAVED.match(done["csv message"]))),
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
            close_app(running)
            stop_simulator(simulator)
            if not restore(ANGLE_UNIT, saved_unit):
                print(f"The saved angle unit could not be put back to {saved_unit!r}.")
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
