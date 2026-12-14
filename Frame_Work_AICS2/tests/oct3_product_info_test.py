"""OCT-002: Product Info on OCT3-NS7700T: combined checksum of IO, NAV and IMU (simulator).

Setup: AICS v2 started once; the simulator for OCT3-NS7700T started twice in turn, with --sw 1.1, then --sw 1.0 (its
default serial number).
Steps per version: connect; open Product Info from the sidebar; wait for its rows and its "Firmware checksum" row;
read it; close it; disconnect; stop the simulator.
Expected (workbook OCT-002; the rule is written out here, not taken from the descriptor's perProcessorFrom):
  - "Software version" is the --sw value; MODEL, serial number and Part ID as the simulator reports them;
  - with 1.1 the "Firmware checksum" combines the IO, NAV and IMU checksums as v1.3 did (low byte of the XOR of all
    three, then each one's byte-XOR); with 1.0 it is the IO checksum only; 8 upper-case hexadecimal digits, without
    the "could not be read" note. The processor checksums are the ones the simulator holds (CRC-32/MPEG-2 of each
    processor's factory image, helpers/firmware_checksums.py), so the expected values are exact.
Also logged: the descriptor's productInfoChecksum entries (not read by AICS) and perProcessorFrom (read by AICS).
Not covered: "NA" (a processor checksum the device does not report): the simulator always reports them.
Side effects: none (simulator only).
"""

import sys
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.build_files import products
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import StatusBar, connect, connected_text, disconnect
from Frame_Work_AICS2.helpers.firmware_checksums import combined, per_processor_from, simulator_checksums
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.product_info import identity_checks
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import reported_identity, start_simulator, stop_simulator

PRODUCT = "OCT3-NS7700T"
COMBINED_PROCESSORS = {"1.1": ("IO", "NAV", "IMU"), "1.0": ("IO",)}  # workbook OCT-002, per software version


def main():
    row = Row(
        "OCT-002",
        "Product Info: combined checksum of IO, NAV and IMU",
        f"On {PRODUCT} with software 1.1 the Firmware checksum combines the IO, NAV and IMU checksums as v1.3 did; "
        "with 1.0 it is the IO checksum only; 8 hexadecimal characters.",
    )
    running, simulator, log, fatal_error = None, None, [], None
    checks = {}
    descriptor = products()[PRODUCT]
    checksums = simulator_checksums(descriptor)
    log.append(f"Processor checksums the simulator holds: {checksums}. Descriptor: productInfoChecksum "
               f"{descriptor['identity'].get('productInfoChecksum')}, firmwareUpdate perProcessorFrom "
               f"{per_processor_from(descriptor)}.")
    try:
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
        else:
            window = running.window
            wait_for_start_screen(window, log)
            bar = StatusBar(window)
            for software, processors in COMBINED_PROCESSORS.items():
                label = f"{PRODUCT} {software}"
                expected = combined([checksums[name] for name in processors])
                log.append(f"{label}: expected Firmware checksum {expected} ({' + '.join(processors)}).")
                try:
                    simulator = start_simulator(PRODUCT, software=software)
                    serial, reported = reported_identity(simulator)
                except RuntimeError as error:
                    checks[f"{label}: the simulator starts"] = False
                    log.append(f"{label}: {error}")
                    stop_simulator(simulator)
                    simulator = None
                    continue
                checks[f"{label}: the simulator reports software {software}"] = reported == software
                seconds, _ = connect(window, PRODUCT, bar=bar)
                checks[f"{label}: \"{connected_text(PRODUCT)}\""] = seconds is not None
                if seconds is not None:
                    checks.update(identity_checks(window, PRODUCT, serial, software, expected, log, label))
                    disconnect(window, bar=bar)
                else:
                    log.append(f"{label}: not connected.")
                stop_simulator(simulator)
                simulator = None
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
            close_app(running)
            stop_simulator(simulator)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
