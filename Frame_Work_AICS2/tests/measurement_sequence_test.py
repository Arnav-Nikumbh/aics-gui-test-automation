"""GEN-058: Measurement sequence: unique priorities.

Setup: simulator for PRODUCT (OCT3-NS7700T) at 1 Hz; its stored settings are read directly before AICS connects
(helpers/device_link.py); AICS connects and opens Configuration; the Platform tab is selected (it reads).
Steps on the sequence SEQUENCE (Heading measurement sequence; one priority list per offered source, found among the
sequence's inputs by its tooltip "Priority of <source>"):
  1. open the first list and read its entries;
  2. give a second source the priority the first-priority source has ("1") and Save; Reset;
  3. set every source to "-" and Save; Reset;
  4. set unique priorities in a new order (the first three offered sources: the second one 1, the first 2, the third
     3; the rest "-") and Save; Retrieve; end AICS and read the simulator's stored sequence.
Expected (workbook GEN-058; SequenceTable.read, SettingsTab.save):
  - each list offers "-" (en dash, unused) and "1" to "<number of offered sources>";
  - the same priority twice: "Select unique priority of <sequence name in lower case>. Nothing was saved." and one
    cross with "Select unique priority of <...>";
  - every source "-": "<sequence name>: choose at least one source. Nothing was saved." and one cross with that text;
  - unique priorities: "Saved 1 of 1 settings" and one tick "Saved and confirmed by the device"; Retrieve shows the
    same priorities; the simulator stores the sources in that order (priority 1 first), unused places 0.
Side effects: the simulator's heading sequence changes; the simulator is stopped.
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
PLATFORM = "Platform settings"
SEQUENCE = "seq.heading"
PRIORITY_TIP = "Priority of "  # SequenceTable


def priority_lists(run, tab):
    """{source label: ComboBox item} of the sequence (read after a read or Reset, when every setting has a mark)."""
    inputs, _ = cv.control_inputs(run.config.items(), run.product, tab, run.software, SEQUENCE)
    return {item.help[len(PRIORITY_TIP):]: item for item in inputs or []
            if item.kind == "ComboBox" and item.help.startswith(PRIORITY_TIP)}


def shown_priorities(run, tab):
    return {label: item.value for label, item in priority_lists(run, tab).items()}


def set_priorities(run, tab, wanted, log):
    """Choose each source's priority text ({label: "1" / "-"}); return the labels whose list did not take it."""
    lists, missed = priority_lists(run, tab), []
    for label, text in wanted.items():
        if label not in lists:
            missed.append(label)
            continue
        if lists[label].value != text and not cv.choose(run.window, lists[label], text):
            missed.append(label)
    shown = shown_priorities(run, tab)
    missed += [label for label, text in wanted.items() if label not in missed and shown.get(label) != text]
    if missed:
        log.append(f"  Not set: {missed}; shown {shown}.")
    return missed


def save_and_read(run):
    saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
    return saved, seconds, cv.mark_summary(run.config.marks())


def main():
    row = Row(
        "GEN-058",
        "Measurement sequence: unique priorities",
        "The same priority twice: \"Select unique priority of <sequence name>. Nothing was saved.\"; every source "
        "\"-\": \"<sequence name>: choose at least one source. Nothing was saved.\"; unique priorities save and read "
        "back in the same order.",
    )
    run, log, fatal_error, checks = None, [], None, {}
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tab = next(tab for tab in cm.tabs(run.product, run.software) if tab.name == PLATFORM)
        prop = cm.property_by_key(run.product, SEQUENCE)
        item = cm.shown_fields(prop)[0]
        offered = cm.offered_sources(item)
        labels = [option.label for option in offered]
        read_text, _ = run.config.select_tab(PLATFORM)
        before = shown_priorities(run, tab)
        log.append(f"{PLATFORM}: \"{read_text}\". {prop.name}: device {run.values[SEQUENCE][item.name]}; lists "
                   f"{before}.")

        lists = priority_lists(run, tab)
        entries = cv.list_entries(run.window, lists[labels[0]]) if labels[0] in lists else []
        wanted_entries = [cm.UNUSED_PRIORITY] + [str(place) for place in range(1, len(offered) + 1)]
        log.append(f"Entries of \"{PRIORITY_TIP}{labels[0]}\": {entries}.")

        # 2. the same priority twice
        first = next((label for label, text in before.items() if text == "1"), labels[0])
        second = next(label for label in labels if label != first)
        missed = set_priorities(run, tab, {second: "1"}, log)
        duplicate_text, _, duplicate_marks = save_and_read(run)
        duplicate = cm.sequence_duplicate_message(prop)
        log.append(f"{second} set to \"1\" like {first}: Save \"{duplicate_text}\"; marks {duplicate_marks}.")
        reset_one, _ = run.config.press_and_wait(cv.RESET_TOOLTIP)

        # 3. every source unused
        missed += set_priorities(run, tab, {label: cm.UNUSED_PRIORITY for label in labels}, log)
        empty_text, _, empty_marks = save_and_read(run)
        empty = cm.sequence_empty_message(prop)
        log.append(f"Every source \"{cm.UNUSED_PRIORITY}\": Save \"{empty_text}\"; marks {empty_marks}.")
        reset_two, _ = run.config.press_and_wait(cv.RESET_TOOLTIP)
        after_reset = shown_priorities(run, tab)
        log.append(f"Reset: \"{reset_one}\", \"{reset_two}\"; lists {after_reset}.")

        # 4. unique priorities in a new order
        order = [labels[1], labels[0], labels[2]]
        wanted = {label: (str(order.index(label) + 1) if label in order else cm.UNUSED_PRIORITY) for label in labels}
        missed += set_priorities(run, tab, wanted, log)
        unique_text, unique_seconds, unique_marks = save_and_read(run)
        log.append(f"Priorities {wanted}: Save \"{unique_text}\""
                   + (f" after {unique_seconds:.2f} s" if unique_seconds is not None else "")
                   + f"; marks {unique_marks}.")
        retrieve_text, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
        read_back = shown_priorities(run, tab)
        log.append(f"Retrieve: \"{retrieve_text}\"; lists {read_back}.")
        stored = run.stored_now()
        stored_list = cm.shown_values(prop, stored[SEQUENCE])[item.name] if stored.get(SEQUENCE) else None
        codes = [next(option.value for option in offered if option.label == label) for label in order]
        wanted_list = codes + [0] * (item.count - len(codes))
        log.append(f"Stored sequence after ending AICS: {stored_list} (expected {wanted_list}: "
                   + ", ".join(f"{label} {code}" for label, code in zip(order, codes)) + ").")

        checks = {
            f"each priority list offers {', '.join(wanted_entries)}": entries == wanted_entries,
            "every priority was set as the step needed": not missed,
            f"the same priority twice: \"{duplicate}{cm.NOT_SAVED}\"": duplicate_text == duplicate + cm.NOT_SAVED,
            f"the same priority twice: one cross \"{duplicate}\"": duplicate_marks == {("cross", duplicate): 1},
            f"every source unused: \"{empty}{cm.NOT_SAVED}\"": empty_text == empty + cm.NOT_SAVED,
            f"every source unused: one cross \"{empty}\"": empty_marks == {("cross", empty): 1},
            f"Reset brings back the device's priorities": (
                reset_two == cm.RESET_DONE and after_reset == before),
            f"unique priorities save: \"{cm.save_message([prop])}\" and one tick \"{cm.SAVED_MARK}\"": (
                unique_text == cm.save_message([prop]) and unique_marks == {("tick", cm.SAVED_MARK): 1}),
            "Retrieve shows the same priorities": (
                retrieve_text == cm.read_message(len(cm.settings_of(tab, run.product, run.software)))
                and read_back == wanted),
            "the simulator stores the sources in priority order, unused places 0": (
                stored_list is not None and stored_list[:item.count] == wanted_list),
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
