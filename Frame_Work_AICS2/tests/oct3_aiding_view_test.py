"""OCT-031: External Aiding Simulator on OCT3-NS7700T.

Setup: simulator for OCT3-NS7700T at 1 Hz; AICS connects and opens External Aiding Simulator.
Steps (workbook OCT-031): read the cards; type valid values into every card and press Start on all six (UIA Toggle),
one after the other; read every card and the status bar every WATCH_STEP for SEND_SECONDS (60 s); press Stop on all six.
Expected (AidingSimulatorView, AidingRules; Q-18: the device never acknowledges aiding):
  - six cards, MAGNETIC DATA, POSITION DATA, NED VELOCITY, HEADING DATA, ALTITUDE DATA, SPEED DATA, in that order, and
    no body velocity card;
  - no port warning ("... ignores aiding data on the port used for this connection ..." / "... does not use external
    aiding data ...": OCT3-NS7700T's serial ports accept aiding) and no "OCT3-NS7700T ignores this data." note;
  - for the whole SEND_SECONDS every card reads "Stop", pressed, inputs disabled, "Sending every 0.5 s", and the status
    bar stays "Connected · OCT3-NS7700T" (no error although nothing is acknowledged);
  - Stop: every card "Start", not pressed, inputs enabled, "Stopped".
What goes on the wire is GEN-069 (virtual port); the simulator ignores aiding.
Side effects: none kept; the simulator is stopped.
"""

import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.aiding_view import (
    SENDING, STOPPED, VALID, VIEW, packets, press, read_cards, state, type_values, warnings,
)
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import StatusBar, connected_text
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows

PRODUCT = "OCT3-NS7700T"
CARDS = ["MAGNETIC DATA", "POSITION DATA", "NED VELOCITY", "HEADING DATA", "ALTITUDE DATA", "SPEED DATA"]
SEND_SECONDS = 60  # s every card keeps sending (workbook)
WATCH_STEP = 3  # s between reads while sending


def main():
    row = Row(
        "OCT-031",
        "External Aiding Simulator on OCT3-NS7700T",
        "Six cards and no body velocity card, no port warning or \"ignores this data\" note; every card shows "
        "\"Sending every 0.5 s\" for 60 s with no error, then \"Stopped\".",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log, view=VIEW)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or the view did not open.", "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})
        titles = [title for title, _ in packets()]
        cards, items = read_cards(run.window, titles)
        texts = [item.name for item in items if item.kind == "Text"]
        shown_warnings = warnings(items)
        body = [text for text in texts if "BODY" in text.upper()]
        log.append(f"Cards: {titles}; texts naming a body velocity: {body or 'none'}; warnings / notes: "
                   f"{shown_warnings or 'none'}.")

        for title in titles:
            type_values(run.window, titles, title, VALID[title])
            press(run.window, titles, title)
        bar = StatusBar(run.window)
        start = time.monotonic()
        reads, bad_reads, links = 0, [], set()
        while True:
            now = time.monotonic() - start
            cards, items = read_cards(run.window, titles)
            seen = {title: state(cards[title]) for title in titles}
            link = bar.link_text()
            links.add(link)
            reads += 1
            wrong = {title: value for title, value in seen.items() if value != ("Stop", True, False, SENDING)}
            if wrong or link != connected_text(PRODUCT) or warnings(items):
                bad_reads.append(f"{now:.0f} s: {wrong or 'cards fine'}, link \"{link}\", warnings {warnings(items)}")
            if now >= SEND_SECONDS:
                break
            time.sleep(min(WATCH_STEP, max(0.0, SEND_SECONDS - now)))
        sent_for = time.monotonic() - start
        log.append(f"All six started; {reads} reads over {sent_for:.0f} s; link texts seen {sorted(map(str, links))}; "
                   f"reads not as expected: {bad_reads or 'none'}.")

        for title in titles:
            press(run.window, titles, title)
        stopped = {title: state(card) for title, card in read_cards(run.window, titles)[0].items()}
        log.append("Stop: " + "; ".join(f"{title} {value}" for title, value in stopped.items()) + ".")

        checks = {
            f"six cards in order: {', '.join(CARDS)}": titles == CARDS,
            "no body velocity card": not body,
            "no port warning and no \"OCT3-NS7700T ignores this data.\" note": not shown_warnings,
            f"for {SEND_SECONDS} s every card reads \"Stop\", pressed, inputs disabled, \"{SENDING}\", and the status "
            f"bar stays \"{connected_text(PRODUCT)}\"": sent_for >= SEND_SECONDS and reads > 1 and not bad_reads,
            f"Stop: every card \"Start\", not pressed, inputs enabled, \"{STOPPED}\"": all(
                value == ("Start", False, True, STOPPED) for value in stopped.values()),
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
