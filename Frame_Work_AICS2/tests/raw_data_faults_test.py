"""GEN-039: Raw Data shows NMEA, checksum errors and garbage (virtual port).

Setup: simulator (OCT3-NS7700T) at 1 Hz behind the fake device on COM11 (virtual_device.py); AICS v2 connected on
COM10; angles in degrees (the saved angle unit is put back at the end); Cockpit, Velocity and Raw Data tiled.
The fake device changes each second's batch (the simulator sends NAV_PARA2, SENS_PARA, GPS_PARA, PURE_INS, NAV_PARA1):
  - before each NAV_PARA2 frame it sends 6 to 12 garbage bytes (seeded random, printed; never 0x05 or "$", which
    would start a frame or a sentence: StreamSplitter), in the same write as the frame;
  - in place of each NAV_PARA1 frame (the only binary source of the attitude) it sends a good AOATT sentence with new
    roll / pitch / heading (degrees, 2 decimals, checksum in lower case like the OCT3 firmware), then an AOATT
    sentence with a wrong checksum and values the good ones never take (negative roll, positive pitch, heading over
    200), each ended with CR LF;
  - everything else (replies, the other frames) unchanged.
Steps and expected (RawFeed, StreamSplitter, Session.TelemetryListener, RawDataView):
  1. Raw Data: "Clear", wait LIST_SECONDS, "Pause", read every line, release "Pause". The lines are exactly what the
     fake device sent, in order (a run of it): each frame as its hex, a good sentence as its text without CR / LF, a
     bad one as the text + "   [checksum error]", garbage as "?? <hex>   [UNKNOWN_BYTES]" right before the NAV_PARA2
     frame that followed it; at least MIN_EACH of each of these; no other "??" line, no CR / LF in any line.
     Counter line: "NMEA" rose by the good sentences sent meanwhile (+/- 1, bad ones are not counted), "Lost bytes"
     stays 0 (it counts bytes lost by a full receive queue, not garbage).
  2. Velocity against Raw Data (view_vs_raw.watch): 5 new NAV_PARA2 lines, each right after garbage, decoded: Vel X /
     Y / Z show each frame's values within 1 s.
  3. Cockpit for COCKPIT_SECONDS: ROLL / PITCH / HEADING show every good sentence's values (2 decimals, "°") within
     SHOW_LIMIT of its sending, at least MIN_EACH in a row; never a value of a bad sentence; nothing else but "No data".
Side effects: none on the device (the simulator keeps nothing); the saved angle unit is put back.
"""

import random
import sys
import threading
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.binary_frames import message_definitions
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.live_values import value_and_unit
from Frame_Work_AICS2.helpers.main_window import angle_unit_buttons, press_angle_unit, selected_angle_units
from Frame_Work_AICS2.helpers.preferences import ANGLE_UNIT, read_raw, restore
from Frame_Work_AICS2.helpers.raw_data import (
    RAW_DATA, CounterLine, clear_lines, list_element, list_lines, pause_button, set_paused,
)
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.view_vs_raw import (
    DEGREES, NAV_PARA1, NAV_PARA2, frame_checks, number, open_tiled, watch,
)
from Frame_Work_AICS2.helpers.views import content_elements, element_texts
from Frame_Work_AICS2.helpers.virtual_device import frame_id, nmea_sentence, start_run

PRODUCT = "OCT3-NS7700T"
RATE = 1  # Hz
COCKPIT, VELOCITY = "Cockpit", "Velocity"
LIST_SECONDS = 5.5  # s of lines read from Raw Data (5 batches)
MIN_EACH = 4  # good sentences, bad sentences, garbage runs listed (and good sentences shown in a row by the Cockpit)
COCKPIT_SECONDS = 7  # s
SHOW_LIMIT = 1.0  # s: from the device sending a sentence to the Cockpit showing its values
READ_PAUSE = 0.05  # s
UNKNOWN = "   [UNKNOWN_BYTES]"
CHECKSUM_ERROR = "   [checksum error]"
CAPTIONS = ("ROLL", "PITCH", "HEADING")
MS = "m/s"


def hex_text(data):
    return " ".join(f"{byte:02X}" for byte in data)


class FaultyStream:
    """The fake device's transform (see the module text). ``sent`` keeps, in write order, (time, kind, lines) for
    every write: the Raw Data lines it must give. ``good`` / ``bad``: (time, (roll, pitch, heading) texts)."""

    def __init__(self, seed):
        self.random = random.Random(seed)
        self.count = 0
        self.lock = threading.Lock()
        self.sent, self.good, self.bad = [], [], []

    def garbage(self):
        allowed = [value for value in range(256) if value not in (0x05, ord("$"))]
        return bytes(self.random.choice(allowed) for _ in range(self.random.randint(6, 12)))

    def angles(self):
        k = self.count
        good = (f"{(1234 + 111 * k) % 8900 / 100:.2f}", f"{-((567 + 37 * k) % 4500) / 100:.2f}",
                f"{(2000 + 713 * k) % 17000 / 100:.2f}")
        bad = (f"{-((4321 + 13 * k) % 8900 + 100) / 100:.2f}", f"{((1111 + 7 * k) % 4400 + 100) / 100:.2f}",
               f"{(20000 + 17 * k) % 15000 / 100 + 200:.2f}")
        return good, bad

    def __call__(self, frame):
        now = time.monotonic()
        message = frame_id(frame)
        with self.lock:
            if message == NAV_PARA2:
                junk = self.garbage()
                self.sent.append((now, "garbage+NAV_PARA2", ["?? " + hex_text(junk) + UNKNOWN, hex_text(frame)]))
                return junk + frame
            if message == NAV_PARA1:
                good, bad = self.angles()
                self.count += 1
                body = "$AOATT,{},{},{},1.0000,0.0000,0.0000,0.0000,01"
                good_text = nmea_sentence(body.format(*good))
                bad_text = nmea_sentence(body.format(*bad), wrong=True)
                self.good.append((now, good))
                self.bad.append((now, bad))
                self.sent.append((now, "AOATT", [good_text, bad_text + CHECKSUM_ERROR]))
                return (good_text + "\r\n" + bad_text + "\r\n").encode("ascii")
            self.sent.append((now, "frame", [hex_text(frame)]))
            return frame

    def lines_between(self, start, end):
        with self.lock:
            return [line for moment, _, lines in self.sent if start <= moment <= end for line in lines]

    def all_lines(self):
        with self.lock:
            return [line for _, _, lines in self.sent for line in lines]


def merged(lines):
    """Raw Data lines with consecutive "?? ... [UNKNOWN_BYTES]" lines joined (garbage split across two serial reads
    is listed as two lines)."""
    out = []
    for line in lines:
        if out and line.startswith("?? ") and line.endswith(UNKNOWN) and out[-1].startswith("?? ") \
                and out[-1].endswith(UNKNOWN):
            out[-1] = out[-1][:-len(UNKNOWN)] + " " + line[3:]
        else:
            out.append(line)
    return out


def run_of(listed, expected):
    """The index where ``listed`` occurs as a run in ``expected``, or None."""
    for index in range(len(expected) - len(listed) + 1):
        if expected[index:index + len(listed)] == listed:
            return index
    return None


def raw_data_step(window, stream, log, checks):
    counter = CounterLine(window)
    before = counter.read()
    clear_lines(window)
    cleared = time.monotonic()
    time.sleep(LIST_SECONDS)
    button = pause_button(window)
    set_paused(button, True)
    paused = time.monotonic()
    after = counter.read()
    listed = list_lines(list_element(window))
    set_paused(button, False)
    log.append(f"Raw Data cleared, {LIST_SECONDS} s later paused: {len(listed)} lines listed:\n"
               + "\n".join(f"  {line}" for line in listed))
    joined = merged(listed)
    split = len(listed) - len(joined)
    expected = stream.all_lines()
    start = run_of(joined, expected)
    good = [line for line in joined if line.startswith("$") and not line.endswith(CHECKSUM_ERROR)]
    bad = [line for line in joined if line.startswith("$") and line.endswith(CHECKSUM_ERROR)]
    junk = [index for index, line in enumerate(joined) if line.startswith("?? ")]
    junk_ok = [index for index in junk if joined[index].endswith(UNKNOWN) and index + 1 < len(joined)
               and joined[index + 1].startswith("05 05 05 05 00 ") and joined[index + 1].split()[6:8] == ["A2", "A2"]]
    other_discards = [line for line in joined if line.startswith("?? ") and not line.endswith(UNKNOWN)]
    sent_good = [good_angles for moment, good_angles in stream.good if cleared <= moment <= paused]
    log.append(f"{len(good)} good sentences, {len(bad)} with a wrong checksum, {len(junk)} garbage runs ({split} split "
               f"over two lines) listed; the listed lines are "
               + (f"a run of what the device sent (from its line {start + 1})." if start is not None else
                  "NOT a run of what the device sent.")
               + f" Counter line before Clear {before}, after Pause {after}; the device sent {len(sent_good)} good "
               "sentences in between.")
    if start is None:
        sent_now = stream.lines_between(cleared - 1.5, paused + 0.5)
        log.append("What the device sent around that time:\n" + "\n".join(f"  {line}" for line in sent_now))
    nmea_rise = None if before is None or after is None else after["nmea"] - before["nmea"]
    checks[f"Raw Data lists exactly what the device sent, in order (frames as hex, sentences as text, garbage as "
           f"\"?? <hex>{UNKNOWN}\")"] = start is not None and len(joined) > 0
    checks[f"at least {MIN_EACH} good sentences listed as their text, without CR / LF"] = (
        len(good) >= MIN_EACH and not any("\r" in line or "\n" in line for line in listed))
    checks[f"at least {MIN_EACH} sentences with a wrong checksum listed with \"{CHECKSUM_ERROR}\""] = len(bad) >= MIN_EACH
    checks[f"at least {MIN_EACH} garbage runs listed as \"?? <hex>{UNKNOWN}\", each right before the NAV_PARA2 frame "
           "that followed it; no other \"??\" line"] = (
        len(junk) >= MIN_EACH and junk_ok == junk and not other_discards)
    checks["the counter line's NMEA rose by the good sentences sent (+/- 1) and Lost bytes is 0"] = (
        nmea_rise is not None and abs(nmea_rise - len(sent_good)) <= 1 and after["lost"] == 0)


def cockpit_step(window, stream, log, checks):
    element = content_elements(window)[COCKPIT]
    started = time.monotonic()
    seen = {}  # {(roll, pitch, heading): first read with "°" after each}
    values_seen = {}  # {(roll, pitch, heading): first read}, whatever followed them
    unit_late = 0  # reads with a value but not yet its unit Text (a label's child Text lags when it changes)
    reads = 0
    while time.monotonic() - started < COCKPIT_SECONDS:
        names = element_texts(element)
        shown = tuple(value_and_unit(names, caption) for caption in CAPTIONS)
        reads += 1
        if all(value is not None for value, _ in shown):
            values = tuple(value for value, _ in shown)
            values_seen.setdefault(values, time.monotonic())
            if all(unit == DEGREES for _, unit in shown):
                seen.setdefault(values, time.monotonic())
            elif "No data" not in values:
                unit_late += 1
        time.sleep(READ_PAUSE)
    ended = time.monotonic()
    good = {angles: moment for moment, angles in stream.good}
    bad = {angles for _, angles in stream.bad}
    bad_parts = [set(angles[index] for angles in bad) for index in range(3)]
    sent = [(moment, angles) for moment, angles in stream.good if started <= moment <= ended - SHOW_LIMIT]
    delays = [(angles, seen[angles] - moment if angles in seen else None) for moment, angles in sent]
    streak = best = 0
    for _, delay in delays:
        streak = streak + 1 if delay is not None and delay <= SHOW_LIMIT else 0
        best = max(best, streak)
    good_parts = [set(angles[index] for angles in good) for index in range(3)]
    shown_bad = [key for key in values_seen if any(key[index] in bad_parts[index] for index in range(3))]
    # A read during a screen refresh can hold one value of the sentence before and the others of the next (the
    # labels are set one after another): each value is judged on its own
    others = [key for key in values_seen if key not in shown_bad and "No data" not in key
              and not all(key[index] in good_parts[index] for index in range(3))]
    mixed = [key for key in values_seen if key not in good and key not in shown_bad and key not in others
             and "No data" not in key]
    log.append(f"Cockpit read {reads} times in {ended - started:.1f} s; good sentences sent meanwhile and when the "
               "Cockpit first showed their values with \"°\": " + "; ".join(
                   f"{'/'.join(angles)} " + (f"+{delay:.2f} s" if delay is not None else "not shown")
                   for angles, delay in delays)
               + f". Values of bad sentences shown: {shown_bad or 'none'}; other values: {others or 'none'}."
               + (f" Observation: {unit_late} read(s) found the values before their unit Text (the label's child Text "
                  "lags a change); judged by the values." if unit_late else "")
               + (f" Observation: {len(mixed)} read(s) mixed values of two good sentences {mixed} (read during a "
                  "screen refresh)." if mixed else ""))
    checks[f"the Cockpit shows each good sentence's ROLL / PITCH / HEADING (\"{DEGREES}\", 2 decimals) within "
           f"{SHOW_LIMIT:g} s of its sending, at least {MIN_EACH} in a row"] = (
        best >= MIN_EACH and all(delay is not None and delay <= SHOW_LIMIT for _, delay in delays))
    checks["the Cockpit never shows a value of a sentence with a wrong checksum, nor any other value"] = (
        not shown_bad and not others)


def main():
    row = Row(
        "GEN-039",
        "Raw Data shows NMEA, checksum errors and garbage",
        "NMEA sentences are listed as text without line endings; the bad one ends with \"   [checksum error]\"; "
        "garbage is listed as \"?? <hex>   [UNKNOWN_BYTES]\"; the frames after it are still decoded and shown in the "
        "views (Velocity); the Cockpit shows the good sentences' angles, never the bad ones'.",
    )
    run, log, fatal_error, checks = None, [], None, {}
    saved = read_raw(ANGLE_UNIT)
    seed = random.randrange(1 << 30)
    stream = FaultyStream(seed)
    log.append(f"Seed of the garbage bytes: {seed}.")
    try:
        try:
            run = start_run(PRODUCT, RATE, stream, log)
        except Exception as error:
            run = getattr(error, "run", None)
            raise
        window = run.window
        buttons = angle_unit_buttons(window)
        if selected_angle_units(buttons) != ["deg"]:
            press_angle_unit(window, buttons, "deg")
            log.append(f"\"rad\" was selected (saved {saved!r}); pressed \"deg\".")
        tiled = open_tiled(window, [COCKPIT, VELOCITY, RAW_DATA], log)
        checks[f"Setup: {COCKPIT}, {VELOCITY} and {RAW_DATA} tiled, angles in degrees"] = (
            tiled and selected_angle_units(buttons) == ["deg"])

        raw_data_step(window, stream, log, checks)
        definitions = message_definitions(PRODUCT)
        fields = [number("Vel X", NAV_PARA2, "nav.vx", MS, 2), number("Vel Y", NAV_PARA2, "nav.vy", MS, 2),
                  number("Vel Z", NAV_PARA2, "nav.vz", MS, 2)]
        results = watch(window, VELOCITY, fields, definitions, log)
        frame_checks(VELOCITY, fields, definitions, results, log, checks)
        cockpit_step(window, stream, log, checks)
        log.append(f"Fake device: {run.device.forwarded} frames from the simulator, {run.device.dropped_writes} writes "
                   "dropped.")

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
            if run is not None:
                run.close()
            if read_raw(ANGLE_UNIT) != saved and not restore(ANGLE_UNIT, saved):
                row.status = "FAIL"
                row.remarks = (row.remarks + "; " if row.remarks else "") + "Saved angle unit not put back."
        finally:
            write_rows({row.test_case_id: row}, fatal_error)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
