"""Raw logs and their CSV files, as AICS v2 writes them (LogRecorder, LogFileName, RawLogWriter, LogToCsv, CsvRow).

- A log is every byte received from the device after Start Log, unchanged, in
  <Documents>\\Aeron INS Connect Suite\\Logs\\<serial>_<dd-MM-yyyy-HH-mm-ss>.log (AppFolders: the Documents folder is
  read from the registry, "Shell Folders" \\ Personal). A second log started in the same second gets "_2".
- Export Log To CSV writes <same name>.csv next to the log (UTF-8, comma separated, LF line ends; "<name>.csv.part"
  while it runs): the header from csv_export.json, then one row per message of the "trigger" type (the most frequent
  type among the first 200 messages, the first in the list on a tie). A row holds the latest value of every quantity
  received so far (0 if never), in the column's Java format (String.format with Locale.ROOT: HALF_UP rounding of the
  exact double), angles in degrees or, if chosen in the top bar, radians.
- ``expected_csv`` is a Python copy of that conversion for binary logs, used to check AICS's CSV line by line.
"""

import math
import re
import struct
import winreg
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from Frame_Work_AICS2.helpers.binary_frames import HEADER, decode, frame_problems, message_definitions
from Frame_Work_AICS2.helpers.build_files import common

APPLICATION_FOLDER = "Aeron INS Connect Suite"
LOG_NAME = re.compile(r"^(?P<serial>\d+)_(?P<time>\d{2}-\d{2}-\d{4}-\d{2}-\d{2}-\d{2})(?P<number>_\d+)?\.log$")
TIME_FORMAT = "%d-%m-%Y-%H-%M-%S"  # LogFileName.TIME_FORMAT
MIN_FRAME_LENGTH, MAX_FRAME_LENGTH = 8, 1023  # FrameCodec: the length field's limits
DIAGNOSTIC_LOG = "aics_diagnostic_0.log"  # DiagnosticLog.FILE_PATTERN, newest file
ANGLE_PLACEHOLDER = "{angle}"


REPORT_LOGS = Path(__file__).resolve().parents[2] / "AICS2 TEST REPORT" / "Logs"  # git-ignored


def test_folder(case):
    """AICS2 TEST REPORT\\Logs\\<case>: where a test puts the log files it makes (copies, empty and random files)."""
    folder = REPORT_LOGS / case
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def remove_outputs(log):
    """Delete a test-made log's CSV and unfinished CSV from an earlier run (never a recorded log's)."""
    for path in (csv_of(log), Path(str(csv_of(log)) + ".part")):
        if path.exists():
            path.unlink()


def documents_folder():
    """The user's Documents folder as AICS finds it (AppFolders.documentsFolder)."""
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders")
        value, _ = winreg.QueryValueEx(key, "Personal")
        if value and Path(value).is_dir():
            return Path(value)
    except OSError:
        pass
    return Path.home() / "Documents"


def logs_folder():
    return documents_folder() / APPLICATION_FOLDER / "Logs"


def diagnostic_log():
    return documents_folder() / APPLICATION_FOLDER / "Diagnostics" / DIAGNOSTIC_LOG


DIAGNOSTIC_LINE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}) (\w+) (.*)$")


def diagnostic_entries():
    """[(local time, level, text)] of AICS's diagnostic log (DiagnosticLog: "yyyy-MM-dd HH:mm:ss.SSS LEVEL text"),
    oldest first; lines that do not start with a time (a wrapped message) are left out."""
    path = diagnostic_log()
    if not path.exists():
        return []
    entries = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = DIAGNOSTIC_LINE.match(line)
        if match:
            entries.append((datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S.%f"), match.group(2), match.group(3)))
    return entries


def connect_record(port, since):
    """(status, message) of the last "Connect on <port>: <STATUS> - <message>" line Session.finishConnect wrote to
    the diagnostic log at or after ``since`` (a datetime; whole milliseconds), or None."""
    prefix = f"Connect on {port}: "
    found = None
    for moment, _, text in diagnostic_entries():
        if moment >= since.replace(microsecond=since.microsecond // 1000 * 1000) and text.startswith(prefix):
            status, _, message = text[len(prefix):].partition(" - ")
            found = (status, message)
    return found


def logging_record(log):
    """What LogRecorder wrote to the diagnostic log about the log file ``log``: {"started": time of "Logging started:
    <path>", "stopped": time of "<reason> File: <path>, <n> bytes.", "reason", "bytes"}; keys missing if not found."""
    record = {}
    for moment, _, text in diagnostic_entries():
        if text == f"Logging started: {log}":
            record["started"] = moment
        elif text.endswith(" bytes.") and f" File: {log}, " in text:
            reason, rest = text.split(f" File: {log}, ", 1)
            record.update(stopped=moment, reason=reason, bytes=int(rest[:-len(" bytes.")]))
    return record


def log_name(serial, moment):
    """LogFileName.of: "<serial>_<dd-MM-yyyy-HH-mm-ss>.log"."""
    return f"{serial}_{moment.strftime(TIME_FORMAT)}.log"


def csv_of(log):
    """LogToCsv.csvFileOf: the same name with ".csv", next to the log."""
    return log.with_suffix(".csv")


def split_frames(data):
    """(frames, discarded bytes, bytes left at the end) of a byte stream, as StreamSplitter finds binary frames:
    05 05 05 05, a length field of 8 to 1023, the right check byte; otherwise one byte is skipped and the search goes
    on. NMEA text is not looked for (logs of the simulator hold none)."""
    frames, discarded, start = [], 0, 0
    while True:
        index = data.find(HEADER, start)
        if index < 0:
            discarded += len(data) - start
            return frames, discarded, 0
        discarded += index - start
        if len(data) - index < 6:
            return frames, discarded, len(data) - index
        length = struct.unpack(">H", data[index + 4:index + 6])[0]
        if not MIN_FRAME_LENGTH <= length <= MAX_FRAME_LENGTH:
            discarded, start = discarded + 1, index + 1
            continue
        if len(data) - index < length + 1:
            return frames, discarded, len(data) - index
        frame = data[index:index + length + 1]
        if frame_problems(frame):
            discarded, start = discarded + 1, index + 1
            continue
        frames.append(frame)
        start = index + length + 1


def nmea_like(data):
    """Pieces of ``data`` that StreamSplitter would take as an NMEA sentence with a right checksum: "$", printable
    characters, "*", two hexadecimal digits, CR or LF (used to make sure a random file holds none)."""
    found = []
    for match in re.finditer(rb"\$([\x20-\x23\x25-\x7e]{1,250})\*([0-9A-Fa-f]{2})[\r\n]", data):
        check = 0
        for byte in match.group(1):
            check ^= byte
        if check == int(match.group(2), 16):
            found.append(match.group(0))
    return found


def csv_columns(product):
    """The columns of the product's CSV (CsvLayout.columnsFor): [(key, column definition)] in order."""
    layout = common("csv_export.json")
    columns = []
    for entry in layout["layouts"][product]:
        keys = layout["groups"][entry[1:]] if entry.startswith("@") else [entry]
        columns += [(key, layout["columns"][key]) for key in keys]
    return columns


def csv_header(product, radians):
    angle = "radians" if radians else "degree"
    return ",".join(column["header"].replace(ANGLE_PLACEHOLDER, angle) for _, column in csv_columns(product))


def java_number(format_text, value):
    """String.format(Locale.ROOT, "%.<n>f", value): the exact double rounded HALF_UP to n decimals."""
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "Infinity" if value > 0 else "-Infinity"
    decimals = int(re.fullmatch(r"%\.(\d+)f", format_text).group(1))
    rounded = Decimal(value).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    return format(rounded, "f")


def three_parts(number, separator):
    """CsvRow.threeParts: 10125 -> "1/1/25", 101608 -> "10:16:8"."""
    return f"{number // 10000}{separator}{(number // 100) % 100}{separator}{number % 100}"


class Row:
    """CsvRow: the latest value of every quantity, and the text of a row."""

    def __init__(self, product, radians):
        self.columns = csv_columns(product)
        self.radians = radians
        self.values = {}
        self.date_number = self.time_number = 0

    def apply(self, decoded):
        self.values.update(decoded)
        if "gnss.fixType" in decoded and "gnss.fix" not in decoded:
            self.values["gnss.fix"] = 0.0 if decoded["gnss.fixType"] == 0 else 1.0
        if "time.utcSec" in decoded:
            moment = datetime.fromtimestamp(int(decoded["time.utcSec"]), tz=timezone.utc)
            self.date_number = moment.day * 10000 + moment.month * 100 + moment.year % 100
            self.time_number = moment.hour * 10000 + moment.minute * 100 + moment.second
        if "time.utc" in decoded:
            seconds = int(math.floor(decoded["time.utc"]))
            self.time_number = (seconds // 3600) * 10000 + ((seconds % 3600) // 60) * 100 + seconds % 60
        if "time.date" in decoded:
            self.date_number = int(decoded["time.date"])

    def value(self, quantity):
        return self.values.get(quantity, 0.0)

    def cell(self, column):
        kind = column.get("kind", "number")
        if kind == "date":
            return three_parts(self.date_number, "/")
        if kind == "time":
            return three_parts(self.time_number, ":")
        if kind == "integer":
            return str(int(self.value(column["quantity"])))
        if kind == "hex32":
            return f"0x{int(self.value(column['quantity'])) & 0xFFFFFFFF:08X}"
        number = self.value(column["quantity"])
        if column.get("minus"):
            number = number - self.value(column["minus"])
        if column.get("angle") and self.radians:
            number = math.radians(number)
        return java_number(column["format"], number)

    def line(self):
        return ",".join(self.cell(column) for _, column in self.columns)


def trigger_message(frames, sample=None):
    """The message id that writes the rows (LogToCsv.chooseTrigger) for a binary log: the most frequent type among
    the first ``sample`` frames, the first in the row-trigger list on a tie (the list's first entry if none count)."""
    rule = common("csv_export.json")["rowTrigger"]
    order = [int(text, 16) for text in rule["binary"]]
    sample = sample or rule["sample"]
    counts = [0] * max(len(order), len(rule["nmea"]))
    for frame in frames[:sample]:
        message = struct.unpack(">H", frame[6:8])[0]
        if message in order:
            counts[order.index(message)] += 1
    best = 0
    for index in range(1, len(counts)):
        if counts[index] > counts[best]:
            best = index
    return order[best] if best < len(order) else None


def expected_csv(data, product, radians):
    """(lines without line ends, header first; trigger message id) of the CSV AICS writes for a binary log's bytes."""
    definitions = message_definitions(product)
    frames, _, _ = split_frames(data)
    trigger = trigger_message(frames)
    row = Row(product, radians)
    lines = [csv_header(product, radians)]
    for frame in frames:
        message = struct.unpack(">H", frame[6:8])[0]
        if message in definitions:
            row.apply(decode(frame, definitions[message]))
        if message == trigger:
            lines.append(row.line())
    return lines, trigger


def compare_csv(shown_lines, expected_lines, limit=5):
    """The differences between a CSV's lines and the expected ones (an empty list if none): line counts, then the
    first ``limit`` lines that differ with their first differing columns."""
    problems = []
    if len(shown_lines) != len(expected_lines):
        problems.append(f"{len(shown_lines)} lines, expected {len(expected_lines)}")
    header = expected_lines[0].split(",") if expected_lines else []
    for number, (shown, wanted) in enumerate(zip(shown_lines, expected_lines), start=1):
        if shown == wanted:
            continue
        cells, wanted_cells = shown.split(","), wanted.split(",")
        differing = [f"{header[index] if index < len(header) else index}: {a!r}, expected {b!r}"
                     for index, (a, b) in enumerate(zip(cells, wanted_cells)) if a != b][:4]
        if len(cells) != len(wanted_cells):
            differing.append(f"{len(cells)} cells, expected {len(wanted_cells)}")
        problems.append(f"line {number}: " + "; ".join(differing))
        if len(problems) > limit:
            problems.append("...")
            break
    return problems


def read_csv(path):
    """(lines without line ends, problems with the file's form): UTF-8 without BOM, LF line ends, a final LF."""
    raw = path.read_bytes()
    problems = []
    if raw.startswith(b"\xef\xbb\xbf"):
        problems.append("starts with a UTF-8 BOM")
    if b"\r" in raw:
        problems.append("has CR characters (line ends are not LF only)")
    if raw and not raw.endswith(b"\n"):
        problems.append("does not end with a line feed")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        return [], problems + [f"is not UTF-8 ({error})"]
    return text.split("\n")[:-1] if text.endswith("\n") else text.split("\n"), problems
