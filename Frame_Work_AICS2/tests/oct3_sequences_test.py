"""OCT-022: Measurement sequences of OCT3-NS7700T.

Setup: simulator for OCT3-NS7700T at 1 Hz; its stored settings are read directly before AICS connects; AICS connects
and opens Configuration; the Platform tab is selected (it reads).
Steps, for each of the five sequences (the Platform tab's sequence settings; a source's priority list is found among
the setting's inputs by its tooltip "Priority of <source>"):
  1. read the sources it offers (the lists' tooltips, in order);
  2. give two sources priority "1" and Save; Reset;
then give every sequence a new valid order (every source used, the offered order reversed, or turned by one if that is
what the device has) and Save once; Retrieve; end AICS and read the simulator's stored sequences.
Expected (workbook OCT-022; SequenceTable, SettingsTab.save):
  - sources: Heading GNSS, MAG, EXT MAG, EXT HDG, Dual Ant; Horizontal speed GNSS, EXT VEL, EXT SPD, ODO, CAN SPD;
    Vertical speed GNSS, PRES, EXT; Position GNSS, EXT; Altitude GNSS, Barometer, EXT POS, EXT ALT;
  - each duplicate: "Select unique priority of <sequence name in lower case>. Nothing was saved." and one cross with
    "Select unique priority of <...>"; Reset brings back the device's priorities;
  - the valid orders save: "Saved <n> of <n> settings" (n = the sequences changed) with one tick each; Retrieve shows
    the same priorities; the simulator stores each sequence's sources in priority order (priority 1 first), unused
    places 0.
Side effects: the simulator's five sequences change; the simulator is stopped.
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
PRIORITY_TIP = "Priority of "  # SequenceTable
WORKBOOK_SOURCES = {  # sequence name -> sources, as the workbook lists them
    "Heading measurement sequence": ["GNSS", "MAG", "EXT MAG", "EXT HDG", "Dual Ant"],
    "Horizontal speed measurement sequence": ["GNSS", "EXT VEL", "EXT SPD", "ODO", "CAN SPD"],
    "Vertical speed measurement sequence": ["GNSS", "PRES", "EXT"],
    "Position measurement sequence": ["GNSS", "EXT"],
    "Altitude measurement sequence": ["GNSS", "Barometer", "EXT POS", "EXT ALT"],
}


def priority_lists(run, tab, key):
    """{source label: ComboBox item} of one sequence, in tree order (after a read or Reset: every setting has a mark)."""
    inputs, _ = cv.control_inputs(run.config.items(), run.product, tab, run.software, key)
    return {item.help[len(PRIORITY_TIP):]: item for item in inputs or []
            if item.kind == "ComboBox" and item.help.startswith(PRIORITY_TIP)}


def shown_priorities(run, tab, key):
    return {label: item.value for label, item in priority_lists(run, tab, key).items()}


def set_priorities(run, tab, key, wanted):
    """Choose each source's priority text ({label: "1" / "-"}); return the labels whose list did not take it."""
    lists, missed = priority_lists(run, tab, key), []
    for label, text in wanted.items():
        if label not in lists:
            missed.append(label)
        elif lists[label].value != text and not cv.choose(run.window, lists[label], text):
            missed.append(label)
    shown = shown_priorities(run, tab, key)
    return missed + [label for label, text in wanted.items() if label not in missed and shown.get(label) != text]


def main():
    row = Row(
        "OCT-022",
        "Measurement sequences of OCT3-NS7700T",
        "The five sequences offer the workbook's sources; two sources at the same priority give \"Select unique "
        "priority of <sequence>. Nothing was saved.\" for each; a valid order saves and reads back the same.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or Configuration did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        tab = next(tab for tab in cm.tabs(run.product, run.software) if tab.name == PLATFORM)
        read_text, _ = run.config.select_tab(PLATFORM)
        sequences = [prop for prop in cm.settings_of(tab, run.product, run.software) if cm.is_sequence(prop)]
        log.append(f"{PLATFORM}: \"{read_text}\"; sequences {[prop.name for prop in sequences]}.")

        sources, before, missed, duplicates = {}, {}, [], {}
        for prop in sequences:
            before[prop.key] = shown_priorities(run, tab, prop.key)
            labels = list(before[prop.key])
            sources[prop.name] = labels
            log.append(f"{prop.name}: device {run.values[prop.key][cm.shown_fields(prop)[0].name]}; lists "
                       f"{before[prop.key]}.")
            if len(labels) < 2:
                missed.append(f"{prop.name}: {len(labels)} source(s)")
                continue
            not_set = set_priorities(run, tab, prop.key, {labels[0]: "1", labels[1]: "1"})
            missed += [f"{prop.name} {label}" for label in not_set]
            saved, _ = run.config.press_and_wait(cv.SAVE_TOOLTIP)
            marks = cv.mark_summary(run.config.marks())
            reset, _ = run.config.press_and_wait(cv.RESET_TOOLTIP)
            after_reset = shown_priorities(run, tab, prop.key)
            duplicates[prop.key] = (saved, marks, reset, after_reset)
            log.append(f"  {labels[0]} and {labels[1]} at \"1\": Save \"{saved}\"; marks {marks}; Reset \"{reset}\"; "
                       f"lists {after_reset}.")

        wanted, changed = {}, []
        for prop in sequences:
            labels = sources[prop.name]
            order = list(reversed(labels))
            wanted[prop.key] = {label: str(order.index(label) + 1) for label in labels}
            if wanted[prop.key] == before[prop.key]:
                order = labels[1:] + labels[:1]
                wanted[prop.key] = {label: str(order.index(label) + 1) for label in labels}
            missed += [f"{prop.name} {label}" for label in set_priorities(run, tab, prop.key, wanted[prop.key])]
            if wanted[prop.key] != before[prop.key]:
                changed.append(prop)
        saved, seconds = run.config.press_and_wait(cv.SAVE_TOOLTIP)
        marks = cv.mark_summary(run.config.marks())
        log.append(f"New orders {wanted}: Save \"{saved}\"" + (f" after {seconds:.2f} s" if seconds is not None else "")
                   + f"; marks {marks}.")
        retrieved, _ = run.config.press_and_wait(cv.RETRIEVE_TOOLTIP, cv.READ_TIMEOUT)
        read_back = {prop.key: shown_priorities(run, tab, prop.key) for prop in sequences}
        log.append(f"Retrieve: \"{retrieved}\"; lists {read_back}.")
        stored = run.stored_now()
        stored_wrong = []
        for prop in sequences:
            item = cm.shown_fields(prop)[0]
            offered = cm.offered_sources(item)
            in_order = sorted(wanted[prop.key], key=lambda label: int(wanted[prop.key][label]))
            codes = [next(option.value for option in offered if option.label == label) for label in in_order]
            expected = codes + [0] * (item.count - len(codes))
            got = cm.shown_values(prop, stored[prop.key])[item.name] if stored.get(prop.key) else None
            log.append(f"Stored {prop.name}: {got} (expected {expected}).")
            if got is None or list(got[:item.count]) != expected:
                stored_wrong.append(prop.name)

        wrong_sources = {name: labels for name, labels in sources.items() if WORKBOOK_SOURCES.get(name) != labels}
        missing = [name for name in WORKBOOK_SOURCES if name not in sources]
        bad_duplicates = []
        for prop in sequences:
            message = cm.sequence_duplicate_message(prop)
            result = duplicates.get(prop.key)
            if (result is None or result[0] != message + cm.NOT_SAVED or result[1] != {("cross", message): 1}
                    or result[2] != cm.RESET_DONE or result[3] != before[prop.key]):
                bad_duplicates.append(f"{prop.name}: {result}, expected \"{message}{cm.NOT_SAVED}\", one cross, Reset")
        if bad_duplicates:
            log.append("Duplicates not as expected:\n  " + "\n  ".join(bad_duplicates))
        checks = {
            f"the Platform tab has the five sequences ({len(sequences)} found)": not missing and len(sequences) == 5,
            "each sequence offers the workbook's sources in its order": not wrong_sources and not missing,
            "every priority was set as the step needed": not missed,
            "two sources at \"1\" give \"Select unique priority of <sequence name in lower case>. Nothing was saved.\" "
            "and one cross, for each of the five; Reset brings the device's priorities back": not bad_duplicates,
            f"the new orders save: \"{cm.save_message(changed)}\" with one tick each": (
                saved == cm.save_message(changed) and marks == {("tick", cm.SAVED_MARK): len(changed)}),
            "Retrieve shows the new orders": (
                retrieved == cm.read_message(len(cm.settings_of(tab, run.product, run.software)))
                and read_back == wanted),
            "the simulator stores each sequence's sources in priority order, unused places 0": not stored_wrong,
        }
        if wrong_sources:
            log.append(f"Sources not as in the workbook: {wrong_sources}.")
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
