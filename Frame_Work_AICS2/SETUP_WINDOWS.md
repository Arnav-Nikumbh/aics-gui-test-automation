# Running the AICS v2 GUI tests on a Windows PC

These tests drive AICS v2 (Aeron INS Connect Suite 2.0.0-M1) through Windows UI Automation (pywinauto), so they only
run on Windows. Tests ready so far:

| Test | File | What it checks |
|---|---|---|
| GEN-001 | `tests\start_screen_test.py` | The start screen before connecting |
| GEN-002 | `tests\locked_views_test.py` | Views locked before connecting; opens and closes all 22 views |

Neither test needs a device or the simulator.

## 1. One-time setup

If the PC is already used to build or run AICS v2, steps 1 to 4 are probably done.

1. **Get the AICS v2 source code** (from SVN, or a copy of the folder). Use version 2.0.0-M1: the tests' expected
   texts were read from that version. If your copy is newer, tell the test author its version, because some texts
   may have changed. Put it in a short folder such as `C:\AICS2`: under a long path (e.g. in AppData) some files
   go over Windows' 260-character limit and the copy or unzip fails. Take the repository root, not only `java`:
   the build reads `descriptors` and `assets` from the folder above `java`, and without them it silently reuses
   the copies already in `target\classes`, which may be old.
2. **Install Temurin 21** (Eclipse Adoptium JDK 21) and set `JAVA_HOME` as a **system** environment variable, not a
   user one. `run-app.ps1` reads the system variable.
3. **Install Maven 3.9.16 at exactly `C:\Tools\apache-maven-3.9.16`**. This path is written into `run-app.ps1`, which
   runs Maven every time it starts AICS.
4. **Build AICS once.** In PowerShell, in the AICS folder (the one with `run-app.ps1`):

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\run-app.ps1 -Build -SkipTests
   ```

   The first build downloads libraries, so it needs internet. When the build finishes, AICS starts: check that its
   window opens, then close it.
5. **Install Python 3** from python.org (tick "Add to PATH" in the installer), then the two packages the tests use:

   ```powershell
   python -m pip install pywinauto pillow
   ```

   If this PC already ran the v1 tests, both are probably installed.
6. **Copy the test folders.** Put `Frame_Work_AICS2` and `AICS2 TEST REPORT` side by side in one folder, normally
   `GUI TEST AUTOMATION`. If that folder already holds the v1 tests, nothing there is overwritten: both folders are
   new.
7. **Tell the tests where AICS is.** In `Frame_Work_AICS2\helpers\app_config.py`, set `AICS2_ROOT` to the folder that
   contains `run-app.ps1`:

   ```python
   AICS2_ROOT = r"C:\path\to\the\AICS folder"
   ```
8. **Only for the Virtual port cases (GEN-013, 014, 015, 039, 041, 069, 073): install com0com** and make the port
   pair COM10 <-> COM11 (as the v1 tests: AICS on COM10, the Python fake device on COM11). The tests also need
   `pyserial` (`python -m pip install pyserial`).
   1. Download `com0com-3.0.0.0-i386-and-x64-signed.zip` from the com0com project on SourceForge
      (https://sourceforge.net/projects/com0com/files/com0com/3.0.0.0/) and unzip it. Its installers are signed by
      "CyberCircuits".
   2. Run `Setup_com0com_v3.0.0.0_W7_x64_signed.exe` as administrator (a silent install, `/S`, makes no port pair).
   3. In an administrator PowerShell, in `C:\Program Files (x86)\com0com`:

      ```powershell
      .\setupc.exe install PortName=COM10 PortName=COM11
      ```

      If it says COM10 or COM11 is "already logged as in use" in the COM port database, it carries on and uses them
      anyway. Check with `.\setupc.exe list` (CNCA0 PortName=COM10, CNCB0 PortName=COM11); Device Manager shows
      "com0com - serial port emulator CNCA0 (COM10)" and "... CNCB0 (COM11)" without a warning sign, and AICS's port
      list shows COM10 and COM11 after the simulator. On the user's PC (Windows 11, Memory integrity on) the driver
      loaded without changing any security setting (2026-12-15).

## 2. Each run

1. Close AICS if it is open. Also end any `java.exe` left over in Task Manager: the tests refuse to start if AICS is
   already open.
2. Keep the screen on and unlocked, and don't touch the mouse or keyboard while the tests run. They click inside the
   AICS window, and a window in front of it would get the clicks instead. Over Remote Desktop, keep the remote window
   open and not minimised: Windows stops drawing a minimised session and the clicks fail.
3. Run all the tests from the folder that holds `Frame_Work_AICS2`:

   ```powershell
   cd "C:\...\GUI TEST AUTOMATION"
   python Frame_Work_AICS2\tools\run_tests.py
   ```

   To run one test only, use for example `python Frame_Work_AICS2\tests\locked_views_test.py`.

What you will see: AICS starts, GEN-001 reads the start screen and AICS is closed; AICS starts again for GEN-002,
which opens and closes all 22 views one after another (windows flash on screen), and AICS is closed again. Each test
prints PASS or FAIL. Most of the time goes on starting AICS twice.

## 3. What to send back

Zip the whole `AICS2 TEST REPORT` folder and send it to the test author. It holds:

- `test_results.json`: every check, and a log of the texts, buttons and tooltips the tests saw;
- `Logs\run-app_*.txt`: what `run-app.ps1` and AICS printed while starting.

To look at the results first, double-click `AICS2 TEST REPORT\Open_Report.bat`: it opens the report in the browser
(port 8767).

## What to expect

The first run will probably fail some checks. That is expected: the tests were written without access to Windows, and
their logs show the real control names so the tests can be corrected. It does not mean the PC is set up wrong.

A setup problem shows as the result "AICS v2 did not start." with one of these reasons:

| Reason in the report | Fix |
|---|---|
| `AICS2_ROOT is not set` | Setup step 7 |
| `The application is not built yet` | Setup step 4 |
| A Maven or Java error from `run-app.ps1` | Check the paths in setup steps 2 and 3 |
| `already open` | Close AICS, or end `java.exe` in Task Manager |
