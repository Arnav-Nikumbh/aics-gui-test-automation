"""GEN-069: Aiding packets carry the typed values (virtual port).

Setup: simulator (OCT3-NS7700T) at 1 Hz behind the fake device on COM11 (virtual_device.py), which keeps every byte
AICS sends with its arrival time; AICS v2 connected on COM10; External Aiding Simulator open.
Steps: type VALUES into the six cards (near the limits where it matters: the magnetic axes at +/-100000 nT, the
largest a 16-bit count holds, which v1 cut off; TC-107); then each card alone: Start, SEND_SECONDS, Stop, wait
AFTER_STOP; then all six at once: Start each, SEND_SECONDS, Stop each, wait AFTER_STOP.
Expected (AidingSender: every 0.5 s, scheduleAtFixedRate; AidingPacket.encodeFrame + ValueCodec.encode with the
layouts of descriptors/common/aiding_packets.json; FrameCodec):
  - while a card sends, its packet arrives every 0.5 s +/- TOLERANCE (intervals between arrivals at COM11, which are
    read every 20 ms);
  - every frame is exactly the expected one: header 05 05 05 05, length = the packet's "length" (bytes before the
    check byte), id, payload with the typed values (raw = value / scale, rounded as Java's Math.round for integers;
    i16 magnetic axes most significant byte first, everything else little-endian; f32 as Java's (float)), fields
    without an input sent with their default (std-devs 1.0, speed std-dev 0.1), check byte = XOR of every byte
    before it;
  - a card alone sends only its own packet; with all six at once every packet keeps its rate and its exact bytes
    (v1 sent wrong checksums in parallel, TC-108);
  - after Stop no more aiding packets.
Side effects: none (the simulator ignores aiding).
"""

import math
import struct
import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.aiding_view import SENDING, VIEW, press, read_cards, state, type_values
from Frame_Work_AICS2.helpers.build_files import common
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.views import open_view
from Frame_Work_AICS2.helpers.virtual_device import build_frame, check_byte, frame_id, start_run

PRODUCT = "OCT3-NS7700T"
RATE = 1  # Hz
SEND_SECONDS = 10  # workbook
AFTER_STOP = 1.5  # s: three periods after Stop with no packet
PERIOD = 0.5  # s: AidingSender.SEND_PERIOD_MS
TOLERANCE = 0.05  # s (workbook)
VALUES = {  # title: one text per input (inside the limits, not all equal)
    "MAGNETIC DATA": ["99999", "-100000", "12345"],
    "POSITION DATA": ["-33.8688", "151.2093", "14999.5"],
    "NED VELOCITY": ["-499.5", "250.25", "-0.125"],
    "HEADING DATA": ["359.75"],
    "ALTITUDE DATA": ["-999.5"],
    "SPEED DATA": ["499.9"],
}
FORMATS = {"i16": "h", "u16": "H", "i32": "i", "u32": "I", "f32": "f", "f64": "d", "u8": "B", "i8": "b"}


def java_round(value):
    """Math.round: the nearest integer, halves up."""
    return math.floor(value + 0.5)


def expected_frame(packet, texts):
    """The frame AICS must send for the typed ``texts`` (one per input field, in order)."""
    typed = iter(float(text) for text in texts)
    payload = b""
    for field in packet["fields"]:
        has_input = field.get("min") is not None or field.get("max") is not None
        value = next(typed) if has_input else float(field.get("default", 0))
        code = FORMATS[field["type"]]
        order = ">" if field.get("endian") == "BE" else "<"
        raw = value / float(field.get("scale", 1.0))
        payload += struct.pack(order + code, raw if code in "fd" else java_round(raw))
    return build_frame(int(packet["id"], 16), payload)


def describe_frame(frame):
    return " ".join(f"{byte:02X}" for byte in frame)


def judge(frames, packet, expected, started, stopped):
    """(problems, text) for the frames of one packet sent between ``started`` and ``stopped``."""
    moments = [moment for moment, _ in frames]
    gaps = [later - earlier for earlier, later in zip(moments, moments[1:])]
    wrong = [frame for _, frame in frames if frame != expected]
    bad_check = [frame for _, frame in frames if check_byte(frame[:-1]) != frame[-1]]
    length = struct.unpack(">H", expected[4:6])[0]
    problems = []
    wanted = int((stopped - started) / PERIOD)
    if len(frames) < wanted - 1:
        problems.append(f"{len(frames)} frames in {stopped - started:.1f} s, expected about {wanted}")
    off = [gap for gap in gaps if abs(gap - PERIOD) > TOLERANCE]
    if off:
        problems.append(f"{len(off)} intervals outside {PERIOD} +/- {TOLERANCE} s: "
                        + ", ".join(f"{gap:.3f}" for gap in off[:8]))
    if wrong:
        problems.append(f"{len(wrong)} frames not the expected bytes, e.g. {describe_frame(wrong[0])}")
    if bad_check:
        problems.append(f"{len(bad_check)} frames with a wrong check byte")
    if length != int(packet["length"]):
        problems.append(f"expected frame length field {length}, aiding_packets.json says {packet['length']}")
    text = (f"{len(frames)} frames of 0x{int(packet['id'], 16):04X}; first {moments[0] - started:.2f} s after Start; "
            if frames else f"no frame of 0x{int(packet['id'], 16):04X}; ") + (
        f"intervals {min(gaps):.3f} to {max(gaps):.3f} s (mean {sum(gaps) / len(gaps):.3f}); " if gaps else "") + (
        f"each = {describe_frame(expected)}" if frames and not wrong else f"expected {describe_frame(expected)}")
    return problems, text


def main():
    row = Row(
        "GEN-069",
        "Aiding packets carry the typed values",
        "Each card alone and then all six at once: its packet arrives every 0.5 s (+/- 0.05 s) for 10 s with the typed "
        "values encoded as in aiding_packets.json and a valid check byte; nothing after Stop.",
    )
    run, log, fatal_error, checks = None, [], None, {}
    try:
        try:
            run = start_run(PRODUCT, RATE, None, log)
        except Exception as error:
            run = getattr(error, "run", None)
            raise
        window = run.window
        if open_view(window, VIEW) is None:
            raise RuntimeError(f"{VIEW} did not open")
        packets = {(packet.get("title") or packet["name"]).upper(): packet
                   for packet in common("aiding_packets.json")["packets"] if packet.get("title")}
        titles = list(VALUES)
        missing = [title for title in titles if title not in packets]
        if missing:
            raise RuntimeError(f"no aiding packet titled {missing}")
        aiding_ids = {int(packet["id"], 16) for packet in packets.values()}
        expected = {title: expected_frame(packets[title], VALUES[title]) for title in titles}
        for title in titles:
            type_values(window, titles, title, VALUES[title])
        log.append("Typed: " + "; ".join(f"{title} {', '.join(values)}" for title, values in VALUES.items()) + ".")

        def frames_between(start, end):
            return [(moment, frame) for moment, frame in run.device.app_frames() if start <= moment <= end]

        def phase(name, running_titles):
            started = time.monotonic()
            states = {}
            for title in running_titles:
                cards = press(window, titles, title)
                states[title] = state(cards[title])
            time.sleep(max(0.0, SEND_SECONDS - (time.monotonic() - started)))
            stop_pressed = time.monotonic()
            for title in running_titles:
                press(window, titles, title)
            stopped = time.monotonic()
            time.sleep(AFTER_STOP)
            sent = frames_between(started, time.monotonic())
            log.append(f"{name}: started {', '.join(running_titles)} (states {states}); Stop pressed after "
                       f"{stop_pressed - started:.1f} s.")
            problems = []
            for title in running_titles:
                packet = packets[title]
                own = [(moment, frame) for moment, frame in sent
                       if frame_id(frame) == int(packet["id"], 16) and moment <= stopped + 0.1]
                trouble, text = judge(own, packet, expected[title], started, stop_pressed)
                log.append(f"  {title}: {text}" + (f"; problems: {'; '.join(trouble)}" if trouble else "."))
                problems += [f"{title}: {item}" for item in trouble]
                if states[title][3] != SENDING:
                    problems.append(f"{title}: message \"{states[title][3]}\", expected \"{SENDING}\"")
            wanted_ids = {int(packets[title]["id"], 16) for title in running_titles}
            others = [frame for moment, frame in sent if frame_id(frame) in aiding_ids - wanted_ids]
            late = [frame for moment, frame in sent if frame_id(frame) in aiding_ids and moment > stopped + 0.1]
            not_aiding = sorted({f"0x{frame_id(frame):04X}" for _, frame in sent if frame_id(frame) not in aiding_ids})
            log.append(f"  Other aiding packets: {len(others)}; aiding packets after Stop: {len(late)}; other frames "
                       f"from AICS: {not_aiding or 'none'}.")
            if others:
                problems.append(f"{len(others)} frames of a card not started")
            if late:
                problems.append(f"{len(late)} aiding frames more than 0.1 s after Stop")
            return problems

        for title in titles:
            problems = phase(f"{title} alone", [title])
            checks[f"{title} alone: its packet every {PERIOD} s +/- {TOLERANCE} s for {SEND_SECONDS} s, each frame "
                   "exactly the typed values encoded with a valid check byte; no other aiding packet; none after "
                   "Stop"] = not problems
            if problems:
                log.append("  " + "; ".join(problems))
        problems = phase("All six at once", titles)
        checks[f"all six at once: every packet every {PERIOD} s +/- {TOLERANCE} s for {SEND_SECONDS} s with its exact "
               "frame and a valid check byte; none after Stop"] = not problems
        if problems:
            log.append("  " + "; ".join(problems))
        log.append(f"Fake device: {run.device.dropped_writes} writes dropped.")

        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if not passed:
            row.remarks = "Failed: " + "; ".join(name.split(":")[0] for name, ok in checks.items() if not ok)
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
