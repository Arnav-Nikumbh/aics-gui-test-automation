"""GEN-055: Save with nothing changed.

Setup: one AICS v2 session; for each product of the build (PLX2-NS10, PLX3-N, OCT2-NS7300D-01A, OCT3-NS7700T,
OCT3-NS7710-HP) a simulator at RATE (1 Hz); its stored settings are read directly before AICS connects
(helpers/device_link.py). Where the simulator starts at zero because the descriptor gives no default and that value
breaks a Save rule (PLX2-NS10 Heading measurement sequence: no source; OCT3-NS7710-HP Constellation: none), a valid
value is written to it first (config_view.make_valid), so the test sees what Save does with an unchanged valid tab.
Steps per product: open Configuration; for every tab with settings: select it (it reads), press "Save" without
changing anything; close Configuration, press Disconnect and read the simulator's stored settings again.
Expected (workbook GEN-055; SettingsTab.save: every mark is cleared, then only the settings whose typed value encodes
differently from the last read are sent; none here):
  - every tab shows "Nothing changed" after Save;
  - no setting of the tab has a mark (the read ticks are cleared and nothing was sent);
  - nothing was written: every stored setting of the simulator is as before.
Known AICS behaviour this test fails on (likely defect): a setting whose reply carries more values than its write
layout (OCT2-NS7300D-01A and OCT3-NS7710-HP measurement sequences: 10 read, 6-9 written) counts as changed, so Save
writes it again ("Saved n of n settings"); the log names those settings.
Side effects: none (the simulators are stopped).
"""

import sys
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


def save_every_tab(window, product, software, values, log):
    """Read and Save every tab with settings; return (message problems, mark problems, tabs saved)."""
    if cv.open_configuration(window) is None:
        raise RuntimeError("Configuration did not open")
    config = cv.ConfigWindow(window)
    message_problems, mark_problems, saved = [], [], 0
    for tab in cm.tabs(product, software):
        settings = cm.settings_of(tab, product, software)
        if not settings:
            continue
        read_text, _ = config.select_tab(tab.name)
        ticks = len(config.marks())
        text, seconds = config.press_and_wait(cv.SAVE_TOOLTIP)
        marks = cv.mark_summary(config.marks())
        saved += 1
        log.append(f"  {tab.name}: \"{read_text}\" ({ticks} ticks); Save: \"{text}\""
                   + (f" after {seconds:.2f} s" if seconds is not None else " (no final message)")
                   + (f"; marks {marks}" if marks else "; no marks") + ".")
        if text != cm.NOTHING_CHANGED or seconds is None:
            message_problems.append(f"{tab.name}: \"{text}\"")
            misfits = [prop for prop in settings if prop.writable and prop.key in values
                       and not cm.fits_write_layout(prop, values[prop.key])]
            if misfits and text == cm.save_message(misfits):
                log.append(f"    Likely AICS defect: the {len(misfits)} settings written are those whose reply has "
                           "more values than their write layout (" + ", ".join(
                               f"{prop.name}: {len(values[prop.key][cm.shown_fields(prop)[0].name])} read, "
                               f"{max(1, prop.fields[0].count)} written" for prop in misfits)
                           + "): SettingsTab.isChanged cannot encode the values read with the write fields "
                           "(ValueCodec: \"needs n values\") and counts the setting as changed, so an untouched "
                           "setting is written again.")
        if marks:
            mark_problems.append(f"{tab.name}: {marks}")
    close_all_views(window)
    return message_problems, mark_problems, saved


def main():
    row = Row(
        "GEN-055",
        "Save with nothing changed",
        "For every product and every tab just read: Save shows \"Nothing changed\"; no setting is marked; nothing "
        "is written to the device.",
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
        for product_name, product in products().items():
            stop_simulator(simulator)
            simulator = start_simulator(product_name, rate=RATE)
            _, software = reported_identity(simulator)
            log.append(f"{product_name} (software {software}):")
            before, _ = cv.make_valid(product, software, cv.stored_payloads(product, software), log)
            values = cv.shown_values_of(product, software, before)
            seconds, _ = connect(window, product_name)
            if seconds is None:
                raise RuntimeError(f"\"{connected_text(product_name)}\" not shown after pressing Connect")
            log.append(f"  {len(before)} stored settings read; connected in {seconds:.2f} s.")
            message_problems, mark_problems, saved = save_every_tab(window, product, software, values, log)
            seconds, _ = disconnect(window)
            if seconds is None:
                raise RuntimeError("\"Disconnected\" not shown after pressing Disconnect")
            after = cv.stored_payloads(product, software)
            changed = cv.unchanged(before, after)
            log.append(f"  Disconnected; stored settings read again: "
                       + (f"changed {changed}." if changed else f"all {len(after)} as before."))
            checks.update({
                f"{product_name}: every tab ({saved}) shows \"{cm.NOTHING_CHANGED}\" after Save": (
                    saved > 0 and not message_problems),
                f"{product_name}: no setting has a mark after Save": not mark_problems,
                f"{product_name}: nothing was written (every stored setting as before)": (
                    not changed and None not in after.values()),
            })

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
