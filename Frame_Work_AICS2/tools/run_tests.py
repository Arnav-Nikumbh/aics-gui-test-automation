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
    "gnss_view_test.py",  # GEN-030 GNSS STATUS / POSITION / DOP = 5 GPS_PARA lines on OCT3-NS7700T, then PLX3-N with VDOP / ACCURACY / GNSS VELOCITY = EXTD_GPS_PARA; absent items
    "ecef_quaternion_view_test.py",  # GEN-031 QUATERNION Q0-Q3 (no unit) and ECEF POSITION X/Y/Z (m) = 5 NAV_PARA2 lines, 4 decimals
    "imu_view_test.py",  # GEN-032 RATE / ACCELERATION / MAGNETIC FIELD / EULER RATE / ENVIRONMENT = 5 SENS_PARA lines, units and decimals per card
    "pure_inertial_view_test.py",  # GEN-033 POSITION / VELOCITY / ATTITUDE = 5 PURE_INS lines, 2 decimals
    "cross_view_consistency_test.py",  # GEN-035 Cockpit HEADING = Heading HEADING, Altitude = Position altitude, on 5 frames (one sample per frame)
    "no_data_test.py",  # GEN-036 "No data" without units before the first frame at 1 Hz, numbers after; simulator stopped: "Connection lost", Velocity closed
    "raw_data_binary_test.py",  # GEN-037 Raw Data at 5 Hz: hex format, whole frames, every output message in every period, Frames 25/s, NMEA / lost / not shown 0
    "raw_data_controls_test.py",  # GEN-038 Raw Data at 50 Hz: Pause keeps the list still, queued lines after release, Clear, at most 1000 lines, newest last
    "diagnostics_layout_test.py",  # GEN-040 Diagnostics per product: three tabs, FILTER SOURCE lines, every card / chip / text as the status-word model, no "No data"
    "log_start_stop_test.py",  # GEN-042 Start Log / Stop Log: card states, "Logging in <serial>_<time>.log", Elapsed / Size / REC rising, the file with the size shown
    "log_content_test.py",  # GEN-043 10 s log at 5 Hz: whole frames only, every streamed message 5 x logged s, stamps 0.2 s apart, = Raw Data's lines byte for byte
    "log_name_clash_test.py",  # GEN-045 two logs started in the same second: "_2" name, both whole and their own size, both convert
    "disconnect_while_logging_test.py",  # GEN-046 Disconnect while logging: "Logging stopped: the device was disconnected.", view open, file closed, converts
    "exit_while_logging_test.py",  # GEN-047 exit with OK while logging: java ends, whole frames, "the application was closed" with the size, converts in a new session
    "csv_export_test.py",  # GEN-048 CSV export: product from the name, "Saved <name>.csv (<n> rows).", 60 columns, every value = the Python copy of the conversion
    "csv_angle_unit_test.py",  # GEN-049 CSV in radians: "radians" headers, angle values = degrees in radians to the shown digits, other columns unchanged
    "csv_unknown_product_test.py",  # GEN-050 test.log: "does not tell the product", product list, Convert disabled until chosen, the same CSV as the original
    "csv_bad_input_test.py",  # GEN-051 empty and random-bytes logs give header-only CSVs; a 64 MB log cancelled halfway leaves no .csv / .csv.part
    "config_open_read_test.py",  # GEN-052 Configuration per product: tab buttons, every tab reads ("Read <n> settings", ticks), every input = the simulator's stored value
    "config_reset_retrieve_test.py",  # GEN-053 Platform: a typed value, Reset brings the read value back, Retrieve reads the device's; nothing written
    "config_save_unchanged_test.py",  # GEN-055 Save on every freshly read tab of every product: "Nothing changed", no marks, nothing written (fails: OCT2 / OCT3-HP sequences rewritten)
    "config_limits_test.py",  # GEN-056 every number box on OCT3-NS7700T: minimum and maximum save and read back, one step outside refused with the range message and a cross
    "config_bad_input_test.py",  # GEN-057 empty, letters, fraction in a whole-number box: "enter a value" / "enter a number" / "must be a whole number", nothing written
    "measurement_sequence_test.py",  # GEN-058 heading sequence: list entries, duplicate priority and all "-" refused, unique priorities save, read back, stored in order
    "constellation_test.py",  # GEN-059 no constellation refused ("Constellation" / OCT2 "Select constellation"), one saves, read back, stored mask
    "bandwidth_check_test.py",  # GEN-060 RS232 at 57600: overloaded rates refused with the computed percent and crosses on the port's rates, the fitting set saves
    "rate_options_test.py",  # GEN-061 every data-rate list of every port of the 5 products offers exactly the descriptor's rates
    "factory_restore_test.py",  # GEN-063 Restore factory settings on the simulator: question texts, No sends nothing, Yes: "done" message, window closes, reconnect after 4 s
    "clear_heading_offset_test.py",  # GEN-064 Clear heading offset on every product: question, No sends nothing, Yes: "Clear heading offset done", still connected
    "urfr_orientation_test.py",  # GEN-065 URFR: stored orientation shown, +90 X Submit (question, No / Yes), the 0x0063 matrix sent, Reset and Retrieve
    "mag_calibration_test.py",  # GEN-066 Magnetic Calibration: Start, progress kept over a window close, Complete, Stop, Save; a stopped run does not save
    "harmonisation_test.py",  # GEN-067 Harmonisation (PLX3-N 1.1): device error shown, INS values, refused references, Clear (question), Estimate, Retrieve
    "aiding_start_stop_test.py",  # GEN-068 External Aiding Simulator: Start / Stop of the aiding, inputs locked while running, values sent
    "distance_calculator_test.py",  # GEN-071 Distance Calculator: Use current position, Start, Measuring, Stop / Continue, the distance against a Python haversine
    "distance_invalid_input_test.py",  # GEN-072 Distance Calculator bad input: empty, letters, out-of-range latitude / longitude refused with the message, limits accepted
    "wmm_calculator_test.py",  # GEN-075 WMM Calculator: bad input messages, NOAA WMM2025 test points matched, a date outside the model asks and No sends nothing
    "oct3_tx_guard_test.py",  # OCT-005 OCT3-NS7700T transmit guard: the guarded settings and commands are not offered or not sent
    "oct3_raw_messages_test.py",  # OCT-007 Raw Data at 5 Hz: AAA1 / A2A2 / A2A3 / A2A4 / A2A7 at their sizes, nothing else, no A2A8
    "oct3_gnss_view_test.py",  # OCT-008 GNSS View on OCT3-NS7700T: its status items and cards, none of PLX3-N's (accuracy, GNSS velocity, VDOP, jamming, spoofing)
    "oct3_diagnostics_test.py",  # OCT-011 Diagnostics on OCT3-NS7700T: tabs, RESET card, COM-port overruns, dual antenna, alignment, Ethernet; no absent items
    "oct3_config_layout_test.py",  # OCT-012 OCT3-NS7700T Configuration: 8 tabs, tooltip groups, every group on its tab, none of the forbidden settings
    "oct3_output_lists_test.py",  # OCT-013 Output tab: NMEA / Binary per port, baud lists, GNSS RTK baud, NMEA and binary rate lists as the workbook writes them
    "oct3_rates_per_port_test.py",  # OCT-014 RS422 CH2 rate and output type saved; every other port's rates and types unchanged on screen and in the simulator
    "oct3_readback_settings_test.py",  # OCT-017 Constellation and GNSS RTK baud: Save takes 2-4.5 s (read back), confirmed, read back; an echo setting under 1.8 s
    "oct3_limits_test.py",  # OCT-018 the workbook's limits of 14 boxes: tooltip, minimum / maximum saved, just outside refused with "must be between ..."
    "oct3_setting_names_test.py",  # OCT-019 tooltips and messages name settings as shown (fails: internal names such as refHeading, minSog, ip)
    "oct3_open_limits_test.py",  # OCT-020 speeds with only a minimum refuse -0.01 and save 1000; settings without limits save -1000 and 1000
    "oct3_forbidden_commands_test.py",  # OCT-006 behind a recorder: every view, Retrieve and a Save per tab, Clear heading offset: no forbidden id sent, 0x0075 never read (opens Map: run from a terminal)
    "connection_lost_test.py",  # GEN-018 (simulator part) simulator stopped while logging: "Connection lost" stays, Velocity closed, log stopped, closed and converts
    "config_save_readback_test.py",  # GEN-054 (simulator part) a box, switch, list and segmented setting saved alone, read back after Retrieve and a reconnect, stored
    "oct3_bandwidth_test.py",  # OCT-021 OCT3-NS7700T load check: 460800 overload refused, 84 % saves, 57600 overload refused, Ethernet everything at 200 Hz saves
    "oct3_sequences_test.py",  # OCT-022 the five measurement sequences: sources, duplicate refused with a cross each, Reset, new orders saved, read back, stored
    "oct3_constellation_test.py",  # OCT-023 constellation chips: factory 0x5F, none refused, GPS only saves (read back); fails: SBAS alone saves (open point 2)
    "oct3_ethernet_settings_test.py",  # OCT-024 Ethernet: address boxes, Static IP and port saved with the restart text, empty / 256 refused, factory values back
    "oct3_restart_message_test.py",  # OCT-025 Save messages: restart text for restart settings, reconnect text for baud, none for the lever arm
    "oct3_can_test.py",  # OCT-026 (simulator part) CAN output, termination, source address and PGN saved together, read back, stored
    "oct3_wmm_test.py",  # OCT-028 WMM Calculate and Save behind a recorder: 0x0075 never read, one write with the shown values on the button
    "oct3_urfr_test.py",  # OCT-029 URFR on OCT3-NS7700T: its 3D model, -90 Z Submit Yes, the matrix sent, Retrieve shows it (-1 / 0 / 1), stored
    "oct3_aiding_view_test.py",  # OCT-031 External Aiding Simulator on OCT3-NS7700T: six cards, no warnings, all sending 60 s, Stop
    # Virtual port cases: AICS on COM10, the fake device (helpers/virtual_device.py) on COM11 of the com0com pair
    "cancel_search_test.py",  # GEN-013 Cancel during the baud search: "Connection cancelled.", no further step, port closed
    "device_not_detected_test.py",  # GEN-014 nothing answers: six baud steps in order, "Device not detected.", only identity reads
    "port_in_use_test.py",  # GEN-015 COM10 held by another program: "Unable to open COM10 ...", no search, nothing sent
    "raw_data_faults_test.py",  # GEN-039 garbage, good and bad-checksum NMEA in the stream: Raw Data lists each, bad values never shown
    "diagnostics_leds_test.py",  # GEN-041 random status words through the fake device: every Diagnostics LED and text follows (OCT3 Dual antenna fix defect)
    "aiding_frames_test.py",  # GEN-069 each aiding card alone and all six at once: exact frames every 0.5 s, none after Stop
    "no_fix_question_test.py",  # GEN-073 Use current position without a GNSS fix: question, No / Yes, "The device sends no position"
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
