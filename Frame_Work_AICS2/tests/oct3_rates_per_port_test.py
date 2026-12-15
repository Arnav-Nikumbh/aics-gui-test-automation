"""OCT-014: Saving one port's rates keeps the other ports (simulator).

Setup: simulator for OCT3-NS7700T at 1 Hz; AICS connects and opens Configuration on the Output tab (a port sheet:
RS232, RS422 CH1, RS422 CH2, Ethernet). Every port's output type chip and every data-rate list are read first.
Steps: on RS422 CH2 only: choose another NAV_PARA1 binary rate (OFF -> 1, else OFF) and switch the output type to the
other chip; Save; Retrieve; read the whole sheet again; end AICS and read the simulator's stored settings.
Expected (workbook OCT-014; the binary rates of all four ports share property 0x0212 with a port number in the
payload, and the device answers with all four ports, Q-08; the output types are one setting 0x0114 with four values):
  - Save: "Saved 2 of 2 settings" and two ticks "Saved and confirmed by the device" (the CH2 binary rates and the
    output type);
  - after Retrieve RS422 CH2 shows the new NAV_PARA1 rate and output type, and every other list and chip of every
    port (RS232, RS422 CH1, Ethernet and CH2's other rates) shows what it showed before;
  - the simulator's stored values changed only in those two: the other ports' binary and NMEA rates and output types
    are as before.
Side effects: the simulator's RS422 CH2 NAV_PARA1 rate and output type change; the simulator is stopped.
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
PORT, PORT_LABEL = "RS422CH2", "RS422 CH2"
RATE_LABEL, BINARY_CAPTION = "NAV_PARA1", "BINARY DATA RATE · HZ"
RATE_KEY, TYPE_KEY = "binRate.rs422ch2", "outputType"


def read_sheet(run, sheet):
    """{(row label, port, caption): shown value}: a list's text, or the name of the selected chip."""
    items = run.config.items()
    cells = cv.sheet_cells(items, sheet, cv.content_start(items), cv.end_of_content(items))
    shown = {}
    for key, inputs in cells.items():
        combos = [item for item in inputs if item.kind == "ComboBox"]
        chips = [item for item in inputs if item.kind == "Button" and item.toggled is not None]
        if combos:
            shown[key] = combos[0].value
        elif chips:
            shown[key] = next((item.name for item in chips if item.toggled), "none")
    return shown, cells


def stored_by_port(product, payloads, keys):
    """{key: shown values} of the simulator's stored payloads (the reply block of a per-port rate setting)."""
    return {key: cm.shown_values(cm.property_by_key(product, key), payloads[key]) if payloads.get(key) else None
            for key in keys}


def main():
    row = Row(
        "OCT-014",
        "Saving one port's rates keeps the other ports",
        "Changing only RS422 CH2's binary rate and output type saves with ticks; after Retrieve RS232, RS422 CH1 and "
        "Ethernet rates and output types are unchanged.",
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
        run.config.select_tab(tab.name)
        sheet = cm.port_sheet(run.product, tab)
        port_keys = [prop.key for _, by_port in sheet.rates for prop in by_port.values()] + [TYPE_KEY]
        before, cells = read_sheet(run, sheet)
        type_key = next(key for key in before if key[1] == PORT and key[0].startswith("Output type"))
        rate_key = (RATE_LABEL, PORT, BINARY_CAPTION)
        log.append(f"Output tab before: {len(before)} cells; {PORT_LABEL} output type \"{before[type_key]}\", "
                   f"{RATE_LABEL} \"{before[rate_key]}\". Output types: "
                   + ", ".join(f"{port} {value}" for (label, port, _), value in before.items()
                               if label.startswith("Output type")) + ".")
        new_rate = "1" if before[rate_key] == "OFF" else "OFF"
        combo = next(item for item in cells[rate_key] if item.kind == "ComboBox")
        chosen = cv.choose(run.window, combo, new_rate)
        other = next(item for item in cells[type_key] if item.kind == "Button" and item.toggled is not None
                     and not item.toggled)
        cv.toggle(other)
        log.append(f"{PORT_LABEL}: {RATE_LABEL} \"{new_rate}\" chosen ({chosen}); output type \"{other.name}\" chosen.")
        saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
        marks = cv.mark_summary(run.config.marks())
        wanted_save = cm.save_message([cm.property_by_key(run.product, RATE_KEY),
                                       cm.property_by_key(run.product, TYPE_KEY)])
        log.append(f"Save: \"{saved}\"" + (f" after {seconds:.2f} s" if seconds is not None else "")
                   + f"; marks {marks or 'none'} (expected \"{wanted_save}\", two ticks).")
        retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
        after, _ = read_sheet(run, sheet)
        wanted = {**before, rate_key: new_rate, type_key: other.name}
        differs = [f"{key[0]} / {key[1]}" + (f" / {key[2]}" if key[2] else "")
                   + f": \"{after.get(key)}\", expected \"{wanted[key]}\"" for key in wanted if after.get(key) != wanted[key]]
        log.append(f"Retrieve: \"{retrieved}\"; {len(after)} cells read"
                   + ("; all as expected." if not differs else ";\n  not as expected:\n  " + "\n  ".join(differs)))

        stored_before = stored_by_port(run.product, run.payloads, port_keys)
        stored_after = stored_by_port(run.product, run.stored_now(), port_keys)
        changed = [key for key in port_keys if stored_before[key] != stored_after[key]]
        type_field = cm.shown_fields(cm.property_by_key(run.product, TYPE_KEY))[0].name
        types_before = list(stored_before[TYPE_KEY][type_field])
        types_after = list(stored_after[TYPE_KEY][type_field])
        port_index = [port for port, _ in sheet.columns].index(PORT)
        types_other_same = [value for index, value in enumerate(types_before) if index != port_index] == [
            value for index, value in enumerate(types_after) if index != port_index]
        rate_field = cm.shown_fields(cm.property_by_key(run.product, RATE_KEY))
        rate_diffs = [field.name for field in rate_field
                      if stored_before[RATE_KEY][field.name] != stored_after[RATE_KEY][field.name]]
        log.append(f"Simulator: settings changed {changed}; output types {types_before} -> {types_after}; "
                   f"{RATE_KEY} fields changed {rate_diffs}.")
        checks = {
            f"Save: \"{wanted_save}\" and two ticks \"Saved and confirmed by the device\"": (
                saved == wanted_save and marks == {("tick", cm.SAVED_MARK): 2} and seconds is not None),
            f"after Retrieve {PORT_LABEL} shows {RATE_LABEL} \"{new_rate}\" and output type \"{other.name}\"": (
                after.get(rate_key) == new_rate and after.get(type_key) == other.name),
            "after Retrieve every other list and chip of every port shows what it showed before": (
                len(after) == len(before) and not differs),
            f"the simulator stores changes only in {PORT_LABEL}: its {RATE_LABEL} rate and output type; other ports' "
            "rates and output types as before": (
                set(changed) == {RATE_KEY, TYPE_KEY} and types_other_same
                and types_after[port_index] != types_before[port_index] and len(rate_diffs) == 1),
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
