"""GEN-041: Diagnostics LEDs follow the status words (virtual port).

Setup: simulator (OCT3-NS7700T) at RATE (5 Hz) behind the fake device on COM11 (virtual_device.py); AICS v2 connected
on COM10; Diagnostics open (alone, so its window is not covered).
Steps: for each of SETS sets of random status words (seed printed; INS, hardware, GNSS and alignment status, made
consistent where one item is repeated in two words: status_model.consistent_words): the fake device writes the set
into every frame that carries those words (NAV_PARA1 / NAV_PARA2 / PURE_INS insStatus and hwStatus, NAV_PARA2
alignStatus, GPS_PARA gpsStatus; StatusRewriter, check byte worked out again); wait SETTLE s (several frames of each
message); then select each tab of Diagnostics and read its labels and every LED chip's colour (pixels left of the
chip's name, status_lights.check_tabs; each chip scrolled into view, the mouse on the title bar). The first set is
read again at the end, so a change is seen both ways.
Expected (StatusPanel; helpers/status_model.py, a copy of AICS's rules built from status_words.json and the product's
descriptor): for every set, every tab shows exactly the model's cards, sub-groups, chip names and text values for
those words, and every LED is the colour its bits give (ok / caution / failure / off).
Chips read from two words: an item repeated in a second word (duplicateOf) has no chip of its own; its chip shows the
word that arrived last, the second only when it is strictly newer in milliseconds (StatusRow.newestIndicator). Both
words come in the same burst of frames each period, so where the two items give different colours for the same bits
the LED shows one or the other depending on whether the burst crossed a millisecond. Such a chip may show either
colour in the LED check (both colours seen are logged), and a separate check fails while any chip's two items give
different colours for the same value (worked out from the descriptors for every value, so it does not depend on the
seed). Known on OCT3-NS7700T: "Dual antenna fix", gpsStatus bit 15 kind "active" in the OCT3 descriptor (grey when
clear) and hwStatus bit 30 kind "ok" in status_words.json (amber "No" when clear): likely descriptor defect.
Side effects: none (the simulator keeps nothing).
"""

import random
import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.status_lights import check_tabs
from Frame_Work_AICS2.helpers.status_model import ProductStatus, consistent_words, disagreeing_repeats, live_expected
from Frame_Work_AICS2.helpers.views import open_view
from Frame_Work_AICS2.helpers.virtual_device import StatusRewriter, start_run

PRODUCT = "OCT3-NS7700T"
RATE = 5  # Hz
SETS = 5  # workbook: "for 5 frames read every LED colour"
SETTLE = 1.5  # s after a change of words: 7 frames of each message at 5 Hz
DIAGNOSTICS = "Diagnostics"
WORD_BITS = {"alignStatus": 8}  # u8 in NAV_PARA2; the others are u32


def random_words(status, rewriter, generator):
    """One set: a random value for every word the frames carry, consistent between repeated items."""
    carried = {word for fields in rewriter.fields.values() for _, _, word in fields}
    words = {word: generator.getrandbits(WORD_BITS.get(word, 32)) for word in status.words if word in carried}
    return consistent_words(status, words)


def main():
    row = Row(
        "GEN-041",
        "Diagnostics LEDs follow the status words",
        f"For {SETS} sets of random INS, hardware, GNSS and alignment status words sent by the fake device, every "
        "Diagnostics tab shows the cards, chips and texts of those words and every LED has the colour its bits give "
        "(status_words.json and the product descriptor); a chip read from two words gets the same colour from both.",
    )
    run, log, fatal_error, checks = None, [], None, {}
    seed = random.randrange(1 << 30)
    generator = random.Random(seed)
    status = ProductStatus(PRODUCT)
    rewriter = StatusRewriter(PRODUCT)
    log.append(f"Seed of the status words: {seed}.")
    try:
        try:
            run = start_run(PRODUCT, RATE, rewriter, log)
        except Exception as error:
            run = getattr(error, "run", None)
            raise
        window = run.window
        if open_view(window, DIAGNOSTICS) is None:
            raise RuntimeError(f"{DIAGNOSTICS} did not open")
        sets = [random_words(status, rewriter, generator) for _ in range(SETS)]
        sets.append(sets[0])
        missing = [word for word in status.words if word not in sets[0]]
        if missing:
            log.append(f"Words no streamed message carries (their chips show no data): {missing}.")
        all_problems, lights_total, either_seen = {}, 0, {}
        for number, words in enumerate(sets, 1):
            rewriter.set_words(words)
            time.sleep(SETTLE)
            label = f"Set {number}" + (" (set 1 again)" if number == len(sets) else "")
            log.append(f"{label}: " + ", ".join(f"{word} 0x{value:0{WORD_BITS.get(word, 32) // 4}X}"
                                               for word, value in words.items()) + ".")
            started = time.monotonic()
            seen = {}
            problems, lights = check_tabs(window, status, words, log, expect=live_expected, lights_seen=seen)
            lights_total += lights
            log.append(f"  {lights} LEDs read in {time.monotonic() - started:.1f} s"
                       + (": " + "; ".join(problems) if problems else "; all as the model."))
            for cards in status.tabs.values():
                for card in cards:
                    for _, chips in card.lines:
                        for chip in chips:
                            allowed = live_expected(chip, words)
                            name = f"{card.title}/{chip.name}"
                            if isinstance(allowed, frozenset) and name in seen:
                                either_seen.setdefault(name, []).append(f"{label} {seen[name]}")
                                log.append(f"  {name}: its two words give {' / '.join(sorted(allowed))} for these bits; "
                                           f"shown {seen[name]}.")
            all_problems[label] = problems
            checks[f"{label}: every Diagnostics tab shows the model's labels and every LED the colour of its bits "
                   "(a chip whose two words disagree: either colour)"] = not problems and lights > 0

        disagreeing = disagreeing_repeats(status)
        log.append(f"{lights_total} LED colours read in all; the fake device rewrote {rewriter.rewritten} status "
                   f"words; {run.device.dropped_writes} writes dropped.")
        log.append("Chips whose two source words give different colours for the same bits (from the descriptors): "
                   + ("; ".join(f"{name} value {value}: {main} by its own item, {second} by its repeat"
                                for name, value, main, second in disagreeing) or "none")
                   + (". Shown in the sets: " + "; ".join(f"{name}: {', '.join(shown)}"
                                                         for name, shown in either_seen.items())
                      if either_seen else "") + ".")
        checks["every chip read from two status words gets the same colour from both for the same bits (else the LED "
               "depends on which word arrived last)"] = not disagreeing

        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        failed_sets = [f"{label}: {len(problems)} problem(s)" for label, problems in all_problems.items() if problems]
        if disagreeing:
            names = sorted({name for name, _, _, _ in disagreeing})
            failed_sets.append(f"likely descriptor defect: {', '.join(names)} get different colours from their two "
                               "status words for the same bits, so the LED depends on which word arrived last"
                               + (f" (seen: {'; '.join(s for shown in either_seen.values() for s in shown)})"
                                  if either_seen else ""))
        if not passed:
            row.remarks = "Failed: " + "; ".join(failed_sets)
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        row.fail("Test did not complete.", "\n\n".join(log + [fatal_error, traceback.format_exc()]))
    finally:
        try:
            if run is not None:
                run.close()
        finally:
            write_rows({row.test_case_id: row}, fatal_error)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
