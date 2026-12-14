"""GEN-022: Product Info shows the device identity (simulator, every product).

Setup: AICS v2 started once. For each product in turn (OCT3-NS7700T, PLX2-NS10, PLX3-N, OCT2-NS7300D-01A,
OCT3-NS7710-HP): the simulator started with a known identity: --serial <first serial prefix>424242 and --sw the
descriptor's capabilities.firmwareUpdate.params.perProcessorFrom (the first version whose Product Info combines every
processor's checksum, so the inclusive limit is used too).
Steps per product: connect; open Product Info from the sidebar; wait for its rows and its "Firmware checksum" row;
read it; close it; disconnect; stop the simulator.
Expected per product (ProductInfoView.java, helpers/product_info.identity_checks):
  - MODEL is the product name; "Serial number" is the --serial value; "Part ID" is "<product>-SIM"; "Software version"
    is the --sw value;
  - "Firmware checksum" is the exact value AICS must show: each processor's checksum held by the simulator
    (CRC-32/MPEG-2 of its factory image) combined with aics-core's rule (helpers/firmware_checksums.py, a Python
    copy of FirmwareChecksums checked against its unit test): 8 upper-case hexadecimal digits, without the note "The
    firmware checksum could not be read from the device.".
Not covered: "NA" with the note needs a processor checksum the device does not report; the simulator always reports
them (workbook: a virtual port case). The hidden checksum (one processor, software before perProcessorFrom) is GEN-023
territory. The hardware version (the simulator's fixed "1.0") is logged, not checked.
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
from Frame_Work_AICS2.helpers.firmware_checksums import (
    per_processor_from, product_info_checksum, simulator_checksums,
)
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.product_info import identity_checks
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import reported_identity, start_simulator, stop_simulator

PRODUCTS = ("OCT3-NS7700T", "PLX2-NS10", "PLX3-N", "OCT2-NS7300D-01A", "OCT3-NS7710-HP")
SERIAL_SUFFIX = "424242"  # not the simulator's default "000001", so the shown serial must come from --serial


def main():
    row = Row(
        "GEN-022",
        "Product Info shows the device identity",
        "For every product: MODEL is the product name, Serial number and Software version are the simulator's --serial "
        "and --sw, Part ID is \"<product>-SIM\", and Firmware checksum is the processors' checksums combined as AICS "
        "does (8 upper-case hexadecimal digits).",
    )
    running, simulator, log, fatal_error = None, None, [], None
    all_checks, failed = {}, []
    descriptors = products()
    try:
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
        else:
            window = running.window
            wait_for_start_screen(window, log)
            bar = StatusBar(window)
            for product in PRODUCTS:
                descriptor = descriptors[product]
                serial = descriptor["identity"]["serialPrefixes"][0] + SERIAL_SUFFIX
                software = per_processor_from(descriptor)
                checksums = simulator_checksums(descriptor)
                expected = product_info_checksum(descriptor, checksums, software)
                log.append(f"{product}: --serial {serial} --sw {software}; processor checksums {checksums}; "
                           f"expected Firmware checksum {expected}.")
                checks = {}
                try:
                    simulator = start_simulator(product, serial=serial, software=software)
                    reported = reported_identity(simulator)
                except RuntimeError as error:
                    all_checks[f"{product}: the simulator starts"] = False
                    log.append(f"{product}: {error}")
                    failed.append(product)
                    stop_simulator(simulator)
                    simulator = None
                    continue
                checks[f"{product}: the simulator reports serial {serial} and software {software}"] = (
                    reported == (serial, software))
                seconds, _ = connect(window, product, bar=bar)
                checks[f"{product}: \"{connected_text(product)}\""] = seconds is not None
                if seconds is not None:
                    checks.update(identity_checks(window, product, serial, software, expected, log))
                    disconnect(window, bar=bar)
                else:
                    log.append(f"{product}: not connected.")
                all_checks.update(checks)
                if not all(checks.values()):
                    failed.append(product)
                stop_simulator(simulator)
                simulator = None
            passed, text = report_checks(all_checks, [])
            log.append(text)
            row.finish(passed, "\n\n".join(log))
            if failed:
                row.remarks = "Failed for: " + ", ".join(failed)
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
