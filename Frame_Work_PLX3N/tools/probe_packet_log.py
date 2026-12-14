r"""Probe (not a test, not in TEST_FILES): log ONE binary packet on RS232, export the CSV and dump what both hold.

    python Frame_Work_PLX3N\tools\probe_packet_log.py NAV_PARA2 [seconds]      (seconds: default 30)

One GUI connects to the RS232 port, saves Binary with only the given packet at 5 Hz (every other RS232 packet OFF;
the values before the change are in the output; nothing is restored), File > Start Log, logs for ``seconds``,
File > Stop Log, File > Export Log To CSV. The dump answers what the log test of that packet needs to know:
  - does the CSV export work when NAV_PARA1 was never on (the known GUI defect stops the CSV once NAV_PARA1 is off),
  - how many .log frames and CSV rows there are, how far apart the rows are,
  - which CSV column carries which frame value: per column its first / last value, how many rows are not 0 and how many
    different values there are, next to the decoded first and last frames of the .log.
The dump is printed and written to HW TEST REPORT/Logs/probe_<packet>.txt; the .log and .csv stay in the project root.
"""

import sys
from collections import Counter
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers import binary_log, log_csv, nav_para1, nav_para2, packet_frames, packet_log
from Frame_Work_PLX3N.helpers.scenario_runner import ensure_ports_selected, resolve_ports


DEFAULT_SECONDS = 30
DECODERS = {
    "NAV_PARA1": nav_para1.decode,
    "NAV_PARA2": nav_para2.decode,
    "SENS_PARA": packet_frames.decode_sens_para,
    "GPS_PARA": packet_frames.decode_gps_para,
    "PURE_INS": packet_frames.decode_pure_ins,
    "EXT_GPS_PARA": packet_frames.decode_ext_gps_para,
}
SHOWN_FRAMES = 2  # decoded frames listed from the start of the .log (and the last one)


def decoded(frame, packet):
    return ", ".join(f"{key} {value}" for key, value in DECODERS[packet](frame.data).items())


def dump(session, files, packet, log):
    """The text of the probe: setup log, the .log, the decoded frames, the CSV column by column."""
    lines = list(log)
    ran = session.stopped - session.started
    counts = Counter(frame.name for frame in files.frames)
    bad_crc = [number for number, frame in enumerate(files.frames, start=1) if not frame.crc_ok]
    lines.append(
        f"\n.log {session.log_path}: {session.log_size} bytes; frames {dict(counts)}; bad CRC {bad_crc[:5] or 'none'}; "
        f"{files.skipped} bytes skipped, {files.extra} bytes left over. Logged {ran:.2f} s: expected "
        f"{packet_log.RATE_HZ * ran:.1f} {packet} frames."
    )
    own = [frame for frame in files.data if frame.name == packet]
    for number in list(range(min(SHOWN_FRAMES, len(own)))) + ([len(own) - 1] if len(own) > SHOWN_FRAMES else []):
        lines.append(f"{packet} frame {number + 1} of {len(own)}: {decoded(own[number], packet)}")

    table = files.table
    if table is None:
        lines.append(f"\nNo CSV: {files.read_error or session.export_error or 'none was exported'}.")
        return "\n".join(lines)
    rows = table.rows
    lines.append(
        f"\nCSV {session.csv_path}: {len(rows)} rows x {len(table.header)} columns "
        f"(expected {packet_log.RATE_HZ * ran:.1f} rows for {ran:.2f} s at {packet_log.RATE_HZ} Hz)."
    )
    try:
        smallest, largest, bad = nav_para1.period_problems(nav_para1.timeline(table), 1 / packet_log.RATE_HZ, 0.01)
        lines.append(f"Time step between rows (INS Time + Micro seconds): smallest {smallest}, largest {largest}; off 0.2 s: {len(bad)}")
    except (ValueError, IndexError) as error:
        lines.append(f"Time steps could not be read: {type(error).__name__}: {error}")
    lines.append(f"Columns of {packet} as nav_para1.PACKET_COLUMNS lists them: {nav_para1.PACKET_COLUMNS.get(packet)}")
    lines.append("index: column | first value | last value | rows not 0 | different values")
    for index, name in enumerate(table.header):
        values = [row[index] for row in rows if index < len(row)]
        if not values:
            lines.append(f"{index:3}: {name!r} | no values")
            continue
        nonzero = sum(1 for value in values if not nav_para1.is_zero(value))
        lines.append(f"{index:3}: {name!r} | {values[0]} | {values[-1]} | {nonzero}/{len(values)} | {len(set(values))}")
    return "\n".join(lines)


def main(argv):
    if len(argv) < 2 or argv[1] not in binary_log.PACKETS:
        print(f"Usage: python Frame_Work_PLX3N\\tools\\probe_packet_log.py <{'|'.join(binary_log.PACKETS)}> [seconds]")
        return 2
    packet = argv[1]
    seconds = int(argv[2]) if len(argv) > 2 else DEFAULT_SECONDS
    if not ensure_ports_selected():
        return 1
    port, problem = resolve_ports()["RS232"]
    if problem is not None:
        print(f"[FAIL] {problem}", flush=True)
        return 1

    packet_log.SLOT_SECONDS = seconds  # one slot: run_log logs SLOT_SECONDS x len(schedule)
    schedule = [{packet}]
    session, log, text = packet_log.Session(port), [], ""
    try:
        packet_log.setup(session, schedule, log)
        packet_log.run_log(session, schedule, log)
        text = dump(session, packet_log.read_files(session), packet, log)
    except Exception as error:
        text = "\n".join(log + [f"PROBE FAILED: {packet_log.reason(error)}"])
    finally:
        if session.app is not None:
            try:
                session.app.kill()
            except Exception:
                pass
    print(text)
    out = log_csv.ARCHIVE_DIR / f"probe_{packet}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"\n[INFO] Dump written to {out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
