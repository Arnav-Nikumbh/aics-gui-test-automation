"""Raw Data Packet View: which packets the view lists, and whether two views list the same ones.

The view prints each received frame as one line and keeps only the newest 21.
A binary frame is a line of space-separated uppercase hex bytes; an NMEA sentence
is a text line such as ``$GPGGA,...*47``. Either way a line's type is told by its
header, and each test declares the headers of its packets (a ``PacketSet``).
"""

import difflib
import time
from dataclasses import dataclass

from Frame_Work_PLX3N.helpers.config_view import displayed_text, find_controls

RAW_TEXT_HELP_TEXT = "rawMessageTextArea"


@dataclass(frozen=True)
class PacketSet:
    """A family of packets the Raw Data view can list, told apart by their headers.

    A line is a packet of type ``name`` when it starts with ``headers[name]``
    followed by ``separator`` (a space between binary bytes, a comma after an NMEA
    talker/sentence field). The tests declare their own header tables.
    """

    label: str  # "binary" or "NMEA"
    line_start: str  # every listed frame or sentence starts like this
    headers: dict  # packet name -> its header
    separator: str  # what follows the header in a line
    header_width: int = 0  # characters of a header shown in messages for unknown packets; 0 = up to the separator

    def classify(self, line):
        for name, header in self.headers.items():
            if line.startswith(header + self.separator):
                return name
        return None

    def describe(self, name):
        return self.headers[name]

    def header_of(self, line):
        """The part of an unlisted line that names its type."""
        return line[: self.header_width] if self.header_width else line.split(self.separator)[0]


def raw_text(pane):
    """The text currently shown in a Raw Data Packet View."""
    control = find_controls(pane, (RAW_TEXT_HELP_TEXT,), "Edit")[RAW_TEXT_HELP_TEXT]
    return displayed_text(control)


def frame_lines(text, packets):
    """The frames or sentences in the view's text, in order, one normalised line each."""
    lines = (" ".join(line.split()) for line in text.splitlines())
    return [line for line in lines if line.startswith(packets.line_start)]


def count_packets(text, packets):
    """Return ``(counts, others)``.

    ``counts`` maps each packet name to the number of lines of that type;
    ``others`` maps the header of any other frame seen to its number of lines.
    """
    counts = {name: 0 for name in packets.headers}
    others = {}
    for line in frame_lines(text, packets):
        name = packets.classify(line)
        if name is not None:
            counts[name] += 1
        else:
            header = packets.header_of(line)
            others[header] = others.get(header, 0) + 1
    return counts, others


def wait_for_packets(panes, packets, timeout=20, interval=0.3):
    """Watch Raw Data views until every packet type was listed in each, or on timeout.

    ``panes`` maps a label to a Raw Data view pane. The view keeps only its newest
    lines, so a packet counts once it has been seen in any reading. Returns
    ``{label: (first_seen, others)}``: ``first_seen`` maps each packet name to
    the seconds until it was first listed (None if never), ``others`` the headers
    of any other frames seen.
    """
    start = time.monotonic()
    first_seen = {label: {name: None for name in packets.headers} for label in panes}
    others_seen = {label: {} for label in panes}
    while True:
        for label, pane in panes.items():
            counts, others = count_packets(raw_text(pane), packets)
            for name, count in counts.items():
                if count and first_seen[label][name] is None:
                    first_seen[label][name] = time.monotonic() - start
            for header, count in others.items():
                others_seen[label][header] = max(count, others_seen[label].get(header, 0))
        everything = all(seen is not None for names in first_seen.values() for seen in names.values())
        if everything or time.monotonic() - start >= timeout:
            return {label: (first_seen[label], others_seen[label]) for label in panes}
        time.sleep(interval)


class Stream:
    """Rebuilds every line a Raw Data view received from readings of its rolling window.

    Each reading is the view's newest lines; the lines new since the previous
    reading are what is left after the overlap with it. Lines listed before the
    first reading get time -1, later ones the seconds at which they were first read.
    """

    def __init__(self, window):
        self.entries = [(line, -1.0) for line in window]
        self.window = list(window)
        self.gaps = 0  # readings that overlapped the previous one not at all

    def update(self, window, now):
        old = self.window
        shift = next(s for s in range(len(old) + 1) if old[s:] == window[: len(old) - s])
        kept = len(old) - shift
        if old and kept == 0 and window:
            self.gaps += 1  # lines may have been missed between the two readings
        self.entries.extend((line, now) for line in window[kept:])
        self.window = list(window)


def _evaluate(streams, packets, seconds):
    """Diff the two streams and report the lines that are new within ``seconds``.

    A line is new if neither view had it at the start and a view first listed it
    within ``seconds``. New lines must pair up, in order, with an identical line of
    the other view; a line that differs, or has no partner, is reported.
    """
    first, second = streams[0].entries, streams[1].entries
    matcher = difflib.SequenceMatcher(None, [e[0] for e in first], [e[0] for e in second], autojunk=False)
    partner = {}  # index in the first stream -> index of its identical line in the second
    for block in matcher.get_matching_blocks():
        for k in range(block.size):
            partner[block.a + k] = block.b + k
    paired_second = set(partner.values())

    matched, only_first, only_second = [], [], []
    for i, (line, seen) in enumerate(first):
        if i in partner:
            other_seen = second[partner[i]][1]
            if seen >= 0 and other_seen >= 0 and min(seen, other_seen) <= seconds:
                matched.append(line)
        elif 0 <= seen <= seconds:
            only_first.append(line)
    only_second = [line for j, (line, seen) in enumerate(second) if j not in paired_second and 0 <= seen <= seconds]
    return {
        "new": len(matched) + max(len(only_first), len(only_second)),
        "matched": len(matched),
        "only_first": only_first,
        "only_second": only_second,
        "matched_by_packet": {
            name: sum(1 for line in matched if packets.classify(line) == name) for name in packets.headers
        },
        "gaps": streams[0].gaps + streams[1].gaps,
    }


def compare_views(first_pane, second_pane, packets, seconds=5, grace=2, interval=0.2):
    """Compare the new lines two Raw Data views list during ``seconds``.

    Lines already listed in either view at the start are ignored. Each new line,
    in order, must be listed in both views; the slower view gets up to ``grace``
    more seconds to list it. The view keeps only its newest lines, so each is
    read every ``interval``.

    Returns ``{"new": n, "matched": n, "only_first": [...], "only_second": [...],
    "matched_by_packet": {name: n}, "gaps": n}``; a line that differs between the
    views is in both ``only_`` lists.
    """
    panes = (first_pane, second_pane)
    streams = [Stream(frame_lines(raw_text(pane), packets)) for pane in panes]
    start = time.monotonic()
    while True:
        now = time.monotonic() - start
        for stream, pane in zip(streams, panes):
            stream.update(frame_lines(raw_text(pane), packets), now)
        elapsed = time.monotonic() - start
        if elapsed >= seconds + grace:
            break
        if elapsed >= seconds:
            result = _evaluate(streams, packets, seconds)
            if not result["only_first"] and not result["only_second"]:
                return result
        time.sleep(interval)
    return _evaluate(streams, packets, seconds)
