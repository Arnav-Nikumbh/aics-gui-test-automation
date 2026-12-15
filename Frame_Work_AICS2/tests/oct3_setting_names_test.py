"""OCT-019: Setting names in tooltips and messages (simulator).

Setup: simulator for OCT3-NS7700T at 1 Hz; AICS connects and opens Configuration.
Steps: show every tab with settings and read the tooltip of every text box (a number box: "<label>: <min> to <max>
<unit>", only with both limits; an address box: "<label>, byte <n>"); then, one at a time, Save an invalid value in
MESSAGES (Reference system heading 400, GNSS speed threshold -1, Barometric pressure offset 1001, INS IP address
with 256 in its first box: OctetsEditor "... value should be between 0 to 255"; its boxes are read-only while INS IP
type is DHCP, so "Static" is chosen first when they are), read the tab message and the cross, and Retrieve.
Expected (workbook OCT-019): tooltips and messages name the setting as the screen shows it (e.g. "Reference system
heading must be between -180 and 360 deg"), never an internal name:
  - no tooltip's label is the internal name of a field (the descriptor's field "name" of a field without a
    "label", which AICS shows in its place: config_model.Field.label falls back to it as AICS does);
  - each of the four messages starts with the setting's name as the tab shows it (its row label).
The workbook's automation note expects this to fail ("refHeading: -180 to 360 deg", "minSog must be between 0 and -
m/s", "ip: fill every box"): a probable AICS defect, reported, not worked around.
Side effects: none kept (every invalid value is refused; Retrieve after each); the simulator is stopped.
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
# (setting name as the tab shows it, descriptor key, text typed into its first box)
MESSAGES = [
    ("Reference system heading", "mag.refHeading", "400"),
    ("GNSS speed threshold", "gnss.speedThreshold", "-1"),
    ("Barometric pressure offset", "baro.offset", "1001"),
    ("INS IP address", "eth.insIp", "256"),
]


def tooltip_label(tooltip):
    """The label part of a box tooltip: before ", byte " (an address box) or before ": " (a number box)."""
    if ", byte " in tooltip:
        return tooltip.split(", byte ")[0]
    return tooltip.split(": ")[0]


def main():
    row = Row(
        "OCT-019",
        "Setting names in tooltips and messages",
        "Tooltips and messages name the setting as the screen shows it (e.g. \"Reference system heading must be "
        "between -180 and 360 deg\"), never an internal name.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tabs = {tab.name: tab for tab in cm.tabs(run.product, run.software)}
        internal, tab_of = {}, {}
        for tab in tabs.values():
            for prop in cm.settings_of(tab, run.product, run.software):
                tab_of[prop.key] = tab
                for item in cm.shown_fields(prop):
                    if item.label == item.name:
                        internal.setdefault(item.name, []).append(prop.name)
        log.append("Fields without a label in the descriptor (AICS shows the internal name): " + ", ".join(
            f"{name} ({', '.join(sorted(set(props)))})" for name, props in sorted(internal.items())) + ".")

        internal_tooltips, tooltips_read, internal_boxes = [], 0, 0
        for tab in tabs.values():
            run.config.select_tab(tab.name)
            items = run.config.items()
            tips = [item.help for item in items[cv.content_start(items):cv.end_of_content(items)]
                    if item.kind == "Edit" and item.help]
            tooltips_read += len(tips)
            internal_boxes += sum(1 for tip in tips if tooltip_label(tip) in internal)
            seen = []  # each text once (Server IP's boxes repeat INS IP's "ip, byte n"; the two TCP ports share one)
            for tip in tips:
                if tip not in seen:
                    seen.append(tip)
            bad = [tip for tip in seen if tooltip_label(tip) in internal]
            internal_tooltips += [f"{tab.name}: \"{tip}\"" for tip in bad]
            if seen:
                log.append(f"{tab.name}: {len(tips)} box tooltips: {seen}" + (f"; with an internal name: {bad}"
                                                                               if bad else "") + ".")

        wrong_messages = []
        for name, key, typed in MESSAGES:
            tab = tab_of[key]
            run.config.select_tab(tab.name)
            edits = cv.setting_edits(run, tab, key)
            if key == "eth.insIp" and edits and edits[0].wrapper().iface_value.CurrentIsReadOnly:
                # The address boxes are read-only while INS IP type is DHCP (UIA SetValue then fails with COMError
                # 0x80131509, seen 2026-12-15): choose Static first; the Save is refused with it
                inputs, _ = cv.control_inputs(run.config.items(), run.product, tab, run.software, "eth.ipType")
                static = [item for item in inputs or [] if item.kind == "Button" and item.name == "Static"]
                if static:
                    cv.toggle(static[0])
                    log.append(f"{name}: its boxes are read-only with INS IP type DHCP; \"Static\" chosen first.")
                edits = cv.setting_edits(run, tab, key)
            if not edits or edits[0].wrapper().iface_value.CurrentIsReadOnly:
                wrong_messages.append(f"{name}: box not found or read-only")
                continue
            cv.set_text(edits[0], typed)
            saved, _ = run.config.press_and_wait(cv.SAVE_TOOLTIP)
            marks = cv.mark_summary(run.config.marks())
            retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
            ok = (saved or "").startswith(name)
            log.append(f"{name}: typed \"{typed}\" in its first box, Save: \"{saved}\"; marks {marks or 'none'}; "
                       f"Retrieve \"{retrieved}\"" + ("" if ok else f"  <-- does not start with \"{name}\"") + ".")
            if not ok:
                wrong_messages.append(f"{name}: \"{saved}\"")
        if internal_tooltips:
            log.append(f"Tooltips with an internal name: {internal_boxes} of {tooltips_read} boxes, "
                       f"{len(internal_tooltips)} different texts:\n  " + "\n  ".join(internal_tooltips))
        if wrong_messages:
            log.append("Messages not naming the setting:\n  " + "\n  ".join(wrong_messages))
        checks = {
            f"no box tooltip uses an internal field name ({tooltips_read} tooltips read)": (
                tooltips_read > 0 and not internal_tooltips),
            "the messages for Reference system heading, GNSS speed threshold, Barometric pressure offset and INS IP "
            "address start with the setting's name": not wrong_messages,
        }
        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if not passed:
            row.remarks = ("Likely AICS defect (workbook OCT-019; Frame_Work_AICS2/defects/"
                           "OCT-019_internal_setting_names.md): internal field names shown. "
                           + f"{internal_boxes} of {tooltips_read} box tooltips ({len(internal_tooltips)} different "
                           "texts), e.g. "
                           + ", ".join(tip.split(': ', 1)[1] for tip in internal_tooltips[:3])
                           + f"; {len(wrong_messages)} of {len(MESSAGES)} messages, e.g. "
                           + ", ".join(wrong_messages[:2]))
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
