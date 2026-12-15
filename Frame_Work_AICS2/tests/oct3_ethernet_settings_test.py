"""OCT-024: Ethernet settings.

Setup: simulator for OCT3-NS7700T at 1 Hz (factory Ethernet values: INS IP type DHCP, INS IP 192.168.1.10, subnet
255.255.255.0, gateway 192.168.1.1, INS TCP server port 9595; its stored settings are read directly before AICS
connects); AICS connects and opens Configuration; the Ethernet tab is selected (it reads).
Steps (workbook OCT-024): read the tab; INS IP type "Static", INS IP 192.168.1.50, Subnet mask 255.255.255.0, Gateway
192.168.1.1, INS TCP server port 9596; Save; Retrieve. Then empty INS IP's fourth box and Save, Reset; type 256 in its
first box and Save, Reset. Then put the factory values back (192.168.1.10, port 9595, DHCP: workbook automation
note) and Save; end AICS and read the simulator's stored Ethernet settings.
Expected:
  - IP addresses (INS IP, subnet mask, gateway, server IP) have one box per number (4), the MAC address 6 boxes, all
    read only, each a pair of hexadecimal digits; Device type offers only "Server";
  - the Save writes the settings that differ from the device (INS IP type, INS IP, port: subnet and gateway already
    hold these values) and ends ". Restart the device to use the new settings." ("Saved 3 of 3 settings. ..."), one
    tick each; Retrieve shows the new values;
  - an empty box: "<label>: fill every box. Nothing was saved." and 256: "<label> value should be between 0 to 255.
    Nothing was saved.", each with one cross; Reset brings the values back. The label is the descriptor's field name
    ("ip"), a defect of its own (OCT-019), so only the rest of the text is checked here;
  - putting the factory values back saves the same three settings, and the simulator then stores exactly what it held
    before the test.
Side effects: none left on the simulator (the factory values are written back); the simulator is stopped.
"""

import re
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
ETHERNET = "Ethernet settings"
ADDRESSES = ["eth.insIp", "eth.subnet", "eth.gateway", "eth.serverIp"]
KEYS = ["eth.ipType"] + ADDRESSES + ["eth.mac", "eth.serverPort", "eth.insPort", "eth.deviceType"]
NEW = {"eth.ipType": "Static", "eth.insIp": [192, 168, 1, 50], "eth.subnet": [255, 255, 255, 0],
       "eth.gateway": [192, 168, 1, 1], "eth.insPort": 9596}
FILL_EVERY_BOX = ": fill every box"  # OctetsEditor
OCTET_RANGE = " value should be between 0 to 255"
HEX_PAIR = re.compile(r"^[0-9A-Fa-f]{2}$")


def read_tab(run, tab):
    """{key: shown value}: the chosen segment, the boxes' texts, the port text, the list's value."""
    shown = {"eth.ipType": next((name for name, on in cv.chip_states(run, tab, "eth.ipType").items() if on), None)}
    for key in ADDRESSES + ["eth.mac"]:
        shown[key] = [box.value for box in cv.setting_edits(run, tab, key)]
    for key in ("eth.serverPort", "eth.insPort"):
        boxes = cv.setting_edits(run, tab, key)
        shown[key] = boxes[0].value if boxes else None
    inputs, _ = cv.control_inputs(run.config.items(), run.product, tab, run.software, "eth.deviceType")
    combos = [item for item in inputs or [] if item.kind == "ComboBox"]
    shown["eth.deviceType"] = combos[0].value if combos else None
    return shown


def set_values(run, tab, values):
    """Choose the IP type first (the INS IP boxes are read-only with DHCP), then type the boxes; return what missed."""
    missed = []
    if "eth.ipType" in values and values["eth.ipType"] == "Static":
        missed += cv.set_chips(run, tab, "eth.ipType", {"Static": True})
    for key in ADDRESSES:
        if key in values:
            boxes = cv.setting_edits(run, tab, key)
            if len(boxes) != len(values[key]):
                missed.append(key)
                continue
            for box, octet in zip(boxes, values[key]):
                if box.value != str(octet):
                    cv.set_text(box, str(octet))
    if "eth.insPort" in values:
        boxes = cv.setting_edits(run, tab, "eth.insPort")
        if boxes:
            cv.set_text(boxes[0], str(values["eth.insPort"]))
        else:
            missed.append("eth.insPort")
    if "eth.ipType" in values and values["eth.ipType"] != "Static":
        missed += cv.set_chips(run, tab, "eth.ipType", {values["eth.ipType"]: True})
    return missed


def as_shown(values):
    shown = {}
    for key, value in values.items():
        shown[key] = [str(octet) for octet in value] if isinstance(value, list) else str(value)
    return shown


def main():
    row = Row(
        "OCT-024",
        "Ethernet settings",
        "IP addresses have one box per number, MAC read only in hexadecimal pairs, Device type only Server; Static IP, "
        "address and port save with \". Restart the device to use the new settings.\"; an empty box and 256 are "
        "refused with \"Nothing was saved.\".",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tab = next(tab for tab in cm.tabs(run.product, run.software) if tab.name == ETHERNET)
        props = {key: cm.property_by_key(run.product, key) for key in KEYS}
        read_text, _ = run.config.select_tab(ETHERNET)
        before = read_tab(run, tab)
        mac_boxes = cv.setting_edits(run, tab, "eth.mac")
        mac_read_only = [box.wrapper().iface_value.CurrentIsReadOnly for box in mac_boxes]
        inputs, _ = cv.control_inputs(run.config.items(), run.product, tab, run.software, "eth.deviceType")
        combos = [item for item in inputs or [] if item.kind == "ComboBox"]
        device_types = cv.list_entries(run.window, combos[0]) if combos else []
        log.append(f"{ETHERNET}: \"{read_text}\"; shown {before}; MAC boxes read only {mac_read_only}; Device type "
                   f"entries {device_types}.")
        factory = {"eth.ipType": before["eth.ipType"],
                   "eth.insIp": [int(text) for text in before["eth.insIp"]],
                   "eth.insPort": int(before["eth.insPort"])}

        missed = set_values(run, tab, NEW)
        changed = [props[key] for key in ("eth.ipType", "eth.insIp", "eth.subnet", "eth.gateway", "eth.insPort")
                   if as_shown({key: NEW[key]})[key] != before[key]]
        saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
        marks = cv.mark_summary(run.config.marks())
        log.append(f"New values {NEW}: Save \"{saved}\"" + (f" after {seconds:.2f} s" if seconds is not None else "")
                   + f"; marks {marks}" + (f"; not set {missed}" if missed else "") + ".")
        retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
        after_save = read_tab(run, tab)
        log.append(f"Retrieve: \"{retrieved}\"; shown {after_save}.")

        boxes = cv.setting_edits(run, tab, "eth.insIp")
        cv.set_text(boxes[3], "")
        empty_saved, _ = run.config.press_and_wait(cv.SAVE_TOOLTIP)
        empty_marks = cv.mark_summary(run.config.marks())
        empty_reset, _ = run.config.press_and_wait(cv.RESET_TOOLTIP)
        after_empty = read_tab(run, tab)
        log.append(f"INS IP fourth box emptied: Save \"{empty_saved}\"; marks {empty_marks}; Reset \"{empty_reset}\"; "
                   f"INS IP {after_empty['eth.insIp']}.")
        boxes = cv.setting_edits(run, tab, "eth.insIp")
        cv.set_text(boxes[0], "256")
        big_saved, _ = run.config.press_and_wait(cv.SAVE_TOOLTIP)
        big_marks = cv.mark_summary(run.config.marks())
        big_reset, _ = run.config.press_and_wait(cv.RESET_TOOLTIP)
        after_big = read_tab(run, tab)
        log.append(f"INS IP first box 256: Save \"{big_saved}\"; marks {big_marks}; Reset \"{big_reset}\"; INS IP "
                   f"{after_big['eth.insIp']}.")

        missed_back = set_values(run, tab, factory)
        back_saved, back_seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
        back_marks = cv.mark_summary(run.config.marks())
        log.append(f"Factory values back {factory}: Save \"{back_saved}\""
                   + (f" after {back_seconds:.2f} s" if back_seconds is not None else "") + f"; marks {back_marks}"
                   + (f"; not set {missed_back}" if missed_back else "") + ".")
        stored = run.stored_now()
        differs = [key for key in KEYS if props[key].readable and stored.get(key) != run.payloads.get(key)]
        log.append(f"Stored after ending AICS: Ethernet settings differing from before the test: {differs or 'none'}.")

        def refused(text, found, tail):
            return (bool(text) and text.endswith(tail + cm.NOT_SAVED) and len(found) == 1
                    and next(iter(found)) == ("cross", text[:-len(cm.NOT_SAVED)]))

        wanted_new = {**before, **as_shown(NEW)}
        checks = {
            "INS IP, subnet mask, gateway and server IP have 4 boxes each, the MAC address 6": (
                all(len(before[key]) == 4 for key in ADDRESSES) and len(before["eth.mac"]) == 6),
            "the MAC boxes are read only and each shows a pair of hexadecimal digits": (
                len(mac_read_only) == 6 and all(mac_read_only)
                and all(HEX_PAIR.match(text or "") for text in before["eth.mac"])),
            "Device type offers only \"Server\"": device_types == ["Server"] and before["eth.deviceType"] == "Server",
            "every new value was set": not missed,
            f"the Save writes INS IP type, INS IP and port: \"{cm.save_message(changed)}\" with one tick each": (
                saved == cm.save_message(changed) and saved.endswith(". Restart the device to use the new settings.")
                and marks == {("tick", cm.SAVED_MARK): len(changed)}),
            "Retrieve shows the new values (Static, 192.168.1.50, 255.255.255.0, 192.168.1.1, 9596)": (
                after_save == wanted_new),
            "an empty box: \"<label>: fill every box. Nothing was saved.\" with one cross; Reset brings it back": (
                refused(empty_saved, empty_marks, FILL_EVERY_BOX) and empty_reset == cm.RESET_DONE
                and after_empty == after_save),
            "256: \"<label> value should be between 0 to 255. Nothing was saved.\" with one cross; Reset brings it "
            "back": (refused(big_saved, big_marks, OCTET_RANGE) and big_reset == cm.RESET_DONE
                     and after_big == after_save),
            f"the factory values save back: \"{cm.save_message(changed)}\"": (
                not missed_back and back_saved == cm.save_message(changed)
                and back_marks == {("tick", cm.SAVED_MARK): len(changed)}),
            "the simulator then stores exactly the Ethernet settings it held before the test": not differs,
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
