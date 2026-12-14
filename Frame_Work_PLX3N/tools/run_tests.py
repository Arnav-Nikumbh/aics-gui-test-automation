"""Run the PLX3N hardware GUI tests in sequence.

The user first chooses the RS232 and USB ports in a window; the tests then use
that choice as it is.
"""

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from Frame_Work_PLX3N.tools.select_ports import select_ports


TEST_FILES = (
    "connect_disconnect_test.py",  # HW-001..HW-012 connect, connection progress, disconnect (RS232 / USB)
    "disconnect_while_connecting_test.py",  # HW-013..HW-016 disconnect mid-connection (RS232 / USB, File menu / Toolbar)
    "exit_gui_test.py",  # HW-017..HW-018 exit GUI with a connected device (RS232: File > Exit, USB: window X)
    "views_test.py",  # HW-019..HW-021 two GUIs (left RS232, right USB): views open and close from toolbar / View menu in both, views available (USB)
    "raw_data_view_binary_test.py",  # HW-022 Raw Data views of two GUIs (left RS232, right USB): six binary packets at 1 Hz, same in both
    "raw_data_view_nmea_test.py",  # HW-023 Raw Data views of two GUIs (left RS232, right USB): seven NMEA sentences at 1 Hz, same in both
    "baud_rate_test.py",  # HW-024..HW-025 two GUIs: every RS232 / UART baud rate is saved from one GUI and the other reconnects over it
    "nav_para1_log_test.py",  # HW-026..HW-028 two GUIs (left RS232, right USB): 60 s NAV_PARA1 log and its CSV on both ports, checked against the logged frames and against each other
    "packet_switch_log_test.py",  # HW-029..HW-035 one GUI (RS232): the six binary packets switched every 10 s while logging, the .log and the exported CSV (one row per frame, only that packet's data)
    "packet_add_log_test.py",  # HW-036..HW-042 one GUI (RS232): the six binary packets turned on one by one every 10 s while logging, the .log and the exported CSV (one row per frame, only that packet's data)
    "binary_views_vs_raw_data_test.py",  # HW-043..HW-054 one GUI (RS232), connected once: NAV_PARA1, NAV_PARA2, SENS_PARA, GPS_PARA, PURE_INS, EXT_GPS_PARA, each alone at 1 Hz in turn; every view that shows it against 5 consecutive Raw Data View frames (replaces the six per-packet files, kept in tests/)
    "nmea_views_vs_raw_data_test.py",  # HW-055..HW-073 one GUI (RS232 NMEA), connected once: GPGGA, GPRMC, AOATT, AOVEL, AOSTS, AOSEN, AOGPS, each alone at 1 Hz in turn; every view that shows it against 5 consecutive Raw Data View sentences (replaces the seven per-sentence files, kept in tests/)
    "nav_para2_log_test.py",  # HW-074..HW-076 two GUIs (left RS232, right USB): 60 s NAV_PARA2 log and its CSV on both ports, checked against the logged frames and against each other
    "sens_para_log_test.py",  # HW-077..HW-079 the same for SENS_PARA
    "gps_para_log_test.py",  # HW-080..HW-082 the same for GPS_PARA
    "pure_ins_log_test.py",  # HW-083..HW-085 the same for PURE_INS
    "ext_gps_para_log_test.py",  # HW-086..HW-088 the same for EXT_GPS_PARA (no time stamp: rows of the two CSVs matched by position)
)


def main(test_files=TEST_FILES):
    if not select_ports():
        print("No ports selected. Nothing was run.", flush=True)
        return 1

    tests_directory = PROJECT_ROOT / "Frame_Work_PLX3N" / "tests"
    failed_tests = []

    print(f"Running {len(test_files)} listed test files.", flush=True)

    for test_file in test_files:
        test_path = tests_directory / test_file
        print(f"\nRunning {test_file}...", flush=True)
        result = subprocess.run(
            [sys.executable, str(test_path)],
            cwd=PROJECT_ROOT,
            check=False,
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


if __name__ == "__main__":
    raise SystemExit(main())
