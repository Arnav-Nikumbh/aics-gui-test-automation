"""OCT-008: GNSS view without the PLX-only values (simulator).

Setup: simulator for OCT3-NS7700T at 1 Hz; AICS connects and opens GNSS.
Steps: wait until the view shows data (the satellites count is a number), then read the texts of its content once.
Expected (workbook OCT-008):
  - the STATUS card shows "Dual antenna fix" (with Fix type, Satellites and Fix), and the POSITION and DILUTION OF
    PRECISION cards are shown with values (so the view is drawn: the absent items below are not absent by accident);
  - no ACCURACY card, no GNSS VELOCITY card and no VDOP (this firmware has no 0xA2A8 EXTD_GPS_PARA);
  - no Jamming and no Spoofing line (never produced by this firmware, D-13).
GEN-030 compares every value with Raw Data; this case checks only which items are shown.
Side effects: none (the simulator is stopped).
"""

import sys
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.ui_find import wait_until
from Frame_Work_AICS2.helpers.views import content_elements, element_texts

PRODUCT = "OCT3-NS7700T"
VIEW = "GNSS"
SHOWN = ("STATUS", "Fix type", "Satellites", "Fix", "Dual antenna fix", "POSITION", "DILUTION OF PRECISION", "PDOP",
         "HDOP")
ABSENT = ("ACCURACY", "GNSS VELOCITY", "VDOP", "Jamming", "Spoofing")
DATA_TIMEOUT = 5  # s: the first values after the view opens (1 Hz)


def main():
    row = Row(
        "OCT-008",
        "GNSS view without the PLX-only values",
        "STATUS shows Dual antenna fix; no ACCURACY or GNSS VELOCITY card, no VDOP; no Jamming or Spoofing line.",
    )
    run, log, fatal_error = None, [], None
    try:
        try:
            run = cv.start_run(PRODUCT, log, view=VIEW)
        except RuntimeError as error:
            row.fail("The simulator or AICS v2 did not start, or the view did not open.",
                     "\n\n".join(log + [str(error)]))
            return summarize({row.test_case_id: row})

        def with_data():
            element = content_elements(run.window).get(VIEW)
            texts = element_texts(element) if element is not None else []
            satellites = texts[texts.index("Satellites") + 2] if "Satellites" in texts[:-2] else None
            return satellites is not None and satellites.isdigit() and texts
        texts = wait_until(with_data, DATA_TIMEOUT)
        if not texts:
            element = content_elements(run.window).get(VIEW)
            texts = element_texts(element) if element is not None else []
        once = []
        for text in texts:
            if not once or once[-1] != text:
                once.append(text)
        log.append(f"GNSS content ({len(once)} texts, labels once each): {once}.")
        missing = [name for name in SHOWN if name not in once]
        present = [name for name in ABSENT if any(name.casefold() in text.casefold() for text in once)]
        checks = {
            "the view shows data (the satellites count is a number)": bool(with_data()),
            "STATUS shows Dual antenna fix with Fix type, Satellites and Fix; POSITION and DILUTION OF PRECISION "
            "(PDOP, HDOP) are shown": not missing,
            "no ACCURACY card, no GNSS VELOCITY card, no VDOP": not [name for name in present
                                                                 if name in ABSENT[:3]],
            "no Jamming and no Spoofing line": not [name for name in present if name in ABSENT[3:]],
        }
        if missing:
            log.append(f"Not shown: {missing}.")
        if present:
            log.append(f"Shown although this firmware does not produce it: {present}.")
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
