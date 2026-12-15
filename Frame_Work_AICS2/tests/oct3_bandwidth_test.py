"""OCT-021: Bandwidth limits with OCT3-NS7700T frame sizes.

Setup: simulator for OCT3-NS7700T at 1 Hz (its stored settings are read directly before AICS connects); AICS connects
and opens Configuration on the Output tab (port sheet: one column per port). On the RS232 column every NMEA rate is set
to OFF first (the NMEA rates of a port count even when its output type is Binary: workbook open point 3); it stays OFF.
Steps (workbook OCT-021), each a set of choices in one port's column, then Save; a message not named is OFF:
  A: RS232 460800, NAV_PARA1, NAV_PARA2 and SENS_PARA at 200 Hz;
  B: the same with SENS_PARA at 100 Hz; then Retrieve;
  C: RS232 57600, NAV_PARA1 100 Hz only; then Retrieve (drops the refused choices);
  D: Ethernet, every binary message at 200 Hz (GPS_PARA, whose list stops at 5 Hz, at 5 Hz);
then Retrieve; end AICS and read the simulator's stored settings.
Expected (BandwidthCheck, rule "throughput": bit/s = sum of frame bytes x rate x 10 over the port's enabled messages,
frame bytes from the descriptor (NAV_PARA1 73, NAV_PARA2 81, SENS_PARA 81, GPS_PARA 57, PURE_INS 61); load = bit/s
/ baud; computed here by config_model.port_load and compared with the workbook's figures):
  - A needs 470000 bit/s, 102 % of 460800: "RS232 is overloaded: the chosen messages need 102 % of 460800 bit/s. Lower
    the rates or raise the baud rate. Nothing was saved." with a cross with that text on RS232's two rate settings
    (NMEA and Binary data rate) and nothing else marked;
  - B needs 389000 bit/s (84 %) and saves: "Saved <n> of <n> settings" for the settings that differ from the device
    (". The port settings changed: disconnect and connect again." when the baud is among them), one tick each;
    Retrieve shows B's values;
  - C needs 73000 bit/s, 127 % of 57600: the same overload message with 127 % and 57600, crosses as in A; after
    Retrieve RS232 shows B's values again (nothing of C was sent);
  - D saves (Ethernet is not in the rule's ports, so it is never checked): "Saved 1 of 1 settings", one tick;
  - Retrieve shows RS232 with B's values and Ethernet with D's; the simulator stores RS232's baud 460800, B's binary
    rates, NMEA all OFF, and D's Ethernet rates.
Messages are read from the label's tooltip (its whole text); a cut-off screen text is logged as an observation.
Side effects: the simulator's RS232 baud and rates and the Ethernet binary rates change; the simulator is stopped.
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
BAUD_ROW = "Baud rate"
NMEA_CAPTION, BINARY_CAPTION = "NMEA DATA RATE · HZ", "BINARY DATA RATE · HZ"
EVERY = "every"
SCENARIOS = [  # (name, port, baud or None, {binary message: Hz} or EVERY, workbook bit/s or None, saves)
    ("A", "RS232", 460800, {"NAV_PARA1": 200, "NAV_PARA2": 200, "SENS_PARA": 200}, 470000, False),
    ("B", "RS232", 460800, {"NAV_PARA1": 200, "NAV_PARA2": 200, "SENS_PARA": 100}, 389000, True),
    ("C", "RS232", 57600, {"NAV_PARA1": 100}, 73000, False),
    ("D", "ETH", None, EVERY, None, True),
]
EVERY_HZ = 200


def option_for(item, hz):
    """The raw value of the highest entry of the item's list at or below ``hz`` (0 = OFF)."""
    return max((option.value for option in item.options if cm.leading_number(option.label) <= hz),
               key=lambda value: cm.rate_hz(item, value))


def cell_values(run, tab, port, items, caption):
    combos = {item.label: cv.sheet_combo(run, tab, item.label, port, caption) for item in items}
    return {label: (combo.value if combo is not None else None) for label, combo in combos.items()}


def main():
    row = Row(
        "OCT-021",
        "Bandwidth limits with OCT3-NS7700T frame sizes",
        "A (RS232 460800, three messages at 200 Hz) is refused with 102 %; B (SENS_PARA 100 Hz) saves; C (57600, "
        "NAV_PARA1 100 Hz) is refused with 127 %; D (Ethernet, every message at 200 Hz) saves, Ethernet not checked.",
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
        props = {key: cm.property_by_key(run.product, key)
                 for key in ("baud.rs232", "nmeaRate.rs232", "binRate.rs232", "binRate.eth")}
        baud_item = cm.shown_fields(props["baud.rs232"])[0]
        nmea_items = cm.shown_fields(props["nmeaRate.rs232"])
        binary_items = cm.shown_fields(props["binRate.rs232"])
        device = {key: dict(run.values[key]) for key in props}
        log.append(f"{tab.name}: \"{read_text}\". Device before: RS232 baud "
                   f"{cm.option_text(baud_item, device['baud.rs232'][baud_item.name], unit='')}, RS232 NMEA "
                   + ", ".join(f"{item.label} {cm.option_text(item, device['nmeaRate.rs232'][item.name], unit='')}"
                               for item in nmea_items) + "; RS232 binary "
                   + ", ".join(f"{item.label} {cm.option_text(item, device['binRate.rs232'][item.name], unit='')}"
                               for item in binary_items) + "; Ethernet binary "
                   + ", ".join(f"{item.label} {cm.option_text(item, device['binRate.eth'][item.name], unit='')}"
                               for item in binary_items) + f". Frame bytes "
                   f"{cm.bandwidth_rule(run.product)['params']['frameBytes']}.")

        missed = []
        ui = {key: dict(values) for key, values in device.items()}  # what the inputs hold now
        nmea_off = {item.name: option_for(item, 0) for item in nmea_items}
        for item in nmea_items:
            if not cv.choose_in_sheet(run, tab, item.label, "RS232", cm.option_text(item, nmea_off[item.name], unit=""),
                                      NMEA_CAPTION):
                missed.append(f"RS232 NMEA {item.label} OFF")
        ui["nmeaRate.rs232"] = nmea_off
        log.append(f"RS232 NMEA rates set to OFF ({'all taken' if not missed else missed}).")

        results = {}
        for name, port, baud, rates, workbook_bits, saves in SCENARIOS:
            rate_key = "binRate.rs232" if port == "RS232" else "binRate.eth"
            hz_of = {item.label: (EVERY_HZ if rates == EVERY else rates.get(item.label, 0)) for item in binary_items}
            chosen = {item.name: option_for(item, hz_of[item.label]) for item in binary_items}
            if baud is not None:
                baud_value = next(option.value for option in baud_item.options
                                  if cm.leading_number(option.label) == baud)
                if not cv.choose_in_sheet(run, tab, BAUD_ROW, port, cm.option_text(baud_item, baud_value, unit="")):
                    missed.append(f"{name}: {port} baud {baud}")
                ui["baud.rs232"] = {baud_item.name: baud_value}
            for item in binary_items:
                text = cm.option_text(item, chosen[item.name], unit="")
                if not cv.choose_in_sheet(run, tab, item.label, port, text, BINARY_CAPTION):
                    missed.append(f"{name}: {port} {item.label} {text}")
            ui[rate_key] = chosen
            changed = [props[key] for key in props if ui[key] != device[key]]
            port_rates = {key: ui[key] for key in cm.rate_keys_of(run.product, port) if key in ui}
            bits = None
            percent = None
            if baud is not None:
                percent = cm.port_load(run.product, port, baud, port_rates)
                bits = percent * baud / 100
            saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
            on_screen = cv.shown_message(run.config.items())
            marks = cv.mark_summary(run.config.marks())
            results[name] = {"percent": percent, "bits": bits, "saved": saved, "marks": marks, "changed": changed,
                             "chosen": chosen, "cut": on_screen if on_screen != saved else None}
            log.append(f"{name}: {port}" + (f" baud {baud}" if baud else "") + ", binary "
                       + ", ".join(f"{item.label} {cm.option_text(item, chosen[item.name], unit='')}"
                                   for item in binary_items)
                       + (f"; {bits:.0f} bit/s (workbook {workbook_bits}), load {percent:.2f} %" if bits is not None
                          else "; Ethernet: no load rule") + f"; settings differing from the device "
                       f"{[prop.key for prop in changed]}; Save \"{saved}\""
                       + (f" after {seconds:.2f} s" if seconds is not None else "") + f"; marks {marks or 'none'}.")
            if saves and saved == cm.save_message(changed):
                device.update({prop.key: dict(ui[prop.key]) for prop in changed})
            if name in ("B", "C"):
                retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
                ui = {key: dict(values) for key, values in device.items()}
                shown = cell_values(run, tab, "RS232", binary_items, BINARY_CAPTION)
                shown_baud = cv.sheet_combo(run, tab, BAUD_ROW, "RS232")
                results[name]["after_retrieve"] = (shown_baud.value if shown_baud else None, shown)
                log.append(f"  Retrieve: \"{retrieved}\"; RS232 baud "
                           f"\"{shown_baud.value if shown_baud else None}\", binary {shown}.")

        retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
        final_rs232 = cell_values(run, tab, "RS232", binary_items, BINARY_CAPTION)
        final_eth = cell_values(run, tab, "ETH", binary_items, BINARY_CAPTION)
        log.append(f"Final Retrieve: \"{retrieved}\"; RS232 binary {final_rs232}; Ethernet binary {final_eth}.")
        cut = [result["cut"] for result in results.values() if result["cut"]]
        if cut:
            log.append(f"Observation: {len(cut)} message(s) shown cut off on screen (the tooltip has the whole text), "
                       f"e.g. \"{cut[0]}\".")
        stored = run.stored_now()
        stored_values = {key: cm.shown_values(props[key], stored[key]) if stored.get(key) else None for key in props}
        log.append(f"Stored after ending AICS: {stored_values}.")

        def texts(chosen):
            return {item.label: cm.option_text(item, chosen[item.name], unit="") for item in binary_items}

        def overload_ok(name, baud):
            result = results[name]
            message = cm.overload_message("RS232", result["percent"], baud)
            return (result["saved"] == message + cm.OVERLOAD_TAIL
                    and result["marks"] == {("cross", message): len(cm.rate_keys_of(run.product, "RS232"))})

        a, b, c, d = (results[name] for name in "ABCD")
        b_text = texts(b["chosen"])
        baud_460800 = next(option.value for option in baud_item.options if cm.leading_number(option.label) == 460800)
        checks = {
            "every list took the value chosen": not missed,
            f"the frame sizes give the workbook's bit/s: A {a['bits']:.0f}, B {b['bits']:.0f}, C {c['bits']:.0f} "
            "(470000, 389000, 73000)": (round(a["bits"]) == 470000 and round(b["bits"]) == 389000
                                        and round(c["bits"]) == 73000),
            "A is refused: \"RS232 is overloaded: the chosen messages need 102 % of 460800 bit/s. Lower the rates or "
            "raise the baud rate. Nothing was saved.\" with a cross on RS232's two rate settings only": (
                overload_ok("A", 460800) and "102 %" in a["saved"]),
            f"B saves: \"{cm.save_message(b['changed'])}\" with one tick per setting": (
                b["saved"] == cm.save_message(b["changed"])
                and b["marks"] == {("tick", cm.SAVED_MARK): len(b["changed"])}),
            "after B, Retrieve shows RS232 460800 and B's binary rates": (
                b.get("after_retrieve") == (cm.option_text(baud_item, baud_460800, unit=""), b_text)),
            "C is refused: \"... need 127 % of 57600 bit/s ...\" with a cross on RS232's two rate settings only": (
                overload_ok("C", 57600) and "127 %" in c["saved"]),
            "after C, Retrieve shows B's RS232 values again (nothing of C was sent)": (
                c.get("after_retrieve") == (cm.option_text(baud_item, baud_460800, unit=""), b_text)),
            "D (Ethernet, every binary message at its highest rate up to 200 Hz) saves: \"Saved 1 of 1 settings\" with "
            "one tick (Ethernet is not checked)": (
                d["saved"] == cm.save_message([props["binRate.eth"]]) and d["marks"] == {("tick", cm.SAVED_MARK): 1}),
            "the final Retrieve shows RS232 with B's rates and Ethernet with D's": (
                final_rs232 == b_text and final_eth == texts(d["chosen"])),
            "the simulator stores RS232 460800, B's binary rates, NMEA all OFF and D's Ethernet rates": (
                stored_values["baud.rs232"] == {baud_item.name: baud_460800}
                and stored_values["binRate.rs232"] == b["chosen"]
                and stored_values["nmeaRate.rs232"] == nmea_off
                and stored_values["binRate.eth"] == d["chosen"]),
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
