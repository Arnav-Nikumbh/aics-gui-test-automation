"""Run the AICS v2 GUI tests in sequence, each as its own process.

Before the first run, set AICS2_ROOT in Frame_Work_AICS2/helpers/app_config.py.
Run all:      python Frame_Work_AICS2\tools\run_tests.py
Run some:     python Frame_Work_AICS2\tools\run_tests.py connect_test.py about_dialog_test.py   (listed files only,
              in TEST_FILES order)
"""

import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


TEST_FILES = (
    "start_screen_test.py",  # GEN-001 start screen before connecting: title, top bar, port list, Connect, welcome panel, sidebar, status bar
    "locked_views_test.py",  # GEN-002 views locked before connecting: 19 locked (tooltip, "not available" window, close), 3 open without a device
    "about_dialog_test.py",  # GEN-003 About dialog: Help menu, modal dialog, texts, the 5 device description lines against the built descriptor files, OK closes it
    "health_byte_decoder_test.py",  # GEN-074 Health Byte Decoder: product codes, messages, every chip text and LED colour of the 5 products against their descriptors, bad input
    "log_without_connection_test.py",  # GEN-044 logging without a connection: status bar log button opens Logging, Start/Stop Log disabled, "Connect a device first"
    "connect_test.py",  # GEN-011 connect on the simulator, all 5 products: progress messages in order, connected state, port, buttons, progress bar, message timeout
    "oct3_connect_test.py",  # OCT-001 connect identifies OCT3-NS7700T: GEN-011 checks plus Product Info MODEL and serial prefix 19029
    "simulator_not_running_test.py",  # GEN-016 simulator selected but not running: problem message, back to Disconnected, no dialog
    "disconnect_test.py",  # GEN-012 Disconnect closes Velocity and Configuration, keeps Health Byte Decoder and Logging open; status bar and top bar reset
    "views_per_product_test.py",  # GEN-010 every view per product (5 simulators): Cockpit rebuilt after connecting, locks from the descriptors, tooltips
    "oct3_views_test.py",  # OCT-003 views on OCT3-NS7700T: only Harmonisation locked (tooltip, window), Pure Inertial / URFR / Mag Cal / Aiding available
    "product_info_test.py",  # GEN-022 Product Info per product (5 simulators, --serial / --sw): MODEL, serial, Part ID, software, exact combined firmware checksum
    "oct3_product_info_test.py",  # OCT-002 Product Info on OCT3-NS7700T: firmware checksum IO+NAV+IMU combined at 1.1, IO only at 1.0
    "firmware_version_features_test.py",  # GEN-023 view version limits from the descriptors: locked just below minSw, available at it (PLX3-N, OCT2, OCT3-HP Harmonisation)
    "unsupported_product_test.py",  # GEN-017 unknown serial 99999000001: "Product not supported" message, unsupported link text, device views locked, Start Log enabled
    "repeated_connect_test.py",  # GEN-019 20 connect / Raw Data / disconnect cycles: within 10 s, frame count rises, no dialog, still responsive
    "exit_confirmation_test.py",  # GEN-080 exit question: Cancel keeps AICS open (disconnected and connected), OK ends java and frees the simulator port
    "theme_persist_test.py",  # GEN-004 theme switch (tooltip and window colours) kept after exit and restart; saved theme restored
    "sidebar_collapse_test.py",  # GEN-006 sidebar collapse (headings, icon-only buttons) kept after exit and restart; saved state restored
    "angle_unit_test.py",  # GEN-005 deg / rad: units, decimals, rad = deg x pi/180 on one frame, kept after reconnect and restart; saved unit restored
    "view_window_test.py",  # GEN-007 view window: one window for two presses, minimise / sidebar restore, maximise / restore, title double-click, close
    "windows_menu_test.py",  # GEN-008 Windows menu: Tile (no overlap, ArrangeRules cells), Cascade (35 px steps), Minimise / Restore all, Close all
    "separate_window_test.py",  # GEN-009 Raw Data to a separate window (frames keep coming), back at the same size, closing it closes the view
    "cockpit_view_test.py",  # GEN-024 Cockpit ROLL / PITCH / HEADING = 5 new NAV_PARA1 Raw Data lines decoded, 2 decimals, within 1 s
    "heading_view_test.py",  # GEN-025 HEADING = 5 NAV_PARA1 lines; "Heading format: ..." follows the device's 0x0064 after a reconnect
    "velocity_view_test.py",  # GEN-026 North/East/Down/SPEED = 5 NAV_PARA1 lines, Vel X/Y/Z = 5 NAV_PARA2 lines, m/s 2 decimals
    "altitude_view_test.py",  # GEN-027 ALTITUDE (ELLIPSOID) = 5 NAV_PARA1 lines, m 2 decimals
    "position_view_test.py",  # GEN-028 Latitude/Longitude/Altitude = NAV_PARA1, Fix type/Fix = GPS_PARA status; Recenter clears the track
    "map_view_test.py",  # GEN-029 Map cards = NAV_PARA1 / GPS_PARA; OSM credit; online switch off: "Showing saved map only", still working
)


def main(test_files=TEST_FILES):
    tests_directory = PROJECT_ROOT / "Frame_Work_AICS2" / "tests"
    failed_tests = []

    print(f"Running {len(test_files)} listed test files.", flush=True)

    for test_file in test_files:
        test_path = tests_directory / test_file
        print(f"\nRunning {test_file}...", flush=True)
        result = subprocess.run(
            [sys.executable, str(test_path)],
            cwd=PROJECT_ROOT,
            check=False,
            # UTF-8 output also when it goes to a file: the window's icon-only buttons are named with private-use
            # glyphs, which the Windows code page cannot encode (GEN-001 crashed on that, 2026-12-11).
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )

        if result.returncode == 0:
            print(f"PASS: {test_file}", flush=True)
        else:
            print(
                f"FAIL: {test_file} (exit code {result.returncode})",
                flush=True,
            )
            failed_tests.append(test_file)

    if failed_tests:
        print("\nTests failed: " + ", ".join(failed_tests))
        return 1

    print(f"\nAll {len(test_files)} tests passed.")
    return 0


def chosen_files(names):
    """The TEST_FILES named on the command line (all if none); unknown names stop the run."""
    if not names:
        return TEST_FILES
    unknown = [name for name in names if name not in TEST_FILES]
    if unknown:
        raise SystemExit(f"Not in TEST_FILES: {', '.join(unknown)}")
    return tuple(name for name in TEST_FILES if name in names)


if __name__ == "__main__":
    raise SystemExit(main(chosen_files(sys.argv[1:])))
