# GUI test automation – Aeron INS Connect Suite (overview for writing new test cases)

You will be asked to design or write automated test cases for a desktop GUI. You cannot run anything yourself, so
the test you write has to be right the first time: self-checking, readable, and reporting what it saw. This file says
how we automate, what already exists, and the rules to follow. Where something is not stated here, ask instead of guessing.

## 1. What is being tested

- **Application under test:** *Aeron INS Connect Suite* v1.3 – a **JavaFX** desktop app (shipped as
  `ARN_INS_CNT_STE_v1.3_opti.jar`, run with the bundled JDK 11 + OpenJFX 11). It connects over a serial port to inertial
  navigation devices (PLX3-N, PLX3-A, PLX2, OCT2, OCT3, ALD) and shows their data in "views" (Velocity, Heading,
  Raw Data Packet, Configuration, Product Info, Diagnostic, …).
- **Language / driver:** Python 3 with **pywinauto (UIA backend)**. Tests start the app themselves
  (`helpers/launch_app.py`), find controls, click, read text, and write a result row.
- **OS:** Windows 11, run from PowerShell.

## 2. Two frameworks (do not mix them)

| | `Frame_Work/` (virtual) | `Frame_Work_PLX3N/` (hardware) |
|---|---|---|
| Device | A **Python virtual device** on COM11 (a com0com pair); the GUI connects on COM10 | A **real PLX3-N** connected by two physical USB-serial ports: **RS232** and **USB (UART)** |
| Test ids | `TC-001` … `TC-132` (old ones in `tools/run_tests.py`, new ones in `tools/run_new_tests.py`) | `HW-001` … `HW-025` (all listed in `tools/run_tests.py`) |
| Report | `GUI TEST REPORT/test_results.json` | `HW TEST REPORT/test_results.json` |
| Status | Mature, ~130 tests | Built **one test at a time**, each discussed first |

**The hardware framework (`Frame_Work_PLX3N`) is the one being extended now.** Everything below is about it unless
stated otherwise. Tests for **AICS v2** go in a third framework, `Frame_Work_AICS2/` (see §13); do not mix it with the
two v1 frameworks either.

## 3. Hardware framework layout

```
Frame_Work_PLX3N/
  helpers/
    launch_app.py         launch_app() -> (app, main_window); waits for the window to be ready
    hw_config.py          the user's chosen RS232_PORT / USB_PORT; get_rs232_port(), get_usb_port()
    scenario_runner.py    Row, Scenario, run_scenarios, resolve_ports, ensure_ports_selected, write_rows, summarize
    dual_gui.py           launch_two_guis() (left/right half of screen), connect_both(), close_guis()
    two_gui_raw_view.py   shared flow of the raw-data tests; connect_guis(guis, ports, log)
    connect_port.py       connect_device(window, open_with="button"|"file", port_name=...)
    connection_checks.py  status bar + connection checks (see §6)
    view_checks.py        open_view / close_view_pane / toolbar and View-menu helpers
    config_view.py        Configuration View helpers: select_tab, choose_many, click, wait_enabled, shown_values
    dialogs.py            dismiss_dialog(app, window, title_parts, timeout)
    raw_data.py           Raw Data Packet View parsing: PacketSet, wait_for_packets, compare_views
    velocity_view.py      Velocity View: VelocityView (fields by help text), wait_settled, average, count_changes
    diagnostic_view.py    Diagnostic View: open_pane, snapshot / stable_snapshot (LED colours from pixels), diff, active_sources
    ins_status.py         INS Status Flag table (bit -> parameter / filter source / Diagnostic View LED), the user's table; picture in docs/ins_status_flag.png; describe(ins_sts)
    diagnostic_ins_status.py  finds the Diagnostic View LEDs ins_status.py lists and returns their colours as one 32-bit INS_STS (find_leds + read_ins_status, or ins_status_from_view); the test compares it with the packet's (SHOWN_MASK, differences)
    hw_status.py          Hardware Health Status Flag table (bit -> parameter / significance / Diagnostic View LED), the user's table; picture in docs/hw_status_flag.png; reset flag (bit 14) and GNSS Fix Type (bits 17..20) apart
    diagnostic_hw_status.py   the same for HW_STS: health LEDs (red = 1, green = 0) and reset flag ("WDT Reset" = bit 14) as one 32-bit word (find_leds + read_hw_status, or hw_status_from_view)
    aiding_simulator.py   External Aiding Simulator View: AidingSimulator (NED Velocity enter / press / stop)
    settings_save.py      save_tab: choose options in a Configuration View tab, Save, log the values before
    log_csv.py            File > Start Log / Stop Log (timed) / Export Log To CSV, the .log / .csv files they write, archive()
    nav_para1.py          NAV_PARA1 frame layout and decode, .log frame checks, the exported CSV (Table, compare_row, compare_tables)
    binary_log.py         frames of a binary .log (any packet): parse, runs, the 23-byte Save frame (0x0212) and its rates
    packet_log.py         one GUI on RS232: a schedule of which binary packets are on per 10 s slot, timed Saves while logging, export, per-packet and whole-log checks (packet_switch_log_test, packet_add_log_test)
    nav_para2.py          NAV_PARA2 frame layout and decode (from the virtual profile)
    packet_frames.py      SENS_PARA / GPS_PARA / PURE_INS / EXT_GPS_PARA layouts and decode (from the virtual profiles)
    nmea_sentences.py     the seven NMEA sentences: checksum, decode to what the views show (as the GUI's own parser converts)
    view_fields.py        catalogue: which packet / NMEA sentence feeds which text field of which view (views_for)
    packet_views.py       one packet at 1 Hz on RS232: its views, one after the other, against 5 Raw Data frames (Spec, run)
    two_gui_packet_log.py two GUIs log ONE binary packet for 60 s and export the CSV: Spec (CSV column <-> decoded key), run(spec); the log tests of NAV_PARA2 .. EXT_GPS_PARA (nav_para1_log_test.py keeps its own copy of the flow)
    ui_helpers.py         low-level UIA helpers, dialogs, tile_side_by_side
    report_helper.py      TestReport.add_result(...) -> appends to HW TEST REPORT/test_results.json
  tests/                  one file per test (or small group of rows); each is runnable on its own
  tools/
    select_ports.py       small window where the user picks the RS232 and USB port; saved into hw_config.py
    probe_packet_log.py   not a test: logs one packet on RS232 for 30 s and dumps the .log frames and every CSV column (HW TEST REPORT/Logs/probe_<packet>.txt), to build a log test's column mapping
    run_tests.py          runs every file in TEST_FILES as a subprocess, one after the other
```

Run one test: `python Frame_Work_PLX3N\tests\<file>.py` (from the project root). Run all: `python Frame_Work_PLX3N\tools\run_tests.py`.

## 4. Anatomy of a test

Every test file follows the same shape. Copy it.

1. **Docstring first.** `HW-0xx: <title>` then the scenario in plain words: what is set up, what is done, what must
   hold, what happens when a port is missing, what is left changed. Keep it accurate – it is the spec.
2. **Add the project root to `sys.path`** (`Path(__file__).resolve().parents[2]`), then import from
   `Frame_Work_PLX3N.helpers...`.
3. **Define `Row`(s):** `Row(test_case_id, name, expected_output)`. `expected_output` is a full sentence of what a
   tester would expect to see (it is shown in the report next to the result).
4. **`ensure_ports_selected()`** – opens the port-selection window if no ports are chosen yet.
5. **`resolve_ports()`** – returns `{label: (port, problem)}`. If a needed port is missing, fail the row with
   `"<RS232|USB> port not connected."` and stop. Never skip silently.
6. **Launch GUI(s)** – `launch_app()` for one GUI, `launch_two_guis()` for two (left = RS232, right = USB).
   Connect with `connect_guis(...)` / `connect_device(...)`, then verify with `checks.check_connected(...)`.
7. **Do the steps**, collecting a human-readable `log` list as you go.
8. **Assert with named checks:** build a dict `{"description of what must hold": bool}` and pass it to
   `checks.report_checks(dict, details)`. It returns `(passed, text)`; put `text` in the log. One dict entry = one
   thing a reviewer can read in the report. Do not use bare `assert` for expected outcomes – only for broken
   preconditions inside helpers.
9. **`row.finish(passed, "\n\n".join(log))`** for the normal outcome; **`row.fail(remarks, output)`** for a
   precondition failure. If only some sub-checks failed, set a specific `row.remarks` (e.g. which baud rates failed).
10. **Wrap everything in try/except/finally:** on an exception call `row.fail("Test did not complete.", ...)` with the
    error text; in `finally` always `write_rows({...}, fatal_error)` and then `close_guis(*guis)` (or `app.kill()`).
    A crashed test must still leave a FAIL row in the report and no orphan java.exe.
11. **Return `summarize(rows)` as the exit code** (`raise SystemExit(main())`). 0 = all rows passed.
12. **Register the test:** append the filename to `TEST_FILES` in `tools/run_tests.py` with a comment
    `# HW-0xx <what it checks>`.

Skeleton:

```python
"""HW-0xx: <title> - <one-line summary>.

<Steps and expected results in plain words. What is left changed. Port-missing behaviour.>
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import view_checks
from Frame_Work_PLX3N.helpers import connection_checks as checks
from Frame_Work_PLX3N.helpers.dual_gui import close_guis, launch_two_guis
from Frame_Work_PLX3N.helpers.scenario_runner import (
    Row, ensure_ports_selected, resolve_ports, summarize, write_rows,
)
from Frame_Work_PLX3N.helpers.two_gui_raw_view import connect_guis


def main():
    row = Row("HW-0xx", "<name>", "<what a tester expects to see>")
    if not ensure_ports_selected():
        return 1
    guis, log, fatal_error = (), [], None
    try:
        ports = resolve_ports()
        missing = [label for label, (_, problem) in ports.items() if problem is not None]
        if missing:
            row.fail(f"{' and '.join(missing)} port not connected.", "\n".join(ports[m][1] for m in missing))
        else:
            guis = launch_two_guis()
            if not connect_guis(guis, ports, log):
                row.fail("A GUI did not connect.", "\n\n".join(log))
            else:
                ...  # steps; append readable text to `log`
                passed, text = checks.report_checks({"<what must hold>": condition}, ["<details>"])
                log.append(text)
                row.finish(passed, "\n\n".join(log))
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        row.fail("Test did not complete.", "\n\n".join(log + [fatal_error]))
    finally:
        try:
            write_rows({row.test_case_id: row}, fatal_error)
        finally:
            close_guis(*guis)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
```

For several rows or several ports in one file, use `Scenario` + `run_scenarios(rows, scenarios, run_scenario)`
(`scenario_runner.py`): it launches the GUI once (or per scenario with `fresh_gui=True`), fails the rows of a missing
port, keeps going after a failed scenario, and writes every row at the end.

## 5. The report row

`Row` → `TestReport.add_result` → one JSON object appended to `HW TEST REPORT/test_results.json`:
`test_case_id`, `name`, `expected_output`, `status` (PASS/FAIL), `output` (the log), `remarks`, `screenshot`, `timestamp`.
A viewer (`report.html` + `report_server.py`) reads that file. So write `output` for a human who was not there:
what was set, what was read back, how long it took, and which check failed and why.

## 6. How the GUI is driven (pywinauto + UIA facts)

- JavaFX `fx:id` is exposed as the UIA **HelpText** (`accessibleHelp`). Find controls by help text, never by pixel
  position or by index. Examples: toolbar `messageViewButton`, view pane `rawDataWindow`, Configuration View
  `configViewButton` / `configWindow`, Save button `outputSettingSaveBtn`, baud boxes `baudRate232ChoiceBox` /
  `baudRateUartChoiceBox`, Output Type boxes `rs232OpTypeCb` / `uartOpTypeCb`.
- Control mapping: TextField → Edit, Label → Text, ChoiceBox → ComboBox (empty name; value read from its selected text).
  ChoiceBox lists open as MenuItems under the main window; use `config_view.choose_many(pane, {help_text: "value"})`.
- **Status bar:** `checks.get_field_text(controls, "device_status")` and `"comport_baudrate"` (text like `COM9 | 115200`).
  Known statuses: `All settings retrieved.` (connected), `Settings retrieval failed.`, and after saves
  `Setting serial output configuration done.` (also "Retrieving …", "platform", "sensor", "leverarm", "CAN" variants).
  The status LED: green = retrieved, red = failed, grey = disconnected.
- Expected device name on a PLX3-N: `PLX3-N` (`checks.EXPECTED_DEVICE_NAME`).
- **Always `bring_to_front` the GUI window before a click or pixel read** (the user works in other windows during runs).
  With two GUIs there is only one mouse, so actions on the two windows are done one after another.
- Toolbar view buttons toggle (a second click closes the view). The Firmware Update View only closes via its pane's
  Close button. File > Disconnect closes all views.
- Use `wait_for_status` / `wait_enabled` / `wait_for_packets`-style **polling with a timeout**; avoid fixed `sleep`
  except for a short, commented settle time (e.g. the device switching baud rate after a save).
- Dialogs are top-level windows of the GUI process. Use `dialogs.dismiss_dialog(app, window, ("Baud rate",), timeout)`
  and check the title/message. **Never press OK on an unexpected dialog in firmware tests** – it could start a flash.
- Native file dialogs block UIA; they need the Win32 backend (see `Frame_Work/helpers/file_dialog.py`).
- Text fields drop every key once they hold their maximum length, even when the text is selected – clear with
  `^a{BACKSPACE}` first. In `type_keys`, `~` means Enter, so use `set_edit_text` for paths.
- Toolbar "Overflow button": with the GUI on half the screen the toolbar may collapse; treat it as not a view.

## 7. Domain facts worth knowing

- **Serial frame (binary):** `05 05 05 05`, length (uint16 BE = frame size − 1), command (2 bytes), payload (LE
  values), CRC = XOR of all previous bytes. Output packets and their 8-byte headers:
  NAV_PARA1 `05 05 05 05 00 48 AA A1`, NAV_PARA2 `… 00 50 A2 A2`, SENS_PARA `… 00 50 A2 A3`, GPS_PARA `… 00 38 A2 A4`,
  PURE_INS `… 00 3C A2 A7`, EXT_GPS_PARA `… 00 30 A2 A8`.
- **NMEA** output is text lines (`$GPGGA,…*47`); the NMEA raw-data test uses seven sentences.
- **Raw Data Packet View** prints each frame as one line (hex bytes for binary, text for NMEA) and keeps only the
  **newest 21 lines**, so a test must poll often (`raw_data.py` reads every 0.2 s and rebuilds the full stream).
- Output settings: Output Type (Binary/NMEA) per port (RS232, UART); data rate per packet per port (OFF, 1, 5, 25, 50,
  100 … up to 200 NAV_PARA / 1000 SENS_PARA on PLX3). RS232 baud rates 57600…2000000; UART 57600…921600 (no 2000000).
  Saving a baud rate shows "Notice: Baud rate" asking the user to reconnect.
- The device keeps saved settings. Tests that change them **do not restore them** afterwards (see §9), but they
  **log the values from before the change** in the row output.
- **Log and CSV (measured on the real GUI):** File > Start Log writes `<serial>_<dd-mm-yyyy-HH-MM-SS>.log` in the
  project root (named after the second it starts in, so two GUIs need their starts ≥ 1 s apart); the `.log` is the raw
  frame stream (NAV_PARA1: 73 bytes per frame, whole frames only). File > Export Log To CSV opens a native "Open" dialog
  (Win32) and writes `<same name>.csv` next to the log, encoded cp1252 (`°` is byte B0), 70 columns for all packet types;
  the columns NAV_PARA1 does not carry stay 0. INS Date / INS Time are written without zero padding (`1/1/25`,
  `10:33:0`). pywinauto's `"ready"` wait state also needs the control to be enabled: read a disabled menu item with
  `wait("exists visible")`. A Save while logging finishes in ~0.1 s and writes a 23-byte frame (`05 05 05 05 00 16 02 12`,
  payload = the rates) into the .log; the log keeps running. The NAV_PARA1 byte layout is in `helpers/nav_para1.py` (decoded from a log, not from the ICD).

## 8. What the existing hardware tests cover (so you do not duplicate them)

| Rows | File | What it checks |
|---|---|---|
| HW-001..012 | connect_disconnect_test | Connect, connection progress statuses, disconnect – on RS232 and USB |
| HW-013..016 | disconnect_while_connecting_test | Disconnect mid-connection (RS232/USB × File menu/Toolbar) |
| HW-017..018 | exit_gui_test | Exit with a connected device (RS232: File > Exit, USB: window X) |
| HW-019..021 | views_test | Two GUIs: every view opens/closes from toolbar and View menu; views available; no extra items |
| HW-022 | raw_data_view_binary_test | Six binary packets at 1 Hz listed in both Raw Data views; the same lines, byte for byte, on RS232 and USB over 5 s |
| HW-023 | raw_data_view_nmea_test | Same for seven NMEA sentences |
| HW-024..025 | baud_rate_test | Every RS232 / UART baud rate: save from one GUI, the other reconnects over it and shows that rate |
| HW-026..044 | velocity_view_aiding_test | Two GUIs, one session: Velocity View and Diagnostic View follow the External Aiding Simulator's NED velocity (static baseline, axes, range steps, step and hold, Stop, filter sources), NMEA / Binary swapped between RS232 and UART, independent output rates, NAV_PARA1 / NAV_PARA2 only |
| HW-026..028 (renumbered; the ids in this table above this row are older, `tools/run_tests.py` is the source of truth) | nav_para1_log_test | Two GUIs log NAV_PARA1 (Binary, 5 Hz, all else OFF) for 60 s at the same time: per port the .log frames (header, CRC, 60 s ±1 s, 5 Hz × the measured log time ±1 frame, 0.2 s apart), the exported CSV (columns and values of every NAV_PARA1 parameter against the logged frames, nothing from other packets), File menu states, Raw Data view; then RS232 CSV against USB CSV |
| HW-048..054 | packet_switch_log_test | One GUI (RS232): Binary, one packet at 5 Hz, Start Log, every 10 s Save switches to the next packet (Configuration View stays open), Stop Log at 60 s, export: per packet its Save, its 10 s block in the .log and its CSV rows (one per frame, only its data); HW-054: CSV rows = 5 Hz (highest packet rate) × log time. Known GUI defect (user confirmed): with NAV_PARA1 switched off the CSV stops (50 rows of ~301) and the other packets' data is never exported; .log and CSV are kept in the project root |
| HW-055..061 | packet_add_log_test | Same session, but the packets are turned on one by one (NAV_PARA1, then + NAV_PARA2 ... all six in the last 10 s): per packet its Save, its frames per slot in the .log, its CSV rows; HW-061: CSV rows = 5 Hz × log time. CSV model (user): one row per tick of the highest packet rate; each packet fills its own columns (`nav_para1.PACKET_COLUMNS`) from the slot it is on. Passes 7/7 |

| HW-062 | nav_para1_views_test | One GUI (RS232): Binary, only NAV_PARA1 at 1 Hz, Configuration View closed, then every view (not Configuration, Firmware Update) opened: the views with NAV_PARA1 fields are dragged to cover as few value fields as possible (`view_checks.move_view_to`), the rest are stacked. For 20 frames the NAV_PARA1 fields (Velocity VN/VE/VD, Heading, Cockpit roll/pitch/heading, Altitude, Position and Maps Position lat/lon/alt; field lists read from the jar's FXML) must show that frame's decoded value within 0.8 s and change at least once; every other text field (VX/VY/VZ, fix type, GNSS, ECEF, IMU, Pure Inertial, Product Info, Distance Calculator, Aiding Simulator) must not change and must show none of the frames' values |

HW-062 is skipped: it stays in `tests/` but is commented out of `TEST_FILES`.

| HW-063..068 | views_vs_raw_data_test | Two GUIs connect in parallel (left RS232, right USB); Binary, only NAV_PARA1 at 5 Hz on both ports (saved from the left GUI); Raw Data View open in both; then one row per view (Velocity, Heading, Cockpit, Altitude, Position, Maps Position): the view is opened in both GUIs, each GUI is read for 5 s against its Raw Data View (every NAV_PARA1 field shows a value of the frame just listed and every new value, 5 Hz, 0.2 s time stamps), the view is closed. Shared code: `helpers/nav_para1_views.py` |

| HW-069..074 | nav_para1_views_vs_raw_data_test | One GUI (RS232): Binary, only NAV_PARA1 at 1 Hz, Raw Data View dragged to the right edge; then one row per view (Velocity, Heading, Cockpit, Altitude, Position, Maps Position): 5 consecutive new Raw Data frames (time stamps 1 s apart) are decoded and the view's fields (found by help text) must each show that frame's value within 0.8 s. No overlap check and no "view changed" check (an unchanged value does not update the view). Shared helpers added to `helpers/nav_para1_views.py`: `open_view`, `wait_for_nav_para1`, `read_fields` |

**The `*_views_vs_raw_data_test` files test only the views a packet feeds, one view after the other, 5 frames each.** The row that checked the views without the packet's data (stay still / read zero) was removed at the user's request on 2026-11-05, and the rows were renumbered contiguously (they were HW-069..110).

| HW-075..076 | nav_para2_views_vs_raw_data_test | Same test as HW-069..074 for NAV_PARA2 (only NAV_PARA2 at 1 Hz on RS232, Raw Data View at the right): HW-075 ECEF Position and Quaternion View (Q0..Q3, ECEF X/Y/Z), HW-076 Velocity View VX/VY/VZ, each against 5 consecutive Raw Data frames. The shared flow is `helpers/packet_views.py` (`Spec` + `run(spec)`), the layout `helpers/nav_para2.py` (from the virtual profile, **not yet verified on the real PLX3-N**). `nav_para1_views_vs_raw_data_test.py` (NAV_PARA1) still has its own copy of the flow |
| HW-077..080 | sens_para_ / gps_para_ / pure_ins_ / ext_gps_para_views_vs_raw_data_test | The same test for the other four packets (user: "same for all other packets"), one row each: the packet's view fields against 5 consecutive Raw Data frames. HW-077 SENS_PARA (IMU View), HW-078 GPS_PARA (GNSS View: lat, lon, MSL alt = alt - undulation, undulation, DOPs, satellites, fix; the fix type text and jamming/spoofing LEDs are not compared), HW-079 PURE_INS (Pure Inertial Output View, angles in degrees), HW-080 EXT_GPS_PARA (GNSS View hAcc/vAcc/sAcc/VDOP/VN/VE/VD; no time stamp in the packet, so the 1 s spacing is by arrival, +/- 0.3 s). Each file is a `Spec` for `packet_views.run`; which packet feeds which field is the catalogue in `helpers/view_fields.py` (`views_for`), the layouts are in `helpers/packet_frames.py` (all from the virtual profiles, **not yet verified on the real PLX3-N**) |

| HW-081..099 | gpgga_ / gprmc_ / aoatt_ / aovel_ / aosts_ / aosen_ / aogps_views_vs_raw_data_test | The same test for each NMEA sentence on RS232 (Output Type NMEA, only that sentence at 1 Hz): one row per view the sentence feeds, against 5 consecutive Raw Data sentences. GPGGA HW-081..084 (GNSS satellites/HDOP/undulation/fix/alt, Altitude, Position, Maps), GPRMC HW-085..090 (GNSS fix, Heading, Cockpit heading = COG, Position, Maps, Velocity speed = SOG x 0.514444), AOATT HW-091..093 (Q0..Q3, Heading, Cockpit), AOVEL HW-094 (Velocity incl. speed), AOSTS HW-095 (GNSS fix = HW_STS bit 16), HW-096 (Diagnostic View INS status: the Filter Source LEDs read back as a 32-bit INS_STS by `helpers/diagnostic_ins_status.py`, compared with the sentence's in the 20 bits that have a LED; output only the two words and MATCH / NOT MATCH) and HW-097 (Diagnostic View hardware status: health LEDs and reset flag read back as a 32-bit HW_STS by `helpers/diagnostic_hw_status.py`, compared in the 19 bits the view shows; the GUI's Ext Magnetometer / Ext Air Speed / Hardware Version Detection LEDs sit on bits 22 / 23 / 31, which the user's table names Ethernet link status / IP known / Reserved: left out, open question to the user) – separate rows at the user's request 2026-11-06, which renumbered AOSEN / AOGPS, AOSEN HW-098 (IMU), AOGPS HW-099 (GNSS fix/sat/lat/lon/alt/PDOP). First real run (2026-11-06): all 50 Diagnostic View LEDs found by help text, all bits matched except Position bits 1 / 2, whose LEDs were swapped in ins_status.py at the time (the test caught it), 0 sentences skipped at 1 Hz. GPGGA / GPRMC / AOSTS carry a time (1 s +/- 0.01 s); the others are judged by arrival (+/- 0.3 s) |

Facts read from the GUI jar (`nmea/NMEAProcessor$*`, `application/*ViewController$1` with the bundled JDK's `javap`): the NMEA checksum is the XOR of the characters between `$` and `*`; AOSEN acceleration is shown as `A x -9.7841` (sign flipped), its body rates converted rad/s -> deg/s, its Euler rates **not** converted (suspected GUI defect, not confirmed by the user); the PLX3-N GNSS View shows altitude as `aogpsAlt - undulation`, so with only GPGGA on it shows `-undulation`; every view shows the data object's value with `String.format` (`%.2f`, Quaternion `%.4f`, IMU acc `%.3f` / rates `%.4f`, GNSS lat/lon `%.8f`); the PLX3-N Diagnostic View (`DiagnosticViewController_PLX3$1`, refreshed every 100 ms) paints a Filter Source LED green (`#00f700`) when its INS_STS bit is set and grey (`#e6e6e6`) otherwise (Position bits 0-2, Attitude 5-7, Heading 10-14, Horizontal velocity 16-18, Altitude 22-25, Vertical velocity = the 2-bit code in bits 31..30: 0 Inertial, 1 GNSS, 2 Barometer, 3 External), a health LED red (`#ff0000`) when HW_STS bit N is set and green otherwise (Ext Magnetometer = bit 22, Ext Air Speed = bit 23, both grey when `SensorConfig.mag` / `airSpd` is 0), the reset flag text from HW_STS bits 14/15 ("PWR Reset" both clear, "WDT Reset" only bit 14, else "-"); the alignment LEDs come from NAV_PARA2, not from AOSTS. The `*_views_vs_raw_data_test` files run connect, Save and every row in one GUI session (user: no GUI restart after the Save).

| HW-074..088 | nav_para2_ / sens_para_ / gps_para_ / pure_ins_ / ext_gps_para_log_test | The nav_para1_log_test scenario for the other five binary packets, one file and three rows each (RS232 log, USB log, the two CSVs against each other): ids HW-074..076 NAV_PARA2, 077..079 SENS_PARA, 080..082 GPS_PARA, 083..085 PURE_INS, 086..088 EXT_GPS_PARA. Two GUIs, only that packet at 5 Hz, 60 s log, Export Log To CSV; per port: SAVE status, Raw Data view lists only the packet, File menu states, .log only whole frames of the packet (header, size, CRC), 60 s ±1 s, 5 Hz × measured time ±1 frame, the CSV (columns exist, no blank cell, one row per frame, values = the decoded frame at the CSV's own number of decimals, 0.2 s apart, every other packet's column 0), GUI still connected. Each file is a `Spec` (CSV column <-> decoded key) for `helpers/two_gui_packet_log.py` (`run(spec)`); the CSV mapping was read from a real log with `tools/probe_packet_log.py <PACKET>` (one GUI, RS232, 30 s, dumps the .log frames and every CSV column). Measured on the real unit: the CSV works with NAV_PARA1 never on; NAV_PARA2 / PURE_INS also fill INS Status / Hardware Status; NAV_PARA2 Alignment Status = low byte of the 4 bytes at frame offset 76; NAV_PARA2 ECEF values are not plausible positions (up to 5e11 m, change every frame; the GUI shows the same); GPS_PARA / EXT_GPS_PARA values are constants (no GNSS fix) and GPS_PARA's Fix / Fix Type / Number Of Satellite are not compared (bit layout unknown); EXT_GPS_PARA has no time stamp (CSV time columns 0/0/0, 0:0:0, 0), so its two CSVs are matched by position (`compare_by_position`). All 15 rows passed on 2026-11-17 |

The next free id is **HW-089**.

## 9. Standing rules (the user set these – follow them)

1. **Build tests one at a time, and discuss first.** Do not scaffold or bulk-copy anything from the virtual framework.
   Before writing a test, propose its checks (what it will verify, include, and leave out) and wait for agreement.
2. **Ids in creation order.** Next `HW-0xx` after the highest in `run_tests.py`; never skip or pre-allocate.
   Append the file to `TEST_FILES` immediately with a one-line comment.
3. **No settings restore** on the PLX3-N after a test changes saved settings (don't add a restore step; don't re-ask),
   unless the change is risky (factory restore, firmware, an unusual baud). Always log the "before" values.
4. **No virtual ports** in `Frame_Work_PLX3N`. Real hardware only. (Virtual-device rules – random packet values, only
   the packets a test needs at 5 Hz, one shared port COM11 – apply to `Frame_Work/` only.)
5. **Keep load low.** Do not raise data rates or open every view at maximum rate; the laptop overheats.
6. **Match the surrounding code:** same naming, comment density, helper style. Reuse a helper before writing a new one;
   put anything used by two tests into `helpers/`. Do not add features or abstractions a test does not need.
7. **A missing or unselected port fails the row** with `"<port> port not connected."` – it never skips or passes.
8. **Fail loudly and specifically.** A failing check must say what was expected, what was seen, and (for sweeps such
   as every baud rate) keep going to the next item and list every item that failed in `remarks`.

## 10. Checklist for a robust test (apply before you hand a test back)

- [ ] Docstring states steps, expected results, side effects, and port-missing behaviour – and matches the code.
- [ ] Each expected outcome is a **named check** in a `report_checks` dict; nothing is verified only by "no exception".
- [ ] Checks cover the **positive** result and the relevant **negative** (nothing extra appeared, no error dialog, the
      other port/GUI unaffected, status bar and LED agree).
- [ ] Waits are **condition + timeout** polls, never a bare `sleep`; every timeout is a named constant.
- [ ] Controls are found by help text; the window is brought to front before clicks/pixel reads.
- [ ] The log records "before" values, values chosen, values read back, and timings.
- [ ] Failure of one iteration doesn't abort the sweep; an exception still writes a FAIL row and closes the GUIs.
- [ ] No hard-coded COM ports – only `hw_config` / `resolve_ports()`.
- [ ] Deterministic where possible; if anything is random, print the seed so a failure can be reproduced.
- [ ] Added to `TEST_FILES` with the right id and comment.

## 11. How to answer a request for a new test

1. Restate the scenario in 2–3 lines and list **assumptions** (which ports/GUIs, what changes on the device).
2. Propose the **checks** (a table: check → how it is measured → pass criterion), plus risks and what is left out.
3. Wait for approval, then give: the complete test file, the `TEST_FILES` line, and any new/changed helper function
   with its signature. Say plainly what you could not verify without running it (control help texts you inferred,
   timings you guessed) so it can be probed on the GUI first.
4. If a check fails on the real GUI, change the expectation only when the app's behaviour is shown to be intended;
   otherwise report it as a GUI defect rather than weakening the test.

## 12. Background reading (in the repo)

- `Frame_Work/GUI_TEST_LEARNINGS.md` – everything learned building the virtual-device tests: protocol details, device
  models by serial prefix, JavaFX/UIA quirks, confirmed GUI limits and messages, and known GUI defects found.
- The existing tests in `Frame_Work_PLX3N/tests/` – `baud_rate_test.py` (two GUIs, sweep, per-item pass/fail) and
  `views_test.py` / `raw_data_view_binary_test.py` (+ `helpers/two_gui_raw_view.py`) are the best templates.

## 13. AICS v2 framework (`Frame_Work_AICS2/`)

- **Application under test:** AICS v2 (Aeron INS Connect Suite 2.0.0-M1), Java 21 + JavaFX 21. Products: PLX2-NS10,
  PLX3-N, OCT2-NS7300D-01A, OCT3-NS7700T, OCT3-NS7710-HP; the major product is Octantis (OCT3-NS7700T chosen first).
  Tests start it with the v2 source folder's `run-app.ps1` (engineering build: the port list starts with
  "Device simulator (127.0.0.1:47001)").
- **Test cases:** `AICS_v2_Test_Cases.xlsx` in this folder: sheet "Generic (all products)" `GEN-001`... and sheet
  "OCT3-NS7700T" `OCT-001`.... For v2 the test id is the one in that workbook (not the next free number). The
  workbook's Read me lists open points; its "Runs on" column says Simulator, Hardware, Virtual port or Both, and
  its "Automated" column (G, after Runs on, added 2026-12-10 for the testing lead's review) says Yes for a test that
  is written, in `TEST_FILES` and passing: set it to Yes when you register a new test.
- **Layout:** `helpers/app_config.py` (`AICS2_ROOT` = the folder with `run-app.ps1`, set once per PC;
  `EXPECTED_VERSION`), `launch_app.py` (`launch_app()` -> `RunningApp` with `.app`, `.window`, `.process_id`,
  `.start_seconds`; refuses if AICS is already open; `close_app(running)` kills java.exe, so no exit dialog),
  `ui_find.py` (`snapshot`, `find`, `is_shown`, `shown_texts`, `value_of`, `list_entries`, `open_menu`,
  `wait_until`, `bring_to_front`, `process_windows`), `dialogs.py` (`dialogs`, `find_dialog`, `is_modal`,
  `owner_handle`, `is_foreground`, `takes_input`, `DIALOG_OPEN_TIMEOUT` / `DIALOG_CLOSE_TIMEOUT`),
  `main_window.py` (`wait_for_start_screen`: waits for "Connect" and expands a collapsed sidebar; added 2026-12-11:
  `shown_theme` / `theme_button`, `dominant_colour` + `theme_of_colour` (the window's most common pixel colour),
  `sidebar_state`, `press_sidebar_toggle`), `app_exit.py` (2026-12-11: `request_close` (posted WM_CLOSE),
  `wait_for_exit_question`, `press_in_dialog`, `process_ended`, `exit_with_ok`, `restart_app`), `preferences.py`
  (2026-12-11: `read_raw` / `restore` of AICS's saved settings in the registry, `java_value`; THEME,
  SIDEBAR_COLLAPSED, ANGLE_UNIT), `live_values.py` (2026-12-11: `read_values` / `value_and_unit` (a live view's
  caption, value, unit in tree order), `decimals_of`, `wait_for_change`), `binary_frames.py` (2026-12-11: Raw Data
  lines to bytes, `frame_problems` (header, length, check byte), `message_definitions(product)` from the loaded
  descriptors, `decode` as TelemetryDecoder: raw x scale + offset, rad to degrees, g, knots; 2026-12-14:
  `frame_time`, a frame's time.utcSec + time.micro; later 2026-12-14: `DEV_INFO`, `streamed_messages(product)` (the
  definitions minus DEV_INFO 0xA2A6, which the simulator does not stream), `line_time(line, definitions)` (a whole
  frame's stamp, else None)), `raw_data.py`
  (2026-12-11: `frame_count` / `frames_rising` of the counter line, moved from GEN-019; 2026-12-14: `clear_lines`,
  the "Clear" button; later 2026-12-14: `clear_button` / `pause_button` (found with `ui_find.button_with_tooltip`, a
  direct UIA FindAll: a pywinauto snapshot with 1000 lines listed takes tens of seconds), `is_paused` / `set_paused`
  (Toggle pattern), `list_element` / `list_lines` (every ListItem's Name in one cached read), `CounterLine` (finds
  the counter Text once, `.read()` -> frames / nmea / lost / "not shown"), `MAX_LINES`, `COUNTER_LINE`),
  `views.content_elements` / `element_texts` (2026-12-14: the UIA element of each view
  window's content, its first Pane or List, and a cached read of only its Texts), `views.layout` (2026-12-11:
  sidebar rectangle and each view window's title, Maximise tooltip, Close button and content rectangle: its first
  Pane, or Raw Data's List), `views.window_button`, `choose_in_windows_menu`, `display_scale` (DPI / 96),
  `overlap`, `visible_parts`; `main_window.angle_unit_buttons` / `selected_angle_units` (Toggle pattern) /
  `press_angle_unit`, `view_vs_raw.py` (2026-12-14: the live-view-against-Raw-Data flow: `Spec` (case, view,
  `Field`s, saved settings, `prepare`, `extra`) and `run(spec)`; `number` / `status_text` fields, `position_fields`;
  `watch` with the history rule, `frame_checks`, `open_side_by_side` (= `open_tiled(window, titles, log)`, which
  opens and tiles any views, GEN-035); later 2026-12-14: a `Field` can name its
  sensor card (`card`, upper case; `label` = "RATE X") for repeated captions, unit `NO_UNIT` for values without one
  (Q0-Q3, PDOP...), `Reader` (reads only the view's content and Raw Data's list, the whole window as a fallback),
  each watch presses Raw Data's "Clear" first and skips lines stamped before it began, logs the read rate;
  `switch_product` for an `extra` that checks a second product), `device_link.py` (2026-12-14: read / write a
  property of the simulator directly while AICS is not connected), `preferences.ONLINE_MAP`, `logging_view.py`
  (2026-12-14, GEN-042..051: `LoggingView(window, log)` opens Logging & CSV Export and finds its content and the five
  buttons by tooltip once; `.read()` -> both cards' values by caption (Status, File, Folder, Elapsed, Size, "log
  message", Log file, Product, Progress, "csv message"), `.enabled()`, `.wait(condition, timeout)`; `record`
  (Start, wait, Stop), `choose_log` (Choose... with the mouse + the native dialog), `convert` (Convert, read until the
  end message, optional Cancel at a percent, 1 s of settle reads), `choose_product` / `product_lists` (the ChoiceBox),
  `converted_checks` (the card's "Saved ..." and the CSV against the Python copy), `cut_texts`; LogRecorder /
  CsvExportCard texts), `log_files.py` (logs folder from the registry's Documents, `split_frames` as StreamSplitter,
  `expected_csv` = a Python copy of LogToCsv / CsvRow, `compare_csv`, `read_csv`, `diagnostic_entries` /
  `logging_record` (AICS's diagnostic log), `test_folder(case)` = `AICS2 TEST REPORT/Logs/<case>` (git-ignored),
  `remove_outputs`), `file_dialog.py` (the native Open dialog by Win32, as v1), `connection.disconnect_fast`,
  `ui_find.buttons_with_tooltips`, `status_lights.tab_contents` (moved from GEN-074), `binary_frames.decode` now adds
  nav.speed as TelemetryDecoder, `config_model.py` (2026-12-15, GEN-052..063: a Python copy of Configuration from the
  descriptors: `tabs` / `settings_of` / `short_tab_name` / `tab_tooltip` (ConfigurationLayout), `read_message`,
  `shown_values` (ValueCodec + ReplyMapping), `text_of` / `option_text` (SettingText), editor kinds and the tokens each
  input shows, `registered_controls` (mark order) and `port_sheet` (PortSheet), messages (`box_tooltip`,
  `out_of_range_message`, `empty_message`, `not_a_number_message`, `whole_number_message`, sequence and minSelected
  messages, `save_message`, `NOTHING_CHANGED`, `RESET_DONE`), `number_boxes`, `box_text` / `stored_value` / `step_of`,
  `rule_breaks` / `valid_payload`, `fits_write_layout`, `port_load` / `overload_message` (BandwidthCheck)),
  `config_view.py` (the Configuration window: `read_window` (one cached read of only its elements), `ConfigWindow`
  (`select_tab`, `press_and_wait`, `message`, `marks`), `tab_buttons`, `message` (full text from the label's tooltip) /
  `shown_message` (the on-screen, possibly cut, form), `marks` / `mark_summary`, `control_inputs` (a setting's inputs
  by mark order), `sheet_cell` / `sheet_cells`, `edits_with_tooltip`, `set_text`, `choose` / `list_entries` (ComboBox
  lists), `toggle`, `compare_values` (every input against stored values), `stored_payloads` / `make_valid` (direct
  simulator reads / writes), `start_run` -> `ConfigRun` (simulator, AICS, connect, Configuration; `.stored_now()`,
  `.close()`); 2026-12-15 afternoon: `start_run(view=, prepare=, port=)` (another view instead of Configuration;
  `prepare(run, log)` runs after the simulator starts, before the stored settings are read: a setup write or the
  recorder; `port` for the simulator behind the recorder), `read_window(window, title)` (any view window's elements),
  `switch_product`, `command_button` / `command_message` / `ask_command` / `read_question` (a command row and its
  question), `setting_edits(run, tab, key)` (a setting's Edits by mark order: one, or four for an address),
  `box_with_tooltip`, `try_limit` (type, Save, Retrieve and check one value: GEN-056 and OCT-018)),
  `tool_view.py` (2026-12-15: the tool and calibration windows: `view_items`, `message_beside`, `action_message`
  (an action line's message), `click` (mouse, for a button that opens an Alert), `question_with(window, pid, text)`
  (an Alert found by a text: they have no title of their own), `button_named`, `text_after`), `distance_view.py`
  (Distance Calculator), `urfr.py` (2026-12-15 evening, moved from GEN-065 for OCT-029: `Urfr` (`idle`, `state`,
  `press`, `replies` = the 0x0063 frames in Raw Data, `clear`, `ask`, `answer`, `submit_yes`, `retrieve`), the turn
  matrices, `turned`, `to_device`, `matrix_payload` / `payload_matrix` / `matrix_text`, the texts, `MODEL_FAILED`),
  `aiding_view.py` (2026-12-15 evening, moved from GEN-068 for OCT-031: `packets()` from aiding_packets.json,
  `read_cards`, `state`, `press`, `type_values`, `warnings` (connection warning and card notes), `VALID`, `SENDING` /
  `STOPPED` / `ALL_EQUAL`), `config_view.sheet_combo` / `choose_in_sheet` (a port-sheet cell's list) and
  `chip_inputs` / `chip_states` / `set_chips` (a chip setting's toggles by mark order; GEN-059 keeps its own copy),
  `recorder.py` (2026-12-15, OCT-006: `Recorder` on 127.0.0.1:47001 forwarding to the
  simulator on `TARGET_PORT` 47002, one `Session` per client with every byte it sent; `frame_id`, `read_target`),
  `virtual_device.py` (2026-12-15 evening, the Virtual port cases: `VirtualDevice` on COM11 between AICS on COM10 and
  the simulator on 47002: `transform(frame)` per simulator frame (return b"" to drop it), `inject(bytes)`, `sent` =
  every chunk AICS wrote with its arrival time (read every 20 ms), `app_frames()`, `app_open()` (DSR), `dropped_writes`;
  `target_port=None` = a silent device that reads and answers nothing; `start_run(product, rate, transform, log)` ->
  `VirtualRun` (`.window`, `.device`, `.close()`), `port_free`, `build_frame` / `with_field` / `check_byte` /
  `frame_id`, `nmea_sentence(body, wrong=)`, `status_fields(product)` and `StatusRewriter` (status words, or bits
  set / cleared, written into every frame that carries them, check byte recomputed)), `connection.choose_port` /
  `baud_order` / `search_steps`, `preferences.last_baud(port)`, `log_files.connect_record(port, since)` (AICS's
  "Connect on <port>: <STATUS> - <message>" line), `status_lights.check_tabs` (every tab's chips and LEDs against
  `status_model`, moved from GEN-074; an expected frozenset accepts any of its colours), `status_model.live_expected` /
  `disagreeing_repeats` (chips whose two source items give different colours for the same bits),
  `simulator.start_simulator(port=)` (runs SimulatorMain with `--port`), `views.content_elements` fix (2026-12-15: a
  view without a Pane or List, such as URFR, took the next window's list; now every non-glyph Text before a Close
  button ends the search), `view_catalog.py`
  (the 22 views, 6 sidebar sections and `NO_DEVICE_VIEWS`), `checks.py`
  (`report_checks`, as in v1), `scenario_runner.py` (`Row`, `write_rows`, `summarize`, as in v1), `report_helper.py`
  (v1 copy writing to `AICS2 TEST REPORT/test_results.json`). Added 2026-12-10 (afternoon): `ui_find.labels`
  (shown labels once each), `is_glyph`, `scroll_pane_of`, `scroll_into_view` (2026-12-14: `button_with_tooltip`,
  the one Button with that HelpText by a direct UIA FindAll); `views.py` (`open_view`,
  `view_window_titles`, `window_texts`, `close_all_views`, view window tooltips and timeouts); `build_files.py`
  (descriptor files from the aics-core jar AICS runs from: `products()`, `descriptor_versions()`, `common()`);
  `status_model.py` (Python copy of the status-word merge, decode and card layout rules) and `status_lights.py`
  (LED colour by pixels, `light_of`); `simulator.py` (`start_simulator(product, rate, serial=, software=)`,
  `stop_simulator`, `reported_identity`, `port_open`); `connection.py` (`StatusBar` fast reader with `read` /
  `watch`, `connect`, `disconnect`, `press`); `connect_checks.py` (`connect_and_check`: the GEN-011 checks);
  `product_info.py` (`read_product_info`; `identity_checks`: open Product Info and check MODEL, serial, Part ID,
  software and the exact firmware checksum); `product_views.py` (`locked_views` from the descriptor capabilities,
  `check_view`: one view's tooltip and window, locked with a reason or with content of its own; `check_views`: every
  view of a connected product; `sidebar_tooltips`); `firmware_checksums.py` (added 2026-12-11: CRC-32/MPEG-2, the
  simulator's processor checksums, Python copy of the Product Info checksum rule); `dialogs.in_title_bar` (moved
  from the GEN-003 test, 2026-12-11). `tools/run_tests.py` lists the test files
  (`TEST_FILES`, one comment per file with its GEN/OCT id). Report viewer: `AICS2 TEST REPORT\Open_Report.bat`
  (port 8767); `run-app.ps1` output of every start goes to `AICS2 TEST REPORT/Logs/`. There is no Windows PC on
  the intern's side: runs happen on a team Windows PC, set up and run as in `Frame_Work_AICS2/SETUP_WINDOWS.md`
  (keep it current when a test needs more, e.g. the simulator).
- **A test has the same anatomy as §4** (docstring as the spec, `Row`, named checks, try/except/finally that always
  writes the row and closes the app), importing from `Frame_Work_AICS2.helpers` only, never from the v1 frameworks.
- **Finding v2 controls (different from v1, §6).** Confirmed on the first Windows run (2026-12-10) from the GEN-001
  and GEN-002 reports and a short pywinauto look at the running app:
  - There is no fx:id help text; UIA AutomationId is `JavaFX<n>` (useless). Find a control by its Name (its visible
    text) or its HelpText (its tooltip).
  - **Tooltip = HelpText**, word for word as in the source (port list, Connect, the 22 sidebar buttons, the view
    window buttons). Multi-line tooltips keep their line breaks as `\n` (LF only, no CR).
  - **Control types:** Label -> `Text`, Button -> `Button`, ComboBox -> `ComboBox` with an empty Name (find it by
    tooltip). The text of a Label or a button appears twice: a `Text` with a child `Text` of the same name and
    rectangle, so `shown_texts` lists every label twice. An icon-only button is **not** nameless: its Name is its
    icon's font glyph, a private-use character (Ikonli Material Design icons, e.g. the sidebar toggle U+F035C
    `mdi2m-menu`, "Close this view." U+F05AD); find it by tooltip. Icons on their own are `Text` controls named
    with the glyph.
  - **Hidden is not the same as scrolled away.** A control hidden with `setVisible(false)` is **not in the tree at
    all** ("Disconnect" before connecting, the welcome panel while a view window is open), so absence means not
    shown. A control scrolled out of a scroll pane **stays** in the tree as visible, with its full size and
    IsOffscreen false, so `is_shown` (visible and non-zero size) does not mean "on screen": compare its rectangle
    with the scroll pane's (the nearest ancestor with the Scroll pattern). The sidebar and the content of each view
    window are such panes. On a 1920x1080 screen Health Byte Decoder is half cut off and the nine buttons after it
    and the CONFIGURE..MAINTAIN headings need scrolling; GEN-001 logs them and does not fail them (user's decision,
    2026-12-10). With the sidebar collapsed the headings leave the tree, but the view buttons keep their names.
  - **Port list:** the selection comes from the Value pattern (`value_of`), in full even where the box shows it cut
    off ("Device simulator (127.0.0.1:..."). The open list is a `List` of `ListItem`s directly under the main
    window, not a window of its own; `list_entries` reads the ListItems that appear there after `expand()`.
  - **Invoke** works on JavaFX buttons (sidebar buttons, the sidebar toggle, "Close this view.", the Help menu
    button, a dialog's OK), also on a button scrolled out of view.
  - **Menus** (seen with Help, GEN-003): Invoke on a MenuButton opens its menu; the open menu is a `Menu` of
    `MenuItem`s directly under the main window, next to each window's "System" MenuItem (its title bar menu), which
    is always there; `open_menu` returns the items that appear. Bringing the window to the front closes an open menu,
    so `bring_to_front` comes before opening it. **Invoke on a menu item that opens a dialog does not return while
    the dialog is open** (About: not back after 3 s; JavaFX `showAndWait` likely runs inside the call), so such an item
    is clicked with the mouse (`click_input`, window in front first, nobody using the mouse).
  - **Dialogs** (GEN-003): a dialog with an owner (`initOwner`, e.g. About) is a top-level window owned by the main
    window (Win32 owner), but UIA shows it as a `Window` control **under the main window**, so it is not among
    `process_windows` or the desktop's windows; a dialog without an owner is a top-level window of the process
    (the exit question, workbook GEN-080, not yet seen). `dialogs.find_dialog` looks in both places. Its native
    title bar is a `TitleBar` with a "Close" Button (and "System" MenuBar/MenuItem); the dialog's own content is a
    `Custom` with the labels (each twice), `Hyperlink`s and Buttons. Read everything before pressing its button:
    once it closes, its controls can no longer be read (parents and names fail).
  - **Modal dialogs:** while About is open, Windows disables the main window (`takes_input` false, Win32
    IsWindowEnabled) and a mouse click on it does nothing; the dialog's UIA modal flag is set. **UIA itself does not
    show the block:** the main window's UIA IsEnabled stays true, its interaction state says "running" (0), not
    "blocked by modal window" (3), and **UIA Invoke on a main-window button still works behind the dialog** (the
    sidebar toggle collapsed the sidebar). A test of what a modal dialog blocks must use the mouse and check
    `is_foreground(dialog)` first, so the click cannot land in another program's window.
  - **Slow reads:** while Logging & CSV Export is open, one UIA read of the window takes 2.6 s and grows (4.5 s
    after 12 s), against 0.1 s with any other view, although the view itself shows in about 0.1 s. Likely GUI defect
    (not confirmed; possibly its every-frame refresh, `ScreenRefresh.attach` in `LoggingView.java`). A time limit
    that includes reads of that view must allow for it (GEN-002 uses 15 s for the views that need no device).
    2026-12-14: only until the first Start Log of the session; afterwards reads are fast (see "Logging and CSV
    export").
  - **Version:** the window title is "Aeron INS Connect Suite 2.0.0-M1" and the copy run has `AppInfo.VERSION =
    "2.0.0-M1"`, so `EXPECTED_VERSION` is unchanged.
  - **Labels twice, not always the same rectangle:** a padded label's child `Text` can have a different rectangle
    (card titles), so de-duplicate by the rule "skip a Text whose parent is a Text of the same name" (`labels`). When
    a label's text changes, the parent `Text` has the new name first and the child lags for a moment.
  - **Flat tree:** JavaFX puts labels directly under the main window (the status bar's link text's parent is the
    Window), so there is no status bar or card element to read on its own. One cached UIA call
    (`FindAllBuildCache` with Name, HelpText, rectangle, control type) reads every Text of the window in about
    0.09 s, and in a few seconds even with Logging & CSV Export open (where a pywinauto snapshot took up to 36 s
    for four open views); `connection.StatusBar` and `views.window_texts` / `view_window_titles` use it.
  - **Typing and tabs** (GEN-074): the Value pattern `SetValue` types into a JavaFX TextField; an empty TextField's
    Value reads as its prompt text. A TabItem is selected with `iface_selection_item.Select()`; only the selected
    tab's content is in the tree.
  - **Scrolling** (GEN-074): a JavaFX ScrollPane has the UIA Scroll pattern; `SetScrollPercent(-1, pct)` with
    `CurrentVerticalViewSize` / `CurrentVerticalScrollPercent` brings a control into view (`scroll_into_view`).
  - **LED lights are not in the tree** (JavaFX Circles): `status_lights.light_of` reads the colour of a 24 px strip
    left of the chip's label (window in front, mouse moved away, chip scrolled into view). Colours from
    theme-dark.css / theme-light.css: ok #34D399 / #15803D, caution #FBBF24 / #B45309, failure #F87171 / #DC2626,
    off #475569 / #94A3B8. GEN-074 matched 342 of 342 LEDs.
  - **View window titles:** view windows overlap, so a text of another window can share a title's row (the row rule
    picked Configuration's "Lever arm" for Health Byte Decoder). In tree order a title bar is title, view icon,
    Minimise, Maximise, Close, so `view_window_titles` takes the last non-icon text before each Close button.
  - **Fast status messages:** with the simulator a connect takes 0.3-0.5 s and some progress messages last a few
    ms ("Opening ..." always). UIA change events from JavaFX (ValueValue, 30045) do arrive, but up to 0.5 s late
    and not for every change, so they cannot list the messages either. `StatusBar.watch` does a full read every
    0.25 s and re-reads only the found texts' names in between (a few ms each); a fresh connect then saw 2 to 4 of
    the 5 messages. Tests check the order of the messages seen and log the ones too short to read.
  - **Controls going away mid-read:** a read can fail with COMError RPC_E_DISCONNECTED (-2147417848, "The object
    invoked has disconnected from its clients") when a control leaves the tree during it (a view window closing, a
    panel rebuilt after connecting); GEN-010 crashed on it once in the first full run (2026-12-10), after passing
    alone. `ui_find.retry_if_gone` reads again (3 reads, 0.2 s apart) on that error and on UIA_E_ELEMENTNOTAVAILABLE
    only; `snapshot`, `StatusBar._fetch`, `views._texts_and_buttons`, `close_buttons_shown` and `text_shown` use
    it, and `wait_until` counts such a poll as "not yet". Any other error still stops the test.
  - Not yet checked on Windows: Configuration text-box tooltips read "<label>: <min> to <max> <unit>", and on
    OCT3-NS7700T many labels are internal field names (workbook OCT-019, likely defect).
- **Simulator:** `.\run-simulator.ps1 -Product <product> -Rate <Hz>` in the v2 folder (TCP 127.0.0.1:47001). It
  sends every binary message of the product at one rate, no NMEA, ignores baud and output settings, has no data
  faults, always has a GNSS fix, and does not reset values on factory restore. Measured 2026-12-10: ready (port
  open) 4-5 s after start; it answers at the first baud tried (57600, "1 of 6"); default identity serial = first
  serial prefix + "000001" (19029000001), Part ID "<product>-SIM", hardware version "1.0", software = the newest
  minSw among the descriptor's properties and capabilities, at least 1.0 (SimulatorMain.newestVersionMentioned):
  PLX2-NS10 3.0, PLX3-N 1.1, OCT2 2.5, **OCT3-NS7700T 1.0** (nothing in its descriptor needs more; an earlier note
  here said 1.1, wrongly), OCT3-NS7710-HP 1.1; printed on its first output line, which tests read
  (`reported_identity`) instead of assuming it. The script has no --serial / --sw: `start_simulator(serial=,
  software=)` then runs SimulatorMain itself (machine JAVA_HOME, class path aics-sim/target/classes +
  `%TEMP%\aics-sim.cp`, which the script writes), without changing the v2 folder. Tests start and stop the simulator
  themselves (kill its process tree in `finally`). It serves one TCP client at a time and streams output frames to
  it from the moment it is accepted. Processor checksums: each processor's bootloader starts with a 4096-byte
  factory image (byte i = i * 7 + bootloader id), whose CRC-32/MPEG-2 it reports: IO of PLX2/PLX3-N 3E0006D5; IO,
  NAV, IMU of the OCT products C4A10B04, 63D1A39B, 71A42328 (`firmware_checksums.simulator_checksums`).
- **Product Info checksum** (GEN-022, OCT-002): AICS combines the processor checksums with
  FirmwareChecksums.forProductInfo, switching on the descriptor's `capabilities.firmwareUpdate.params.perProcessorFrom`
  (inclusive): at or after it all processors combined, before it the first processor only, or no row on a
  one-processor product. The descriptor's `identity.productInfoChecksum` is not read by AICS (it agrees for
  OCT3-NS7700T). Versions are compared as decimals of their first two parts (UpdatePlanner.isAtLeast: "1.10" would
  equal "1.1"; no descriptor has such a version). `helpers/firmware_checksums.py` is a Python copy checked against
  FirmwareChecksumsTest. The "Firmware checksum" row appears about 0.6 s after the other rows.
- **Unsupported product** (GEN-017, 2026-12-11): an unknown serial prefix (`--serial 99999000001`) keeps the link
  open: messages "Device detected at 57600 baud", then "Product not supported in this version (serial number
  99999000001).", link text "Connected · unsupported product" and port "Simulator · 57600" in 0.44 s; "Disconnect"
  shown, port list disabled. Every view that needs a connection stays locked with "Connect a supported device first."
  (Session state UNSUPPORTED is not CONNECTED), while Logging & CSV Export enables Start Log (LoggingView treats it
  as connected, as v1.3).
- **Exit question** (GEN-080, 2026-12-11): closing the main window (a posted WM_CLOSE; a synchronous close would
  block, because AICS asks inside the close request with showAndWait) opens an Alert titled "Aeron INS Connect Suite"
  with "Do you want to close application?", OK and Cancel. It is a top-level window of the process with **no owner**
  (Win32 owner 0) and, unlike About, its UIA modal flag is false. UIA Invoke on its OK / Cancel works. After OK java
  ends in about 0.7 s and the simulator serves a new client at once.
- **Saved settings** (AppSettings.java): Java Preferences node com/aeronsystems/aics, on Windows the registry key
  `HKCU\Software\JavaSoft\Prefs\com\aeronsystems\aics`. Java puts "/" before each capital letter in names and
  values: key "sidebarCollapsed" is the value "sidebar/Collapsed" ("true" / "false"), the theme "DARK" is stored as
  "/D/A/R/K"; no "theme" value means light. Other keys: angleUnit, onlineMap, sub-node lastBaud. Each is saved (with
  a flush) the moment it changes. GEN-004 / GEN-006 read the raw value first and put exactly it back at the end.
- **Theme and sidebar** (GEN-004 / GEN-006, 2026-12-11): the icon-only theme button's tooltip names the theme it
  switches to ("Switch to the dark theme." in light); the switch is immediate (no animation) and the window's most
  common colour is the background, #F3F5F8 light / #0B1120 dark. The sidebar toggle animates the width for 160 ms;
  expanded, the view buttons are 267 px wide with an icon Text and a title Text, collapsed 52 px with only the icon
  Text (Names unchanged), and the section headings leave the tree. "External Aiding Simulator" is shown cut off as
  "External Aiding Simul..." (`shows_title` accepts JavaFX's "..." cut and the test lists it). A restart (exit with
  OK, start again) takes about 0.6 s to end java plus 6.7 s to the new window.
- **Angle unit** (GEN-005, 2026-12-11): "deg" / "rad" are ToggleButtons (UIA Button with the Toggle pattern only;
  `iface_toggle.Toggle()` presses them, CurrentToggleState 1 = selected), tooltips "Show angles and angular rates in
  degrees." / "... in radians.". Live values are redrawn on every screen refresh (AnimationTimer), so a unit switch
  shows within 0.1-0.2 s on the same frame: rad = deg x pi/180 held to the shown digits (10.38 deg -> 0.1811 rad).
  Saved as "angle/Unit" ("/R/A/D/I/A/N/S"). A Disconnect closes Cockpit and Velocity too (all device views).
- **Live view values** (GEN-005 / GEN-024): a LiveValue row is caption, value, unit Labels, each a Text listed
  twice in tree order ("ROLL", "ROLL", "10.42", "10.42", "°", "°"); the instrument plates show captions in upper
  case (Cockpit ROLL / PITCH / HEADING, Velocity SPEED), the rows as written (North, East, Down, Vel X ...). A value
  older than 1 s shows "No data" (STALE_AFTER_MS = 1000): at 1 Hz a probe saw ROLL flash "No data" for 0.17 s once
  in 8 s (possible GUI defect at 1 Hz, not confirmed; GEN-005 counts these, GEN-036 is the case for "No data").
  Attitude comes only from NAV_PARA1 (f32 rad at bytes 24 / 28 / 32), shown as "%.2f" of Math.toDegrees; GEN-024
  matched every frame exactly. Raw Data (RawDataView) adds each screen refresh's lines and then `scrollTo(last)`;
  per second the simulator's batch is A2A2, A2A3, A2A4, A2A7, then AAA1, so NAV_PARA1 is the bottom row. In 5 of 9
  runs one NAV_PARA1 line (about the 8th frame after connecting) was first read together with the next one, 1.0-1.15
  s after the Cockpit showed its values; every other line within 0.25 s. Not known whether the screen or only UIA was
  late (a screenshot probe did not catch it). The List's UIA Scroll pattern reports "no scroll" (-1) while a scroll
  bar is shown, and UIA lists rows below the visible area.
- **Live views against Raw Data** (GEN-024..029, 2026-12-14, `view_vs_raw.py`): every value of Cockpit, Heading,
  Velocity, Altitude, Position and Map matched its frame exactly (5 frames per message). Captions: plates upper case
  (HEADING, SPEED, ALTITUDE (ELLIPSOID)), rows as written; card titles upper case (POSITION, GNSS FIX); a status
  item (Fix type "GNSS FIX", Fix "Yes") has no unit Text. Feeds on OCT3-NS7700T, one message each: attitude, NED
  velocity, lat / lon / altEll from NAV_PARA1; Vel X/Y/Z from NAV_PARA2; SPEED = sqrt(vn² + ve²) worked out by AICS;
  Fix type / Fix from GPS_PARA's GNSS status word (bits 11-14 / 10). Heading format caption: AICS reads 0x0064 at
  each connect ("Heading format: 0 to ±180" for 1, "0 to 360" for 2); the simulator stores writes for its whole run
  and serves one client at a time, so a test changes it between AICS connects (`device_link`); its heading output is
  0-360 whatever the setting. Position: the track scale text ("200 m") drops to "5 m" or "20 m" within 0.25 s of
  Recenter. Map: credit "© OpenStreetMap contributors"; the online switch (icon-only ToggleButton, UIA Toggle works,
  tooltip says its state) off shows "Showing saved map only" and saves onlineMap "false" (value "online/Map").
- **Sensor-card views** (GEN-030..033, 2026-12-14): GNSS, ECEF & Quaternion, IMU and Pure Inertial are cards
  (LivePage.cards): in tree order the card title (upper case, twice) then its rows. Captions repeat between cards (X,
  Y, Z; Roll / Pitch), so a value is looked up after its card title. A value without a unit (Q0-Q3, PDOP / HDOP /
  VDOP / GDOP) has an empty unit Label, which is not in `window_texts` (empty names are left out). A product shows
  only what it sends: OCT3-NS7700T GNSS has STATUS Fix type, Satellites ("14"), Fix, Dual antenna fix (no
  Corrections / Jamming / Spoofing), no VDOP / ACCURACY / GNSS VELOCITY (no EXTD_GPS_PARA); PLX3-N has Corrections,
  Jamming ("Not detected"), Spoofing instead of Dual antenna fix, plus EXTD_GPS_PARA's VDOP, ACCURACY and GNSS
  VELOCITY. Fix type text: "GNSS FIX" on OCT3-NS7700T, "GNSS fix" on PLX3-N (descriptor texts). Units on
  OCT3-NS7700T: SENS_PARA sends deg/s, m/s² and mGauss already (shown "°/s", "m/s²", "mG"); PURE_INS attitude in rad
  (shown in degrees). All four views matched every frame exactly.
- **UIA read speed and Raw Data's old lines** (2026-12-14, this test PC): one cached read of the whole main window
  (`window_texts`) took 0.5-0.6 s with IMU + Raw Data tiled and 0.9-1.3 s with GNSS + Raw Data (the same on a
  second try; reading only Text names saved little). At 1 Hz that misses frames: GEN-030 failed with reads 1.5 s
  apart. A read of only the view's content Pane took 0.16-0.18 s and of Raw Data's List 0.02 s, so the watch reads
  only those (`Reader`): reads then came 0.25-0.4 s apart. The rest of the window (sidebar, top bar, status bar)
  costs most of a whole-window read. Raw Data's virtualised List (1000 lines) also exposed lines from 3-10 s before
  a watch, mostly in the first 3 s after Tile, 2-4 per run; EXTD_GPS_PARA has no time stamp, so such lines failed
  GEN-030 until each watch pressed "Clear" first. The simulator stamps frames with the PC clock
  (SimulatedMotion), which the watch uses to skip any older line. After Clear, a line is still sometimes read 1-3.6
  s after the view showed its values (the known late-line observation; the history rule counts it).
- **Raw Data list, Pause and Clear** (GEN-037 / GEN-038, 2026-12-14): UIA lists **every** ListItem of the list in
  order, oldest first (321 in 0.17 s, 1000 in 0.6-1.8 s with one cached FindAll); a read while lines are being added
  can return a line out of place, so a test reads the whole list with Pause pressed. Pause is a ToggleButton
  ("Stop scrolling so a line can be read. New data is still counted."): while pressed the list does not change at
  all and the counter line keeps counting; on release every line received meanwhile is added (RawFeed keeps up to
  2000 pending lines, older ones count as "Lines not shown"). Clear ("Remove all lines from the list.") empties the
  list at once and leaves the counters. The list keeps the newest 1000 lines (MAX_LINES). The first line listed after
  a connect can be the 0x0064 reply ("05 05 05 05 00 09 00 64 01 6C"). The simulator streams every message of the
  descriptor **except DEV_INFO 0xA2A6** (the identity reply), all of one period with the same PC-clock stamp; for
  OCT3-NS7700T that is A2A2, A2A3, A2A4, A2A7, AAA1. The workbook's GEN-037 lists 0xA2A6 too (Read me open point 5).
- **"No data" after connecting and link loss** (GEN-036, 2026-12-14): AICS attaches its telemetry listener only when
  the connect completes (Session.finishConnect), and the simulator starts its stream when it accepts the link, so at
  1 Hz the values show "No data" (unit Label hidden, so not in the tree) from the rebuild (0.3-0.5 s after Connect)
  to the next frame (about 1.1 s after Connect). A view opened before connecting is rebuilt in place; its content
  Pane is found again after the rebuild (a read of only the Buttons and Panes, then the first Pane after "Close this
  view.", takes about 0.06 s, against up to 1.25 s for a whole-window read during the rebuild, which missed the
  "No data" moment). After a rebuild the value can be read before its unit Text appears. Stopping the simulator
  (process killed) shows "Connection lost: Connection reset" and "Disconnected" within 2 s and closes the device views;
  it is a problem message, still shown 6 s later.
- **Logging and CSV export** (GEN-042..051, 2026-12-14): until the first Start Log of an AICS session every UIA call
  with Logging & CSV Export open is slow (finding its content 12-17 s, a read 2-3 s, a status bar read 3 s, an Invoke
  2.4 s, also with no device); from the first Start Log on 0.05-0.15 s, also after Stop and Disconnect. Likely AICS
  performance defect (not confirmed). AICS starts the log at the end of that slow Invoke; the file is
  `<serial>_<dd-MM-yyyy-HH-mm-ss>.log` in `<Documents>\Aeron INS Connect Suite\Logs` (Documents from the registry
  "Shell Folders"\Personal), "_2" for a second log in the same second. AICS's diagnostic log
  (`Documents\Aeron INS Connect Suite\Diagnostics\aics_diagnostic_0.log`, "yyyy-MM-dd HH:mm:ss.SSS LEVEL text") has
  "Logging started: <path>" and "<reason> File: <path>, <n> bytes." (reasons "Logging stopped.", "...: the device was
  disconnected.", "...: the application was closed."), which tests use for the logged time and size. A 5 Hz log holds
  only whole frames, exactly Raw Data's lines. Status bar pill while recording: "REC hh:mm:ss" (lags Elapsed by up to
  1 s). Choose... opens a native "Choose a log file" dialog (Win32 #32770, click with the mouse); a name whose first 5
  characters are a serial prefix gives "<product> (from the file name)", otherwise "The file name does not tell the
  product: choose it." and a ChoiceBox (UIA ComboBox, no tooltip; Expand opens it, its products are MenuItems or
  ListItems under the main window, Invoke picks one). While it is shown the card shows "Choos..." and "Progr..." cut
  off (open point 7). The CSV (`<name>.csv` next to the log, UTF-8, LF, written as `.csv.part` and renamed) matched a
  Python copy of LogToCsv / CsvRow cell for cell (`log_files.expected_csv`); OCT3-NS7700T's Fix / Fix Type / Number
  Of Satellite are always 0 (open point 6); in radians the attitude columns keep %.2f. Conversion runs at about 10
  MB/s; a 10 s log takes under 0.1 s, so "Converting..." / "N %" show only on large logs (GEN-051, 64 MB); the percent
  label is empty for a 0-byte log and after Cancel. Each label of the cards is two Texts; when a label is cut off, its
  inner Text is the cut form ("Progress", "Progr...").
- **Diagnostics** (GEN-040, 2026-12-14): the same StatusPanel as the Health Byte Decoder; with the simulator's
  constant words (insStatus 0x40410481, hwStatus 0x00030000, gpsStatus 0x00050C0E, alignStatus 0x0000007F) every tab of
  all 5 products matched `status_model` label for label. OCT2-NS7300D-01A's OTHER card (healthIMU / IO / NAV, 35
  LEDs) never gets data on a binary link (ascii-only words).
- **Configuration** (GEN-052..063, 2026-12-15): tab buttons are ToggleButtons (UIA Button with the Toggle pattern,
  **no Invoke**: press with `iface_toggle.Toggle()`); Name = full tab name, visible Text = the short name ("Output"),
  HelpText = "<full name>: <group names>"; the selected one is toggled. Each tab reads on its first show ("Reading n
  settings..." then "Read n settings" / "Read 1 setting", 0.35-1.3 s). The action line follows the cards in tree
  order: the message Text (its tooltip is always its whole text, set with it: read the tooltip, the on-screen Text can
  be cut off, e.g. the overload message "... Nothing...") and Reset / Retrieve / Save by tooltip. Marks are icon Texts
  with a tooltip (tick U+F05E0 "Read from the device" / "Saved and confirmed by the device", a cross with the problem
  text), absent when there is none; every setting has one after a read or Reset, so a setting's inputs are found by
  mark order (`control_inputs`), but Save clears all marks first and marks only what it sent or refused. Inputs: text
  boxes are Edits (tooltip "<label>: <min> to <max> <unit>" only with both limits; SetValue types); lists are
  ComboBoxes (Value = shown text; Expand opens ListItems under the main window, SelectionItem Select picks); chips,
  segmented choices and switches are ToggleButtons named by their label; sequence lists have the tooltip "Priority of
  <source>" and entries "–" (en dash), "1".."n". The Output tab is a port sheet: header Texts per port, rows by label,
  data-rate rows under the caption "<GROUP> · HZ" with lists without unit; other settings after "WHOLE DEVICE".
  Maintenance has only the command button (tooltip = descriptor help) and no action line; its question is an Alert
  without owner (title and header = command name, the descriptor's "confirm", Yes / No): click the button with the
  mouse (Invoke blocks), UIA Invoke works on Yes / No. Yes on Restore factory settings: "Sending..." too short to read,
  then "Disconnected" with "Restore factory settings done: the device restarts, connecting again..." 0.34 s after Yes,
  Configuration closed, "Connected" again 4.2 s later. Every value shown matched the simulator's stored payloads on all
  5 products. The simulator stores a write's payload and replies with it (echo), so Save shows "Saved and confirmed";
  where a descriptor gives no default it starts at 0 (PLX2-NS10 measurement sequences, OCT3-NS7710-HP constellation),
  which AICS's rules refuse on Save (`make_valid` writes a valid value first). Labels in messages are the descriptor's
  field labels ("minSog", "port", "X / Y / Z"; workbook OCT-019). Likely AICS defects found: Save rewrites settings
  whose reply has more values than the write layout (GEN-055), and the factory restore question is cut off after "All
  the custom ..." (GEN-063, screenshot).
- **More Configuration facts** (2026-12-15 afternoon, OCT3-NS7700T): an address setting (INS IP, subnet, gateway,
  server IP, MAC) is a row of Edits with the tooltips "<label>, byte <n>" (labels are internal: "ip", "mask", "gw",
  "mac"); an octet over 255 gives "ip value should be between 0 to 255. Nothing was saved."; the INS IP boxes are
  read-only while INS IP type is DHCP (UIA SetValue then fails with COMError 0x80131509: check
  `iface_value.CurrentIsReadOnly` and choose "Static" first). A field without both limits has no tooltip and its
  refusal prints "-" for the missing one ("minSog must be between 0 and - m/s"). 30 of 39 box tooltips (24 different
  texts) and every refusal tried use internal names: a field without "label" gets its name (DescriptorLoader line 367);
  37 such fields on OCT3-NS7700T, 32 on OCT2-NS7300D-01A, none on the others (OCT-019 fails on it; write-up
  `Frame_Work_AICS2/defects/OCT-019_internal_setting_names.md`). Settings with ack "none-readback" (Constellation 0x0170, GNSS
  RTK baud 0x2333): neither the firmware nor the simulator answers the write; AICS waits readbackDelayMs (2000) and
  reads back (PropertyWriter), so Save takes 2.9-3.4 s against 0.5-1.2 s for an echo setting. The binary rates of all
  four ports share 0x0212 (a port number in the payload), the NMEA rates 0x0112, the output types are one setting
  0x0114 with four values: saving one port changes only that port (OCT-014). The transmit guard refuses a write whose
  bytes contain "45851" with the cross "Command refused: it would contain the device maintenance code "45851"" and
  sends nothing (OCT-005). Commands (Clear heading offset 0x0242, Maintenance or Magnetometer tab) show "<name> done";
  afterWrite "restart" adds no hint (open point 12).
- **Tool and calibration windows** (GEN-065..075, 2026-12-15 afternoon; `tool_view.py`): a calibration window (URFR,
  Magnetic Calibration, Harmonisation) ends with an action line (CompactParts.actionLine): a hint Label without
  tooltip, shown only while there is no message, and a message Label whose tooltip is its text, left of the buttons.
  Their questions are Alerts without a title of their own: find them by a text (`question_with`) and click the button
  that opens one with the mouse (`tool_view.click`). Raw Data lists the device's replies too, so what a window wrote
  can be read from the echo frames (URFR: 0x0063). URFR turns: view = view x turn with TURN_X ((1,0,0),(0,0,-1),
  (0,1,0)), TURN_Y ((0,0,1),(0,1,0),(-1,0,0)), TURN_Z ((0,1,0),(-1,0,0),(0,0,1)); Submit asks "Are you sure, you want
  to save orientation?" (header "INS URFR orientation"). The simulator's calibrations (CalibrationBehaviour): Magnetic
  Calibration answers Start with Started at once ("Waiting" never shown), reaches 100 % after 10 s (Complete), Stop
  gives Stopped with 100 % if complete else 0 %, Save after a complete run gives Saved; Harmonisation: Clear -> status 1
  ("Cleared"), an estimate in range -> 3 ("Done - restart to apply"), |roll| > 180 or |pitch| > 90 -> error 6, which
  stays. Harmonisation is disabled on OCT3-NS7700T: GEN-067 runs on PLX3-N with software 1.1. External Aiding
  Simulator: six cards from the aiding file, Start -> "Stop" pressed, inputs disabled, "Sending every 0.5 s"; three equal
  magnetic values -> "Sending, but the device ignores three equal values". Distance Calculator: WGS-84 distance from the
  start point to the shown position; bad input "Latitude: enter a number", "Latitude must be -90 to 90", "Longitude
  must be -180 to 180". WMM Calculator: matched NOAA's WMM2025 test values exactly (model from WMM2025.COF in the
  build); the date picker types dd/MM/yyyy; a date after 2030 asks "Date outside the model" (Yes / No).
- **Recorder** (OCT-006, workbook Read me "Recorder"): simulator on 47002 (`start_simulator(port=47002)`), the Python
  proxy (`recorder.Recorder`) on 47001, so AICS connects to "Device simulator (127.0.0.1:47001)" as usual. The test's
  own direct reads (`stored_payloads`) are short sessions before AICS's, which is the session still open when
  Configuration shows. Over connect, all 22 views, Retrieve of 7 tabs, a Save per tab, Clear heading offset and
  Disconnect AICS sent 172 whole frames (164 reads of 52 ids, 8 writes) and none of the forbidden ids.
  `Session.sent` keeps every byte the client sent; `Session.received` is only a byte count (no reply frames).
- **OCT3-NS7700T facts** (2026-12-15 evening, OCT-021..031): the simulator's factory values: RS232 baud 460800, every
  NMEA rate OFF, RS232 NAV_PARA1 50 Hz, constellation mask 0x5F (QZSS off), CAN output off with termination on, source
  address 0x50, speed PGN 0x18FEF117, Ethernet DHCP / 192.168.1.10 / INS port 9595 / server port 9191 / MAC all 00,
  lever arm boxes "0.000". "Use last known heading / position" is one setting `lk.flags` (0xB0, restart) on the
  Platform tab, its two switches named "Last known heading" / "Last known position"; baud rates are on Output
  (reconnect), and no OCT3 tab has both a restart and a reconnect setting (OCT open point 5). Save messages:
  `cm.save_message` adds ". The port settings changed: disconnect and connect again." for reconnect, else ". Restart
  the device to use the new settings." for restart. Load check (BandwidthCheck): 470000 bit/s on 460800 refused at
  "102 %", 389000 saves, Ethernet has no rule. Duplicate sequence priorities: "Select unique priority of <sequence>.
  Nothing was saved." with one cross per sequence. SBAS alone saves (OCT open point 2). An empty address box: "ip:
  fill every box. Nothing was saved.". WMM: `mag.wmm` 0x0075 is 7 f32 (declination, inclination, total, horizontal,
  north, east, vertical), write-only; the Magnetometer tab never reads it; "Calculate and Save" writes it once with the
  values shown and shows "Sent to the device" (0.49 s). URFR loads `<capabilities.urfr.params.model>.mesh` from the
  application (OCT3-NS7700T.mesh): "Loading the 3D model..." until loaded, "3D model not shown: <error>" on failure,
  then no message. External Aiding Simulator: no connection warning on OCT3 (a port accepts both commands and aiding,
  AidingRules.connectionWarning), six cards sending for 60 s without any error (the device never acknowledges aiding).
  Simulator killed while logging: "Disconnected" with "Connection lost: Connection reset" 0.07 s later, still shown 6 s
  later; the log stops with "Logging stopped: the device was disconnected." exactly as for a Disconnect (GEN-046).
- **Display scale and view window geometry** (GEN-007 / GEN-008): the team PC runs at 125 % (DPI 120): screen px =
  1.25 x JavaFX px (the 248 px sidebar is 310 px). View windows are not UIA elements: `views.layout` sees one
  through its title bar and its content. The work area is right of the sidebar and as high as it ((310, 106) to
  (1920, 964), 1288 x 686.4 JavaFX px). Maximised, the window covers it exactly (Close button 9 px below its top,
  Velocity's content 18 / 19 / 18 px from left / right / bottom); a title double-click (a real mouse double-click)
  toggles the same; a minimised window leaves the tree and the welcome panel stays hidden. Windows menu (icon-only
  MenuButton, tooltip "Windows: arrange, minimise, restore or close the open views."): Tile, Cascade, Minimise all,
  Restore all, Close all, each works with UIA Invoke; Tile and Cascade place windows exactly as ArrangeRules (tile
  gap 8, cascade step 28 = 35 screen px, 60 % size); Restore all puts each back where it was.
- **Separate window** (GEN-009, 2026-12-11): right-click a view's title (mouse) for the context menu "Move to
  separate window" (a MenuItem under the main window; Invoke works). The new Stage "<view> - Aeron INS Connect Suite"
  is owned by the main window (found with `find_dialog`), keeps receiving data, and its "Back to main window"
  (tooltip "Show this view inside the main window again.") works with Invoke. Closing it (WM_CLOSE) closes the
  view. **Likely GUI defect:** Back returns the view larger by the separate window's Windows frame: Raw Data
  938 x 641 -> 956 x 686 px (+18 / +45; the Stage is 1012 x 767 around a 994 x 720 scene), because
  WorkArea.moveBackToMain sizes it from SeparateWindow.size() = Stage width / height, which include the frame,
  while the source says "keeping its size" and the workbook expects the same size. Each round trip adds it again
  (not measured).
- **Repeated connects** (GEN-019, 2026-12-11): 20 cycles with Raw Data open: connect 0.22-0.47 s, disconnect up to
  0.24 s, Raw Data's counter line "Frames <n>   NMEA <n>   Lost bytes <n>   Lines not shown <n>" rising every time;
  the java working set rose from 269 MB to about 410 MB at the first connect, then stayed at 400-442 MB.
- **View windows:** a view opened from the sidebar is a window inside the main window: its title is a Text left of
  three icon-only buttons found by tooltip ("Minimise. Click the view's sidebar icon to restore it.", "Maximise:
  fill the work area.", "Close this view."). The sidebar's heading and a view name sit on the same row as a view
  window's title, so only texts between the sidebar and the Close button count as the title (`title_bar_texts`).
  The welcome panel is in the tree only while no view window is open. Sidebar tooltips are title, description and,
  for a locked view, the reason, on separate lines. A view is locked when its capability
  (`view_catalog.VIEW_CAPABILITY`, from ViewCatalog.java) is missing from the descriptor, disabled, or outside its
  minSw / maxSw; GEN-010 takes the locks from the descriptors, not from a list.
- **Status bar** (StatusBar.java): link text ("Disconnected", "Connecting", "Connected · <product>",
  "Connected · unsupported product"), "Simulator · <baud>" while connected, the search progress bar (tooltip
  "Searching for the device at each baud rate.", only while connecting), the message (hidden 5 s after a non-progress
  message; measured 4.9-5.1 s), the log button (a record icon with a mouse handler: Invoke does not reach it, click
  it), the clock. "Disconnect" (tooltip "Close the connection, or stop a search in progress.") replaces "Connect";
  while searching the button reads "Cancel".
- **Status:** written 2026-12-02 on macOS; **first run on Windows 2026-12-10** (team PC, 1920x1080, AICS 2.0.0-M1
  built with Temurin 21.0.13 and Maven 3.9.16, no serial ports, so the port list held only the simulator).
  - GEN-001 `tests/start_screen_test.py` (start screen before connecting, 17 checks): first run failed one check,
    the port list's first entry, because `list_entries` looked for a popup window (test problem). Fixed; the
    sidebar checks now say "has" and log the buttons and headings that need scrolling (user's decision).
  - GEN-002 `tests/locked_views_test.py` (views locked before connecting, 11 checks, opens and closes all 22 views):
    passed on the first run, but two things passed for the wrong reason (test problems): the title row also counted
    the sidebar's labels, and a time over its limit passed when the last read had started before the deadline
    (Logging & CSV Export: 5.7-6.2 s against 5 s). Fixed: title texts only right of the sidebar; every time is
    compared with its limit (5 s for locked views and closing, 15 s for the three views needing no device).
  - Run after the fixes (2026-12-10 15:21): GEN-001 17/17, GEN-002 11/11; locked views read in 0.2-0.7 s, Logging
    & CSV Export in 5.2 s, closing in 0.5-0.9 s. No check failed because of AICS: every text checked matches the
    source and the workbook.
  - GEN-003 `tests/about_dialog_test.py` (About dialog, 14 checks; written and run on Windows 2026-12-10 after the
    user approved its checks): Help menu with one item, modal dialog (UIA flag; main window disabled; a mouse click
    on the sidebar toggle with the dialog in front does nothing), its texts, link and only button OK, exactly one
    "<product>   v<version>   <hash>" line per product and no "Not loaded:" line, and (beyond the workbook,
    AICS-HLR-QA-004, approved by the user) each version and hash equal to the descriptor file's `descriptorVersion`
    and SHA-256 in the aics-core jar AICS runs from (class path from `%TEMP%\aics-app.cp`, written by run-app.ps1).
    First run 13/14: "only button is OK" failed because the test sorted the buttons after OK had closed the dialog
    (test problem); fixed, and the click check now also requires the dialog to be in front.
  - Run of all three with `tools/run_tests.py` (2026-12-10 15:49-15:51): GEN-001 17/17, GEN-002 11/11, GEN-003
    14/14. GEN-003: menu items 0.5-1.3 s after pressing Help, dialog 0.45 s after the click, gone 0.4-0.9 s after
    OK; all five lines v1.0.0 with hashes matching the build (PLX2-NS10 3ab42ff48df7 ... OCT3-NS7710-HP
    43a4196e620f).
  - Possible GUI defects to raise (not failures): the slow UIA reads while Logging & CSV Export is open (above);
    "Back to main window" returns a view larger by the Windows frame (GEN-009 fails on it, above); "No data" flashing
    between frames at 1 Hz (above);
    the port list (240 px) shows "Device simulator (127.0.0.1:..." cut off; the sidebar shows "External Aiding
    Simul..." cut off.
  - The rebuild of a "not available" window after connecting moved from GEN-002 to GEN-010.
  - **2026-12-10 afternoon: the user said "build, test and develop as many tests as possible" for both sheets, so
    the checks were no longer proposed one by one: each test's checks are in its docstring and report. Seven more
    tests written, run on the real app until they reported honestly, and registered; all pass:**
    - GEN-074 `tests/health_byte_decoder_test.py` (16 checks): product codes and messages, then for each of the 5
      products every tab's chip texts and LED colours against the descriptors (`status_model.py`), bad input. Runs
      1-3 failed on test problems (labels listed twice, a name clash, LEDs scrolled out of view); run 4 passed.
    - GEN-044 `tests/log_without_connection_test.py` (6 checks): the status bar log button (clicked) opens Logging &
      CSV Export (seen after 9.4 s with snapshots); Start Log and Stop Log disabled, "Connect a device first",
      "Not recording". First runs failed on test problems (status bar row, a Maximise icon taken as the title).
    - GEN-011 `tests/connect_test.py` (8 checks per product, 40): all 5 products connect in 0.32-0.50 s at 57600;
      messages seen in order (always "Searching ..." and "<product> detected at 57600 baud"; "Opening ..." never);
      port "Simulator · 57600"; Disconnect, port list disabled; progress bar only while connecting.
    - OCT-001 `tests/oct3_connect_test.py` (10 checks): the GEN-011 checks for OCT3-NS7700T, Product Info MODEL
      and serial 19029000001 (prefix from the descriptor). The 460800 factory baud is hardware only.
    - GEN-016 `tests/simulator_not_running_test.py` (6 checks): "Connection refused: getsockopt" with
      "Disconnected" 0.08 s after Connect (not the ~2 s the workbook expected), no dialog.
    - GEN-012 `tests/disconnect_test.py` (6 checks): with Velocity, Configuration, Health Byte Decoder, Logging
      open, Disconnect shows "Device disconnected." in 0.3 s and closes only Velocity and Configuration.
    - GEN-010 `tests/views_per_product_test.py` (17 checks): Cockpit opened before connecting is rebuilt; for each
      product all 22 views open; locked exactly OCT3-NS7700T Harmonisation, PLX2-NS10 Pure Inertial and
      Harmonisation, others none (as the workbook says), tooltips and windows with the reason.
  - **First full run** (`tools/run_tests.py`, all 10 files, 2026-12-10 16:55-17:05, demo rehearsal; the 25 earlier
    development rows were moved to `AICS2 TEST REPORT/test_results_development_2026-12-10.json`): 9 of 10 passed;
    GEN-010 crashed on RPC_E_DISCONNECTED (above, a test problem). After `retry_if_gone` GEN-010 passed 17/17 alone
    (17:09-17:16, 412 s). The crash was intermittent, so that pass does not show the retry was needed; the
    test's row now carries the traceback if it crashes again. `run_tests.py <file> ...` runs only the named files
    (in TEST_FILES order); a 1-minute demo is `oct3_connect_test.py` (about 43 s). GEN-002 keeps its own title
    helper (`title_bar_texts` in the test), the newer tests use `views.view_window_titles`.
  - **2026-12-11: nine more tests written, run on the real app and registered** (no AICS defect found; workbook
    Automated column and Read me B2 updated, 19 of 119 cases now automated). The first seven passed on their first
    run:
    - OCT-003 `tests/oct3_views_test.py` (9 checks): `check_views` for OCT3-NS7700T plus the workbook's list by name:
      only Harmonisation locked ("harmonisation" disabled in the descriptor, OP-12), Pure Inertial, URFR, Magnetic
      Calibration and External Aiding Simulator available. 77 s.
    - GEN-022 `tests/product_info_test.py` (35 checks): per product, simulator with `--serial <prefix>424242` and
      `--sw <perProcessorFrom>`: MODEL, serial, Part ID "<product>-SIM", software and the exact checksum
      (PLX2-NS10 / PLX3-N 3E0006D5, OCT2 / OCT3-NS7700T B76A8ADE, OCT3-NS7710-HP A89F6A8A). 47 s.
    - OCT-002 `tests/oct3_product_info_test.py` (14 checks): OCT3-NS7700T at 1.1 B76A8ADE (IO+NAV+IMU), at 1.0
      C4A10B04 (IO only); the rule is written in the test, not taken from the descriptor. 24 s.
    - GEN-023 `tests/firmware_version_features_test.py` (7 checks): view version limits from the descriptors (only
      Harmonisation: PLX3-N 1.1, OCT2 2.5, OCT3-NS7710-HP 1.1, as the workbook says), locked with the reason one
      minor version below, available at the limit. 50 s.
    - GEN-017 `tests/unsupported_product_test.py` (10 checks): unsupported product (facts above). 56 s.
    - GEN-019 `tests/repeated_connect_test.py` (5 checks): 20 cycles (facts above). 79 s.
    - GEN-080 `tests/exit_confirmation_test.py` (8 checks): exit question disconnected and connected (Cancel), then
      OK: java ends, a new simulator client gets frames. ~20 s.
    - Helpers changed: `product_views.check_views` split into `check_view` (re-run OCT-003 after: 9/9; GEN-010 uses
      the same code path, not re-run alone since); `in_title_bar` moved to `dialogs.py` (GEN-003 re-run: pass).
    - GEN-004 `tests/theme_persist_test.py` (4 checks): theme tooltip and the window's most common colour at start,
      after the theme button, after a restart (`app_exit.restart_app`) and after switching back; the saved value
      is put back (`preferences.restore`). Passed on its first run, 21 s.
    - GEN-006 `tests/sidebar_collapse_test.py` (6 checks): sidebar expanded, collapsed, still collapsed after a
      restart (saved "true"), expanded again. First run 4/6: "every button shows its title" failed on "External
      Aiding Simul..." (the cut-off title, a test problem: a cut title is shown); second run 6/6, 30 s.
    - GEN-080 now uses `app_exit` (its own copies removed); re-run: pass.
    - `tools/run_tests.py` now gives each test `PYTHONIOENCODING=utf-8`: with the output going to a file, GEN-001
      crashed printing an icon glyph (U+F035C) in the Windows code page (a test problem; re-run: pass).
  - **2026-12-11 (later): five more tests written and run on the real app ("the next 5" in workbook order); four
    pass and are marked Automated (23 of 119), GEN-009 fails on a likely AICS defect:**
    - GEN-005 `tests/angle_unit_test.py` (10 checks): OCT3-NS7700T at 1 Hz, Cockpit + Velocity; "rad" switches the
      angles on the same frame (10.38 deg -> 0.1811 rad, 4 decimals; m/s values unchanged), kept after a reconnect
      and a restart (saved '/R/A/D/I/A/N/S'), back to "deg"; the saved value is put back. Passed on its first run.
    - GEN-007 `tests/view_window_test.py` (9 checks): one window per view (a second sidebar click opens no second),
      minimise (leaves the tree, welcome stays hidden, sidebar click restores), maximise fills the work area and
      the button's tooltip turns to "Restore the earlier size.", restore, title double-click, close. First run
      crashed on a test problem (`client_area_rect` does not exist on UIAWrapper); then 9/9.
    - GEN-008 `tests/windows_menu_test.py` (9 checks): three views; Tile and Cascade against a Python copy of
      ArrangeRules (±2 px), Minimise all, Restore all (each back in place), Close all (welcome back). 9/9 first run.
    - GEN-009 `tests/separate_window_test.py` (7 checks): **fails 6/7 in 2 of 2 runs** on the size after "Back to
      main window" (facts above). The check was not changed; the workbook row stays Automated = No with a note.
    - GEN-024 `tests/cockpit_view_test.py` (3 checks): Cockpit and Raw Data tiled, 5 new NAV_PARA1 lines decoded
      (`binary_frames.py`) against ROLL / PITCH / HEADING. Passed alone, then failed 3 times on one line read about
      1 s after the Cockpit had already shown its values (above); the test now keeps a history of the Cockpit's
      values and counts values shown before the line was read (logged as an observation). Then 3/3.
    - `tools/run_tests.py` re-run of GEN-019 (after `raw_data.py`), GEN-005, GEN-007, GEN-008 (after the List
      content change), GEN-009, GEN-024 (14:36-14:39): all pass except GEN-009 and the old GEN-024.
  - **2026-12-14: five more live views written, run on the real app and registered; all pass and are marked
    Automated (28 of 119).** GEN-024's flow moved into `helpers/view_vs_raw.py` (GEN-024 re-run: pass), and each case
    is now a `Spec`:
    - GEN-025 `tests/heading_view_test.py` (5 checks): HEADING; caption "Heading format: 0 to ±180" for the setting
      read from the simulator before AICS started, then "0 to 360" after writing 2 to the simulator and reconnecting.
    - GEN-026 `tests/velocity_view_test.py` (5 checks): SPEED, North, East, Down (NAV_PARA1), Vel X/Y/Z (NAV_PARA2).
    - GEN-027 `tests/altitude_view_test.py` (3 checks): ALTITUDE (ELLIPSOID).
    - GEN-028 `tests/position_view_test.py` (6 checks): POSITION and GNSS FIX cards; Recenter ("200 m" -> "5 m").
    - GEN-029 `tests/map_view_test.py` (8 checks): the same cards, the OSM credit, the online switch off ("Showing
      saved map only", onlineMap "false", 5 more frames still shown), switched back; onlineMap put back.
    - First runs: all passed, but the log called a constant value (the GNSS fix) "shown 4 s before the line" (a
      test problem: the history only kept the first time a value was shown). Fixed: first and last times are kept;
      a value still on screen at the line's read counts as 0 s. The six together through the runner (11:17-11:19):
      all pass; GEN-026 saw the late Raw Data line once (NAV_PARA1 and NAV_PARA2 read 1.00 s after Velocity moved on).
  - **2026-12-14 (later, a second test PC: the user's Windows PC, set up per SETUP_WINDOWS.md; OCT-001 passed
    there first): GEN-030..033 written, run on the real app and registered; all pass and are marked Automated (32 of
    119).** Branch `tests/gen-030-033-live-views`.
    - GEN-030 `tests/gnss_view_test.py` (10 checks): STATUS (status items from the descriptor), POSITION and
      DILUTION OF PRECISION against 5 GPS_PARA lines on OCT3-NS7700T, the items / cards it lacks absent; then
      `switch_product` to PLX3-N: the same plus VDOP, ACCURACY and GNSS VELOCITY against 5 EXTD_GPS_PARA lines,
      Dual antenna fix absent.
    - GEN-031 `tests/ecef_quaternion_view_test.py` (3 checks): Q0-Q3 (no unit) and ECEF X/Y/Z (m), 4 decimals.
    - GEN-032 `tests/imu_view_test.py` (3 checks): the 16 values of the five cards against SENS_PARA.
    - GEN-033 `tests/pure_inertial_view_test.py` (3 checks): POSITION, VELOCITY, ATTITUDE against PURE_INS.
    - Test problems found and fixed in `view_vs_raw.py` (facts above): old Raw Data lines read late (GEN-031's
      first run failed on one; GEN-030 on old EXTD_GPS_PARA lines): each watch presses "Clear" and skips lines
      stamped before it; whole-window reads 0.5-1.3 s apart on this PC (GEN-030 failed with reads 1.5 s apart):
      `Reader` reads only the view's content and Raw Data's list (0.14-0.42 s apart). GEN-031 / 032 / 033 passed
      before the Reader too.
    - All ten live-view files through the runner after these changes (16:00-16:10): all pass except GEN-029, whose
      Map did not open: AICS threw "UncheckedIOException: Unable to establish loopback connection" (Java's
      HttpClient for map tiles could not open its Unix-domain-socket pipe) because the app was started from the
      agent's sandboxed shell. Run from a Terminal tab (outside the sandbox) GEN-029 passed 8/8 (16:13). **Run
      GEN-029 (anything that opens Map) from a terminal, not from a sandboxed agent shell.** Not an AICS defect.
  - **2026-12-14 (evening, same PC and branch): GEN-035..038 written, run on the real app and registered; all pass
    (each at least twice, the last runs 16:46-16:54 through the runner) and are marked Automated (36 of 119).** No
    AICS defect found.
    - GEN-035 `tests/cross_view_consistency_test.py` (4 checks): Cockpit, Heading, Altitude, Position tiled
      (`open_tiled`); a sample of the four contents counts as one frame when the Cockpit reads the same before and
      after; on 5 frames Cockpit HEADING = Heading HEADING and ALTITUDE (ELLIPSOID) = Altitude (ellipsoid), value and
      unit. 11 samples in 4.3 s, 4 skipped.
    - GEN-036 `tests/no_data_test.py` (6 checks): facts above; "No data" flashes between frames are logged, not
      failed (none seen in these runs).
    - GEN-037 `tests/raw_data_binary_test.py` (8 checks): 5 Hz, Clear, 10 s: format, whole frames, every streamed
      message, nothing else, one line of each message per period (stamps 0.2 s apart), Frames 25 a second ±10 %,
      NMEA / Lost bytes / Lines not shown 0. 255 lines, 51 of each message.
    - GEN-038 `tests/raw_data_controls_test.py` (9 checks): 50 Hz: Clear, then Pause for 3 s (list unchanged,
      Frames rising), release (the lines after the last one shown before the pause, by their stamps, = 250 x the
      pause ±10: 755 against 759), Clear (empty at once, counters kept), full at 1000 lines (oldest dropped, newest
      last), Lines not shown 0, and a setup check that the simulator ran at 50 Hz for at most 60 s (21-27 s).
    - Test problems found and fixed: GEN-038's first run passed but streamed 108 s at 50 Hz (pywinauto snapshots to
      find Pause / Clear with 1000 lines listed: now `button_with_tooltip`); a later run failed "oldest dropped",
      because the paused reads of 1000 lines (0.8-1.8 s each) let the pause end early and the check compared one
      line: the test now clears before pausing, waits out the full 3 s, and checks the oldest line's stamp.
      GEN-036 counted a half-updated read (NAV_PARA2's new Vel X/Y/Z with NAV_PARA1's old values) as a frame: a
      frame now counts once two reads in a row agree.
  - **2026-12-14 (late, same PC and branch): GEN-040, GEN-042, GEN-043, GEN-045..051 written, run on the real app and
    registered; all pass and are marked Automated (46 of 119).** Read me open points 6 and 7 added.
    - GEN-040 `tests/diagnostics_layout_test.py` (20 checks): 5 products, words from Raw Data, every tab = the model.
    - GEN-042 `tests/log_start_stop_test.py` (9), GEN-043 `tests/log_content_test.py` (6), GEN-045
      `tests/log_name_clash_test.py` (9; a warm-up log, then Start / Stop / Start within one second), GEN-046
      `tests/disconnect_while_logging_test.py` (7), GEN-047 `tests/exit_while_logging_test.py` (7; converts in a new
      session).
    - GEN-048 `tests/csv_export_test.py` (6), GEN-049 `tests/csv_angle_unit_test.py` (10), GEN-050
      `tests/csv_unknown_product_test.py` (7; saves a screenshot of the cut-off card), GEN-051
      `tests/csv_bad_input_test.py` (16; empty, random and 64 MB logs in `AICS2 TEST REPORT/Logs/GEN-051`, the big
      ones deleted at the end).
    - Test problems found and fixed: GEN-042 timed the name from before Start Log's slow Invoke (AICS names the log
      at its end); GEN-043's first log ran 9 s (the wait counted the Invoke); GEN-050 read the cut caption "Progr..."
      as the percent (`once` now merges a label with its cut form); GEN-051's Cancel window was tight (the medium
      log's rate included read delays: the large log is now at least 64 MB) and the medium log converted too fast
      to read two percents (that check moved to the large log). AICS findings logged as observations, not fails.
    - The ten through the runner with GEN-074 (its tab reader moved to `status_lights`), 17:56-18:14: all 11 pass.
  - **2026-12-15 (same PC, on main): the ten Simulator Configuration cases GEN-052, 053, 055..061, 063 written, run on
    the real app and registered; nine pass and are marked Automated (55 of 119); GEN-055 fails on a likely AICS
    defect and stays No.** GEN-054 (Both) needs hardware. New helpers `config_model.py` / `config_view.py` (above);
    Read me open points 8-11 added. Each test reads the simulator's stored settings directly before AICS connects and,
    where it matters, again after closing AICS ("nothing written").
    - GEN-052 `tests/config_open_read_test.py` (30 checks, 5 products): tab buttons, "Read <n> settings" on every first
      visit, one tick per setting, every input = the stored value (216 settings). Passed on its first run.
    - GEN-053 `tests/config_reset_retrieve_test.py` (9), GEN-056 `tests/config_limits_test.py` (5; 14 boxes, 53
      Saves), GEN-057 `tests/config_bad_input_test.py` (8), GEN-058 `tests/measurement_sequence_test.py` (10), GEN-059
      `tests/constellation_test.py` (11; OCT3-NS7700T and OCT2's name), GEN-060 `tests/bandwidth_check_test.py` (7;
      1033 / 519 / 262 / 133 % refused, 56 % saves), GEN-061 `tests/rate_options_test.py` (15; 191 lists, about 3 min),
      GEN-063 `tests/factory_restore_test.py` (8; simulator only).
    - GEN-055 `tests/config_save_unchanged_test.py` (15): fails on OCT2-NS7300D-01A and OCT3-NS7710-HP (open point 8:
      sequences rewritten on an unchanged Save); the simulator's empty PLX2-NS10 sequences / OCT3-NS7710-HP
      constellation are made valid first (open point 9).
    - Test problems found and fixed: GEN-056 first skipped the Lever arm (a list field shown as three boxes:
      `number_boxes` now includes list elements); GEN-060 read the cut-off on-screen message (`message` now reads the
      label's tooltip, `shown_message` the screen form). Observations: the cut-off factory restore question (open
      point 10, screenshot) and tab messages (open point 11).
  - **2026-12-15 (afternoon, same PC, on main): the next 20 Simulator cases written, run on the real app and
    registered; 19 pass and are marked Automated (74 of 119); OCT-019 fails on the likely AICS defect it was written
    for (internal names, OCT open point 1) and stays No.** Read me open point 3 marked done, open points 12-14 added.
    - GEN-064 `tests/clear_heading_offset_test.py` (30 checks, 5 products), GEN-065 `tests/urfr_orientation_test.py`
      (8), GEN-066 `tests/mag_calibration_test.py` (9), GEN-067 `tests/harmonisation_test.py` (12; PLX3-N 1.1), GEN-068
      `tests/aiding_start_stop_test.py` (9), GEN-071 `tests/distance_calculator_test.py` (10), GEN-072
      `tests/distance_invalid_input_test.py` (5), GEN-075 `tests/wmm_calculator_test.py` (9; NOAA test values).
    - OCT-005 `tests/oct3_tx_guard_test.py` (7), OCT-006 `tests/oct3_forbidden_commands_test.py` (5; recorder; opens
      Map, so run it from a terminal), OCT-007 `tests/oct3_raw_messages_test.py` (5), OCT-008
      `tests/oct3_gnss_view_test.py` (4), OCT-011 `tests/oct3_diagnostics_test.py` (6), OCT-012
      `tests/oct3_config_layout_test.py` (4), OCT-013 `tests/oct3_output_lists_test.py` (5; 52 lists), OCT-014
      `tests/oct3_rates_per_port_test.py` (4), OCT-017 `tests/oct3_readback_settings_test.py` (5), OCT-018
      `tests/oct3_limits_test.py` (5; the workbook's limits, written in the test), OCT-020
      `tests/oct3_open_limits_test.py` (7).
    - OCT-019 `tests/oct3_setting_names_test.py` (2 checks): fails: 30 of 39 box tooltips (24 different texts) and
      all four messages use internal names. The user chose to keep it failing and report it: the defect write-up is
      `Frame_Work_AICS2/defects/OCT-019_internal_setting_names.md` (one file per AICS defect in `defects/`).
    - Test problems found and fixed: GEN-075 overwrote the question result with a loop variable; GEN-065 found no
      Raw Data list (the `views.content_elements` fix above); OCT-012 failed the Lever arm groups, which are the rows
      of one table (accepted, written in its docstring); OCT-019 typed into read-only INS IP boxes (DHCP: choose
      Static first); OCT-014 built a dict with tuple keys through `dict(**...)`. GEN-056 / GEN-057 now use
      `try_limit` / `setting_edits` from config_view.
  - **Full run of 2026-12-15 (13:46, from a terminal): stopped after 14 of 77 files at 14:17:47, during GEN-017 (not
    stopped by the agent).** 9 passed; 5 failed, none of them new or using a helper changed that day: GEN-002 on the
    Logging & CSV Export read (40.5 s against 15 s; 5.2 s on 2026-12-10), GEN-016 on a nameless window of the process
    already there before Connect, likely a tooltip popup (test fixed to compare with the windows before Connect, not
    re-run), and GEN-010 (Logging window not seen within 15 s on OCT2), OCT-003 ("0 sidebar buttons named Map") and
    GEN-022 ("0 shown Disconnect buttons" right after a connect), all three between 14:14 and 14:16: controls missing
    from AICS's UIA tree in tests that passed before.
  - **Re-run of the five alone (14:31-14:49, from a terminal):** GEN-016 (with its fix), GEN-010, OCT-003 and GEN-022
    pass; GEN-002 fails 3 of 3 on "Logging & CSV Export opens within 15 s" (content read 40.5 / 41.2 / 41.1 s; 6.0 s on
    the team PC on 2026-12-10). On this PC every UIA read with Logging & CSV Export open before the first Start Log is
    about 7x slower than on the team PC (the known likely AICS defect); GEN-010's Logging steps took 39-46 s per product,
    so its 15 s window limit (`views.SLOW_VIEW_OPEN_TIMEOUT`) is borderline here, which is why it failed once in the full
    run. The first re-run stopped by itself at 14:32 like the full run (nothing left running, terminal at its prompt;
    cause not known; the user had typed in the full run's tab). **User's decision: raise the limit.**
    `views.SLOW_VIEW_OPEN_TIMEOUT` is now 60 s (Logging & CSV Export only; GEN-002 gives it that limit, Health Byte
    Decoder and Firmware Update keep 15 s), and a time over `views.SLOW_VIEW_NOTE_AFTER` (15 s) is logged as an
    observation (GEN-002 also names it in the remarks; `product_views.check_views` logs it for GEN-010 / OCT-003).
    Re-run 14:55-15:08: GEN-002 (Logging read 41.6 s, observation), GEN-044 and GEN-010 pass.
  - **2026-12-15 (evening, same PC, on main): the remaining runnable cases written, run on the real app and
    registered (TEST_FILES now 88 files).** The user asked for "the next 20"; only 11 can run here: the other Simulator
    cases are the firmware ones (GEN-076..079, OCT-034..036: they need firmware test packages), the rest need hardware
    or com0com. Seven pass and are marked Automated (81 of 119): OCT-021 `tests/oct3_bandwidth_test.py` (10 checks),
    OCT-022 `tests/oct3_sequences_test.py` (7), OCT-024 `tests/oct3_ethernet_settings_test.py` (10), OCT-025
    `tests/oct3_restart_message_test.py` (7), OCT-028 `tests/oct3_wmm_test.py` (6, behind the recorder), OCT-029
    `tests/oct3_urfr_test.py` (6; screenshot of the 3D model in `AICS2 TEST REPORT/Logs/OCT-029`), OCT-031
    `tests/oct3_aiding_view_test.py` (5; 60 s of sending). OCT-023 `tests/oct3_constellation_test.py` (8) fails on
    OCT open point 2 (SBAS alone saves) and stays No. The simulator parts of the Both cases GEN-018
    `tests/connection_lost_test.py` (8), GEN-054 `tests/config_save_readback_test.py` (10) and OCT-026
    `tests/oct3_can_test.py` (4) pass; they stay No until their hardware part runs (decided here, conservatively:
    the user may want them Yes). GEN-065 and GEN-068 now import `urfr.py` / `aiding_view.py`; both re-run: pass.
    Test problems found and fixed: OCT-025 compared the typed "1.5" with the shown "1.500" (now `cm.text_of`);
    OCT-028 treated `Session.received` as bytes; GEN-065 lost an import in the move. The 13 files (the 11 and GEN-065 /
    GEN-068) through the runner from a terminal, 15:43-15:58: all pass except OCT-023 (open point 2, as alone).
  - **Next, in this order:** run all files from a terminal (the Virtual port cases are done, below); ask
    the user for firmware test packages (GEN-076..079,
    OCT-034..036). Raise with the user / testing lead: open point 15 (GEN-041, OCT3 Dual antenna fix colour), OCT open
    point 2 (SBAS alone, OCT-023) and 5 (OCT-025's
    combined step), the GEN-009 size defect, the GEN-055 sequence rewrite (open point 8), OCT-019's internal names (OCT
    open point 1), the cut-off factory restore question (open point 10), open points 12-14 (restart hint on commands,
    MagCal "Waiting", Harmonisation error 6 and wording), the late Raw Data line (after Clear still 1-3.6 s on this PC),
    the "No data" flash at 1 Hz, open point 5 (0xA2A6 in GEN-037), open points 6 (CSV GNSS fix columns 0 on OCT3) and 7
    (cut-off CSV card texts), 9 (simulator defaults) and 11 (cut-off tab messages), the slow Logging view reads until
    the first log, %.2f radians in the CSV. **Blocked:** the firmware cases GEN-076..079 and OCT-034..036 need firmware
    test packages: building one needs the package password, which must not be used or copied; ask the user for test
    packages. Never press Update or Yes.
  - **com0com installed on the user's PC (2026-12-15, the user said "yes install com0com"):** com0com 3.0.0.0, the
    signed build from the project's SourceForge page (installers signed by "CyberCircuits"), in `C:\Program Files
    (x86)\com0com`; pair CNCA0 = COM10 <-> CNCB0 = COM11 (`setupc install PortName=COM10 PortName=COM11`, as the v1
    Frame_Work). The driver loaded with Memory integrity on (no security setting changed); bytes pass both ways at
    57600; a second open of an open port fails with "Access is denied" (GEN-015); AICS's port list is "Device
    simulator (127.0.0.1:47001)", "COM10", "COM11"; pyserial 3.5 is installed. Steps in SETUP_WINDOWS.md (item 8). The
    Virtual port cases (GEN-013, 014, 015, 039, 041, 069, 073) can now be built here.
  - **2026-12-15 (late evening, same PC, on main; the user said "Build them now"): the 7 Virtual port cases written,
    run on the real app and registered (TEST_FILES now 95 files); six pass and are marked Automated (87 of 119), GEN-041
    fails on a likely descriptor defect and stays No (Read me open point 15).** Each runs AICS on COM10 and the fake
    device (`virtual_device.py`) on COM11; the simulator behind it on 47002 (OCT3-NS7700T).
    - GEN-013 `tests/cancel_search_test.py` (7 checks), GEN-014 `tests/device_not_detected_test.py` (7), GEN-015
      `tests/port_in_use_test.py` (5): silent device; facts under "Virtual port" below.
    - GEN-039 `tests/raw_data_faults_test.py` (10): garbage before each NAV_PARA2, NAV_PARA1 replaced by a good AOATT
      and a bad-checksum AOATT with impossible values (`FaultyStream`); Raw Data lines, NMEA counter, Velocity still
      matching NAV_PARA2, Cockpit shows the good values within 1 s and never the bad ones. Angle unit forced to deg and
      the saved value put back.
    - GEN-041 `tests/diagnostics_leds_test.py`: 5 random word sets (seed printed) and set 1 again through
      `StatusRewriter` at 5 Hz, every tab against the model (`check_tabs`, 336 LED reads); fails on the separate check
      that no chip's two items disagree (OCT3 "Dual antenna fix"; write-up `defects/GEN-041_dual_antenna_fix_colour.md`).
    - GEN-069 `tests/aiding_frames_test.py` (7): each aiding card alone 10 s, then all six; the frames AICS wrote, by
      arrival time, against frames built from aiding_packets.json.
    - GEN-073 `tests/no_fix_question_test.py` (8): fix bits cleared in every frame; Distance Calculator and WMM
      calculator "Use current position" (mouse click): No / Yes, then NAV_PARA1 held back.
    - Test problems found and fixed: GEN-014 hung at "(1 of 6)" with COM11 closed (now a silent device holds it);
      GEN-039 read Cockpit values before their unit Texts and half-updated reads (each value now judged on its own,
      such reads logged); GEN-041 first expected one colour for the timing-dependent chip. GEN-074 re-run after
      `check_tabs` moved: pass.
  - **Virtual port facts** (2026-12-15, com0com COM10 <-> COM11): a write to COM11 blocks (pyserial write timeout)
    while COM10 is closed; COM11's DSR / CD / CTS are set exactly while COM10 is open (`app_open`); with COM11 closed,
    AICS's first identity read on COM10 never returns and the search stays at "(1 of 6)". The search tries the port's
    remembered baud first (registry `last/Baud`, value "/C/O/M10" = "115200" after a connect), then 57600, 115200,
    230400, 921600, 2000000, 460800, one step about 0.7 s, each sending the identity read 0x00A1 twice 0.25 s apart;
    nothing answering gives "Device not detected." after 4.4 s (PROBLEM, still shown 6 s later); Cancel (the Disconnect
    button, named "Cancel" while searching) is checked before each baud: "Connection cancelled." 0.55 s after it; a
    port held by another program gives "Unable to open COM10 (in use by another program or not present)" 0.1 s after
    Connect, no search step. Through the fake device AICS connects in about 1.2 s ("OCT3-NS7700T detected at 115200
    baud", port "COM10 · 115200"). Raw Data: discarded bytes "?? <hex>   [UNKNOWN_BYTES]" (a run up to the next 0x05
    or "$"), a bad checksum "<sentence>   [checksum error]" and not decoded; the NMEA counter counts valid sentences
    only; Lost bytes counts a full receive queue, not garbage; AOATT feeds the same att.roll / pitch / heading as
    NAV_PARA1. Diagnostics: StatusRow.newestIndicator shows a chip's repeat item only when its word is strictly newer
    in ms. Aiding: every packet every 0.5 s (intervals 0.47-0.53 s), exact bytes, also all six at once; nothing after
    Stop. The no-fix question is an owned Alert ("No GNSS fix", Yes / No); the "no position" messages differ: Distance
    "The device sends no position", WMM "The device sends no position.".
  - **Cannot run here:** the Hardware cases (5 generic, 12 OCT: no device on this PC).
