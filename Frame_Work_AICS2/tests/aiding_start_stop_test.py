"""GEN-068: External Aiding Simulator - Start, Stop and input checks on every card (simulator).

Setup: simulator for PRODUCT (OCT3-NS7700T) at 1 Hz; AICS connects and opens External Aiding Simulator.
Steps for each card (MAGNETIC DATA, POSITION DATA, NED VELOCITY, HEADING DATA, ALTITUDE DATA, SPEED DATA, in that
order; the cards, labels and limits come from descriptors/common/aiding_packets.json, the packets with a range):
  1. type VALID values into every input and press Start (UIA Toggle on the ToggleButton); then press Stop;
  2. the first input empty, then "abc", then one above its maximum: press Start each time;
  3. MAGNETIC DATA only: three equal values, Start, Stop.
Expected (workbook GEN-068; AidingSimulatorView, AidingPacket.problemWith):
  - before anything: every card shows "Start" (not pressed), no message, inputs enabled; a product warning or an
    "<product> ignores this data." note is logged (none expected on OCT3-NS7700T, whose aiding capability has no
    ignored packets);
  - Start with valid values: the button reads "Stop" and is pressed, the card's inputs are disabled, the message is
    "Sending every 0.5 s"; every other card still shows "Start" (sections are independent);
  - Stop: "Start", not pressed, inputs enabled again, message "Stopped";
  - empty and "abc": message "<label>: enter a number"; above the maximum: "<label> must be <min> to <max>"; each
    time the button stays "Start", not pressed, inputs enabled (nothing starts);
  - three equal magnetic values: "Sending, but the device ignores three equal values" while running (it does send).
What is sent on the wire is GEN-069 (virtual port); here only the screen is checked.
Side effects: none kept (the simulator ignores aiding); the simulator is stopped.
"""

import sys
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.aiding_view import (
    ALL_EQUAL, SENDING, STOPPED, VALID, VIEW, limit_text, packets, press, read_cards, state, type_values,
)
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows

PRODUCT = "OCT3-NS7700T"
EQUAL_MAGNETIC = "20000"


def main():
    row = Row(
        "GEN-068",
        "External Aiding Simulator: Start, Stop and input checks",
        "Start turns into \"Stop\", inputs lock, \"Sending every 0.5 s\"; Stop shows \"Stopped\"; bad input gives "
        "\"<label>: enter a number\" or \"<label> must be <min> to <max>\" and the toggle stays off; equal magnetic "
        "values give \"Sending, but the device ignores three equal values\".",
    )
    run, log, fatal_error, checks = None, [], None, {}
    try:
        try:
            run = cv.start_run(PRODUCT, log, view=VIEW)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or the view did not open.", "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        expected = packets()
        titles = [title for title, _ in expected]
        cards, items = read_cards(run.window, titles)
        notes = sorted({item.name for item in items if item.kind == "Text" and ("ignores" in item.name
                                                                                or "does not use" in item.name)})
        tooltips = {title: [edit.help for edit in cards[title][0]] for title in titles}
        expected_tooltips = {title: [f"{field['label']}: {limit_text(field.get('min'))} to "
                                     f"{limit_text(field.get('max'))} "
                                     f"{'°' if field['unit'] == 'deg' else field['unit']}" for field in fields]
                             for title, fields in expected}
        start_states = {title: state(cards[title]) for title in titles}
        log.append(f"Cards in the file: {titles}. Warnings / notes shown: {notes or 'none'}.\nStart: "
                   + "; ".join(f"{title} {start_states[title]}" for title in titles))
        checks["the view shows exactly the file's cards, each input with the tooltip \"<label>: <min> to <max> "
               "<unit>\""] = tooltips == expected_tooltips
        checks["before anything every card shows \"Start\", not pressed, inputs enabled, no message"] = all(
            value == ("Start", False, True, "") for value in start_states.values())

        results = {name: [] for name in ("start", "others", "stop", "empty", "letters", "range")}
        for title, fields in expected:
            first = fields[0]
            type_values(run.window, titles, title, VALID[title])
            after_start = press(run.window, titles, title)
            results["start"].append((title, state(after_start[title])))
            results["others"].append((title, [state(after_start[other]) for other in titles if other != title]))
            after_stop = press(run.window, titles, title)
            results["stop"].append((title, state(after_stop[title])))
            log.append(f"{title}: typed {VALID[title]}; Start -> {state(after_start[title])}; Stop -> "
                       f"{state(after_stop[title])}.")
            for kind, text, message in (
                    ("empty", "", f"{first['label']}: enter a number"),
                    ("letters", "abc", f"{first['label']}: enter a number"),
                    ("range", limit_text(first["max"] + 1), f"{first['label']} must be {limit_text(first.get('min'))} "
                                                            f"to {limit_text(first.get('max'))}")):
                type_values(run.window, titles, title, [text] + VALID[title][1:])
                seen = state(press(run.window, titles, title)[title])
                results[kind].append((title, seen, message))
                log.append(f"  {first['label']} = \"{text}\": {seen} (expected \"{message}\").")
                if seen[1]:
                    press(run.window, titles, title)  # started wrongly: stop it again before the next case
            type_values(run.window, titles, title, VALID[title])

        magnetic = titles[0]
        type_values(run.window, titles, magnetic, [EQUAL_MAGNETIC] * len(VALID[magnetic]))
        equal_state = state(press(run.window, titles, magnetic)[magnetic])
        equal_stop = state(press(run.window, titles, magnetic)[magnetic])
        log.append(f"{magnetic}: three times {EQUAL_MAGNETIC}: Start -> {equal_state}; Stop -> {equal_stop}.")

        checks.update({
            f"Start with valid values: \"Stop\", pressed, inputs disabled, \"{SENDING}\" (every card)": all(
                seen == ("Stop", True, False, SENDING) for _, seen in results["start"]),
            "while one card sends, every other card still shows \"Start\", not pressed": all(
                all(other[0] == "Start" and not other[1] for other in others) for _, others in results["others"]),
            f"Stop: \"Start\", not pressed, inputs enabled, \"{STOPPED}\" (every card)": all(
                seen == ("Start", False, True, STOPPED) for _, seen in results["stop"]),
            "an empty first input: \"<label>: enter a number\" and nothing starts (every card)": all(
                seen == ("Start", False, True, message) for _, seen, message in results["empty"]),
            "\"abc\": \"<label>: enter a number\" and nothing starts (every card)": all(
                seen == ("Start", False, True, message) for _, seen, message in results["letters"]),
            "above the maximum: \"<label> must be <min> to <max>\" and nothing starts (every card)": all(
                seen == ("Start", False, True, message) for _, seen, message in results["range"]),
            f"three equal magnetic values: \"{ALL_EQUAL}\" while sending, then \"{STOPPED}\"": (
                equal_state == ("Stop", True, False, ALL_EQUAL) and equal_stop == ("Start", False, True, STOPPED)),
        })
        failed_cards = sorted({title for kind in ("start", "stop") for title, seen in results[kind]
                               if seen[3] not in (SENDING, STOPPED)}
                              | {title for kind in ("empty", "letters", "range") for title, seen, message
                                 in results[kind] if seen != ("Start", False, True, message)})
        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if not passed:
            row.remarks = "Failed: " + "; ".join(name for name, ok in checks.items() if not ok) + (
                f" (cards: {', '.join(failed_cards)})" if failed_cards else "")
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
