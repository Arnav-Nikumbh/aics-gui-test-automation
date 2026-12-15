"""GEN-060: Bandwidth check: baud rate too low for the data rates.

Setup: simulator for PRODUCT (OCT3-NS7700T) at 1 Hz; its stored settings are read directly before AICS connects
(helpers/device_link.py); AICS connects and opens Configuration on the Output tab (port sheet: one column per port).
Steps on the RS232 column: choose baud BAUD (57600) and every binary message at LEVELS[0] Hz (200; a message whose
list stops lower gets its highest rate, GPS_PARA 5 Hz) and Save; then lower the binary rates to each next level of
LEVELS (100, 50, 25, 10 Hz) and Save each time, until a Save passes. Retrieve; end AICS and read the simulator's stored
settings.
Expected (workbook GEN-060; BandwidthCheck, rule "throughput" of the descriptor's bandwidth constraint: load = sum of
frame bytes x rate x 10 / baud x 100 over every enabled message of the port, frame sizes from the descriptor; computed
here by config_model.port_load):
  - every Save whose load is above 100 % shows "RS232 is overloaded: the chosen messages need <P> % of 57600 bit/s.
    Lower the rates or raise the baud rate. Nothing was saved." with P as computed (rounded half up), and a cross
    with "RS232 is overloaded: ..." on each of RS232's rate settings (NMEA and Binary data rate, in the RS232 column),
    nothing else marked;
  - the first set that fits saves: "Saved 2 of 2 settings. The port settings changed: disconnect and connect again."
    (baud and binary rates; the baud needs a new connection) with two ticks;
  - Retrieve shows RS232 at 57600 with the saved rates; the simulator stores them.
The message is read from the label's tooltip (its whole text, SettingsTab.showMessage); at the default window size the
screen cuts the overload message off ("... Nothing..."), which is logged as an observation.
Side effects: the simulator's RS232 baud and binary rates change; the simulator is stopped.
"""

import sys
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
PORT = "RS232"
BAUD = 57600
LEVELS = [200, 100, 50, 25, 10]  # Hz, highest first
BAUD_ROW = "Baud rate"  # the per-port row of the port sheet (descriptor group name)


def combo_in(run, tab, label, caption=None):
    found = [item for item in cv.sheet_cell(run.config.items(), run.product, tab, label, PORT, caption)
             if item.kind == "ComboBox"]
    return found[0] if found else None


def cell_value(run, tab, label, caption=None):
    combo = combo_in(run, tab, label, caption)
    return combo.value if combo is not None else None


def choose_text(run, tab, label, text, caption=None):
    """Choose ``text`` in the RS232 cell's list; return True if the cell then shows it."""
    combo = combo_in(run, tab, label, caption)
    if combo is None:
        return False
    if combo.value != text:
        cv.choose(run.window, combo, text)
    combo = combo_in(run, tab, label, caption)
    return combo is not None and combo.value == text


def column_of(run, sheet, mark):
    """The port whose column header is nearest the mark (by x)."""
    items = run.config.items()
    columns = cv.sheet_columns(items, sheet, cv.content_start(items))
    middle = (mark.rect[0] + mark.rect[2]) / 2
    return min(columns, key=lambda port: abs((columns[port][0] + columns[port][1]) / 2 - middle)) if columns else None


def main():
    row = Row(
        "GEN-060",
        "Bandwidth check: baud rate too low for the data rates",
        "\"RS232 is overloaded: the chosen messages need <P> % of 57600 bit/s. Lower the rates or raise the baud rate. "
        "Nothing was saved.\" with crosses on that port's rates; the fitting set saves.",
    )
    run, log, fatal_error, checks = None, [], None, {}
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tab = cm.tabs(run.product, run.software)[0]
        sheet = cm.port_sheet(run.product, tab)
        baud_prop = cm.baud_property(run.product, PORT)
        baud_item = cm.shown_fields(baud_prop)[0]
        rate_group, rate_props = next((group, by_port) for group, by_port in sheet.rates
                                      if any(prop.key.startswith("binRate") for prop in by_port.values()))
        rate_prop = rate_props[PORT]
        rate_items = cm.shown_fields(rate_prop)
        caption = rate_group.upper() + " · " + rate_items[0].unit.upper()
        rate_keys = cm.rate_keys_of(run.product, PORT)
        baud_value = next(option.value for option in baud_item.options if cm.leading_number(option.label) == BAUD)
        baud_text = cm.option_text(baud_item, baud_value, unit="")
        read_text, _ = run.config.select_tab(tab.name)
        log.append(f"{tab.name}: \"{read_text}\"; device RS232 baud "
                   f"{cm.option_text(baud_item, run.values[baud_prop.key][baud_item.name], unit='')}, binary rates "
                   + ", ".join(f"{item.label} {cm.option_text(item, run.values[rate_prop.key][item.name], unit='')}"
                               for item in rate_items) + f"; frame bytes "
                   f"{cm.bandwidth_rule(run.product)['params']['frameBytes']}.")

        missed = [] if choose_text(run, tab, BAUD_ROW, baud_text) else [f"{BAUD_ROW} {baud_text}"]
        other_values = {key: run.values[key] for key in rate_keys if key != rate_prop.key}
        saves, final, cut = [], None, []
        for level in LEVELS:
            chosen = {}
            for item in rate_items:
                value = max(option.value for option in item.options if cm.leading_number(option.label) <= level)
                chosen[item.name] = value
                if not choose_text(run, tab, item.label, cm.option_text(item, value, unit=""), caption):
                    missed.append(f"{item.label} {cm.option_text(item, value, unit='')}")
            percent = cm.port_load(run.product, PORT, BAUD, {rate_prop.key: chosen, **other_values})
            text, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
            on_screen = cv.shown_message(run.config.items())
            if on_screen != text:
                cut.append(on_screen)
            found = run.config.marks()
            marks = cv.mark_summary(found)
            columns = sorted({column_of(run, sheet, mark) for mark in found})
            saves.append((level, chosen, percent, text, marks, columns))
            log.append(f"Binary rates at {level} Hz ("
                       + ", ".join(f"{item.label} {cm.option_text(item, chosen[item.name], unit='')}"
                                   for item in rate_items)
                       + f"): load {percent:.2f} %; Save \"{text}\"" + (f" after {seconds:.2f} s" if seconds else "")
                       + f"; marks {marks or 'none'} in column(s) {columns}.")
            if percent <= 100:
                final = (chosen, text, marks)
                break

        if cut:
            log.append(f"Observation: the screen shows {len(cut)} of these messages cut off (the label is narrower "
                       f"than the text; its tooltip has it in full), e.g. \"{cut[0]}\".")
        overloaded = [save for save in saves if save[2] > 100]
        overload_problems = []
        for level, _, percent, text, marks, columns in overloaded:
            message = cm.overload_message(PORT, percent, BAUD)
            if text != message + cm.OVERLOAD_TAIL:
                overload_problems.append(f"{level} Hz: \"{text}\", expected \"{message}{cm.OVERLOAD_TAIL}\"")
            if marks != {("cross", message): len(rate_keys)} or columns != [PORT]:
                overload_problems.append(f"{level} Hz: marks {marks} in {columns}, expected {len(rate_keys)} crosses "
                                         f"\"{message}\" in {PORT}")
        if overload_problems:
            log.append("Overloads not as expected:\n  " + "\n  ".join(overload_problems))
        retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
        shown_baud = cell_value(run, tab, BAUD_ROW)
        shown_rates = {item.label: cell_value(run, tab, item.label, caption) for item in rate_items}
        log.append(f"Retrieve: \"{retrieved}\"; RS232 baud \"{shown_baud}\", binary rates {shown_rates}.")
        stored = run.stored_now()
        stored_baud = cm.shown_values(baud_prop, stored[baud_prop.key])[baud_item.name]
        stored_rates = cm.shown_values(rate_prop, stored[rate_prop.key])
        log.append(f"Stored after ending AICS: baud {stored_baud}, binary rates "
                   + ", ".join(f"{item.label} {stored_rates.get(item.name)}" for item in rate_items) + ".")

        wanted_save = cm.save_message([baud_prop, rate_prop])
        checks = {
            "every list took the value chosen": not missed,
            f"at least one overloaded set was tried ({len(overloaded)}: "
            + ", ".join(f"{save[0]} Hz {save[2]:.0f} %" for save in overloaded) + ")": bool(overloaded),
            f"each overloaded Save shows \"{PORT} is overloaded: the chosen messages need <P> % of {BAUD} bit/s"
            f"{cm.OVERLOAD_TAIL}\" with P as computed": (
                bool(overloaded) and not any("expected \"" in problem for problem in overload_problems)),
            f"each overloaded Save puts a cross with that text on {PORT}'s {len(rate_keys)} rate settings "
            f"({', '.join(rate_keys)}) and nothing else": (
                bool(overloaded) and not any("crosses" in problem for problem in overload_problems)),
            f"the first set that fits saves: \"{wanted_save}\" with two ticks": (
                final is not None and final[1] == wanted_save and final[2] == {("tick", cm.SAVED_MARK): 2}),
            f"Retrieve shows {PORT} at {baud_text} with the saved rates": (
                final is not None and shown_baud == baud_text
                and shown_rates == {item.label: cm.option_text(item, final[0][item.name], unit="")
                                    for item in rate_items}),
            "the simulator stores the baud and the rates": (
                final is not None and stored_baud == baud_value
                and all(stored_rates.get(item.name) == final[0][item.name] for item in rate_items)),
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
