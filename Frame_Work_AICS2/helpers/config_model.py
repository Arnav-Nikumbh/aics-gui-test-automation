"""Python copy of how AICS v2 builds the Configuration window from a product descriptor, for the expected values.

Copied from the 2.0.0-M1 source (aics-core device/*, aics-app views/config/*):
  - DescriptorLoader: a property's access "R" / "W" / "RW" (default RW), fields (endian LE, count 1, scale 1,
    offset 0, label = name), replyFields (default = fields), replyBlock, afterWrite, minSw / maxSw, v13.handled,
    hidden, edition;
  - ConfigurationLayout: tabs from ``configTabs`` without ``separateWindow``; a property is shown when it is not
    hidden, not factory-only, handled, supported by the firmware and has a value to edit, a reply to show, or is a
    command (writable, not readable, nothing to edit); groups in the tab's order, then groups it did not list;
  - SettingsTab: a command or the "wmm" capability's property is not a setting the tab reads or saves; the tab
    message after reading is "Read <n> settings" ("1 setting");
  - ValueCodec.decode / validate and SettingText.parse / format / FieldEditors.rangeText: the texts shown and the
    messages for a wrong input;
  - BandwidthCheck: the load of a port and its message; SelectionRules: "<name>: select at least <min>";
    SequenceTable: "Select unique priority of <name in lower case>" and "<name>: choose at least one source".
"""

import math
import struct
from dataclasses import dataclass, field as dataclass_field

from Frame_Work_AICS2.helpers.product_views import at_least, capability_available

TYPE_SIZES = {"u8": 1, "i8": 1, "u16": 2, "i16": 2, "u32": 4, "i32": 4, "u64": 8, "i64": 8, "f32": 4, "f64": 8,
              "char": 0, "bytes": 0, "bool8": 1, "rate8": 1}
STRUCT_CODES = {"u8": "B", "i8": "b", "u16": "H", "i16": "h", "u32": "I", "i32": "i", "u64": "Q", "i64": "q",
                "f32": "f", "f64": "d", "bool8": "B", "rate8": "B"}
FLOAT_TYPES = ("f32", "f64")
NOTHING_CHANGED = "Nothing changed"
RESET_DONE = "Back to the values read from the device"
NOT_SAVED = ". Nothing was saved."
OVERLOAD_TAIL = ". Lower the rates or raise the baud rate. Nothing was saved."
READ_MARK = "Read from the device"
SAVED_MARK = "Saved and confirmed by the device"
SENT_MARK = "Sent; the device gives no confirmation for this setting"
WMM_CAPABILITY = "wmm"
UNUSED_PRIORITY = "–"  # SequenceTable: "not used"


@dataclass
class Option:
    value: int
    label: str
    short: str
    hidden: bool


@dataclass
class Bit:
    bit: int
    width: int
    name: str
    label: str


@dataclass
class Field:
    name: str
    label: str
    type: str
    big_endian: bool
    count: int
    size: int
    unit: str
    scale: float
    offset: float
    min: float
    max: float
    options: list
    const: int
    display: str
    variable: bool
    default: object
    bits: list
    node: dict = dataclass_field(repr=False)

    @property
    def is_constant(self):
        return self.const is not None

    @property
    def is_enumerated(self):
        return bool(self.options)

    @property
    def has_bits(self):
        return bool(self.bits)

    @property
    def one_size(self):
        return TYPE_SIZES[self.type] or self.size


@dataclass
class Prop:
    key: str
    id: int
    name: str
    tab: str
    group: str
    readable: bool
    writable: bool
    fields: list
    reply_fields: list
    reply_block: str
    after_write: str
    min_sw: str
    max_sw: str
    handled: bool
    hidden: bool
    edition: str
    help: str
    node: dict = dataclass_field(repr=False)


@dataclass
class Tab:
    name: str
    groups: list  # [(group name, [Prop])]

    @property
    def properties(self):
        return [prop for _, props in self.groups for prop in props]


def read_field(node):
    options = [Option(int(item["value"]), item.get("label", ""), item.get("short", item.get("label", "")),
                      bool(item.get("hidden", False))) for item in node.get("enum", [])]
    bits = [Bit(int(item["bit"]), int(item.get("width", 1)), item.get("name", f"bit{item['bit']}"),
                item.get("label", item.get("name", f"bit{item['bit']}"))) for item in node.get("bits", [])]
    return Field(node["name"], node.get("label", node["name"]), node["type"].lower(), node.get("endian", "LE") == "BE",
                 int(node.get("count", 1)), int(node.get("size", 0)), node.get("unit", ""),
                 float(node.get("scale", 1.0)), float(node.get("offset", 0.0)),
                 None if node.get("min") is None else float(node["min"]),
                 None if node.get("max") is None else float(node["max"]), options,
                 None if node.get("const") is None else int(node["const"]), node.get("display", ""),
                 bool(node.get("variable", False)), node.get("default"), bits, node)


def read_property(node):
    access = node.get("access", "RW")
    fields = [read_field(item) for item in node.get("fields", [])]
    reply = [read_field(item) for item in node["replyFields"]] if "replyFields" in node else fields
    return Prop(node["key"], int(node["id"], 16), node.get("name", node["key"]), node.get("tab", ""),
                node.get("group", ""), "R" in access, "W" in access, fields, reply, node.get("replyBlock"),
                node.get("afterWrite", "none"), node.get("minSw"), node.get("maxSw"),
                bool(node.get("v13", {}).get("handled", True)), bool(node.get("hidden", False)),
                node.get("edition", "user"), node.get("help", ""), node)


def properties(product):
    return [read_property(node) for node in product["properties"]]


def property_by_key(product, key):
    return next(prop for prop in properties(product) if prop.key == key)


# ---- ConfigurationLayout --------------------------------------------------------------------------------------------

def supported(prop, software):
    if software is None:
        return True
    if prop.min_sw and not at_least(software, prop.min_sw):
        return False
    return not prop.max_sw or at_least(prop.max_sw, software)


def has_value_to_edit(prop):
    return any(not item.is_constant for item in prop.fields)


def is_command(prop):
    return prop.writable and not prop.readable and not has_value_to_edit(prop)


def is_shown(prop, software):
    if prop.hidden or prop.edition == "factory" or not prop.handled or not supported(prop, software):
        return False
    editable = prop.writable and has_value_to_edit(prop)
    read_only_value = not prop.writable and prop.readable and bool(prop.reply_fields)
    return editable or read_only_value or is_command(prop)


def tabs(product, software):
    """The Configuration tabs in display order (ConfigurationLayout.of)."""
    found = []
    all_properties = properties(product)
    for tab_node in product.get("configTabs", []):
        if tab_node.get("separateWindow", False):
            continue
        by_group = {name: [] for name in tab_node.get("groups", [])}
        for prop in all_properties:
            if prop.tab == tab_node["tab"] and is_shown(prop, software):
                by_group.setdefault(prop.group, []).append(prop)
        groups = [(name, props) for name, props in by_group.items() if props]
        if groups:
            found.append(Tab(tab_node["tab"], groups))
    return found


def short_tab_name(name):
    """ConfigurationView.shortTabName: "Output settings" -> "Output"."""
    suffix = " settings"
    return name[:-len(suffix)] if name.lower().endswith(suffix) and len(name) > len(suffix) else name


def tab_tooltip(tab):
    names = []
    for name, _ in tab.groups:
        if name not in names:
            names.append(name)
    return f"{tab.name}: {', '.join(names)}"


def wmm_key(product, software):
    """Key of the property the WMM calculator fills, or None."""
    if not capability_available(product, WMM_CAPABILITY, software):
        return None
    property_id = product["capabilities"][WMM_CAPABILITY].get("params", {}).get("property", "")
    if not property_id:
        return None
    matches = [prop for prop in properties(product) if prop.id == int(property_id, 16)]
    return matches[0].key if matches else None


def settings_of(tab, product, software):
    """The settings the tab reads and saves (SettingsTab.controls): not commands, not the WMM calculator's."""
    wmm = wmm_key(product, software)
    return [prop for prop in tab.properties if not is_command(prop) and prop.key != wmm]


def count_text(count):
    return "1 setting" if count == 1 else f"{count} settings"


def read_message(count):
    return "Read " + count_text(count)


def save_message(saved):
    """SettingsTab.saveSummary when every setting in ``saved`` (Props) was confirmed."""
    text = f"Saved {len(saved)} of {len(saved)} settings"
    if any(prop.after_write == "reconnect" for prop in saved):
        text += ". The port settings changed: disconnect and connect again."
    elif any(prop.after_write == "restart" for prop in saved):
        text += ". Restart the device to use the new settings."
    return text


def is_sequence(prop):
    shown = shown_fields(prop)
    return len(shown) == 1 and shown[0].count > 1 and shown[0].is_enumerated


def shown_fields(prop):
    source = prop.fields if prop.writable else prop.reply_fields
    return [item for item in source if not item.is_constant]


def offered_sources(item):
    """SequenceTable.offeredSources: the choices that are not 0 and not hidden."""
    return [option for option in item.options if option.value != 0 and not option.hidden]


# ---- values: ValueCodec, ReplyMapping, SettingText -----------------------------------------------------------------

def decode(fields, payload):
    """{field name: value} as ValueCodec.decode (stops at the first field the payload is too short for)."""
    values, position = {}, 0
    for item in fields:
        size = TYPE_SIZES[item.type] or (max(0, min(item.size, len(payload) - position)) if item.variable
                                         else item.size)
        repeats = max(1, item.count)
        if position + size * repeats > len(payload):
            break
        decoded = [_decode_one(item, payload[position + index * size:position + (index + 1) * size])
                   for index in range(repeats)]
        values[item.name] = decoded[0] if repeats == 1 else decoded
        position += size * repeats
    return values


def _decode_one(item, raw_bytes):
    if item.type == "char":
        return raw_bytes.split(b"\0")[0].decode("ascii", errors="replace")
    if item.type == "bytes":
        return bytes(raw_bytes)
    raw = struct.unpack((">" if item.big_endian else "<") + STRUCT_CODES[item.type], raw_bytes)[0]
    if item.type in ("u64", "i64") and item.scale == 1.0 and item.offset == 0.0:
        return int(raw)
    if item.type == "f32":
        raw = float(raw)
    return raw * item.scale + item.offset


def to_write_names(prop, reply_values):
    """ReplyMapping.toWriteNames: the reply block's values given to the write fields in order."""
    if prop.reply_block is None:
        return reply_values
    block = next((item for item in prop.reply_fields if item.name == prop.reply_block), None)
    if block is None:
        return reply_values
    values = reply_values.get(block.name)
    if not isinstance(values, list):
        return {}
    mapped, index = {}, 0
    for item in prop.fields:
        if item.is_constant:
            continue
        count = max(1, item.count)
        if index + count > len(values):
            break
        mapped[item.name] = values[index] if count == 1 else values[index:index + count]
        index += count
    return mapped


def shown_values(prop, payload):
    """The values a tab shows after reading ``payload`` (SettingsTab.finishRetrieve)."""
    values = decode(prop.reply_fields, payload)
    return to_write_names(prop, values) if prop.writable else values


def raw_of(item, value):
    return round((value - item.offset) / item.scale)


def java_double_text(value):
    """Java's String.valueOf(double) for ordinary values (shortest repr, ".0" kept, no exponent below 1e7)."""
    if value == math.floor(value) and abs(value) < 1e7:
        return f"{value:.1f}"
    text = repr(float(value))
    return text


def number_text(item, value):
    """SettingText.formatNumber."""
    display = item.display
    if display.startswith("hex:"):
        digits = int(display[4:])
        return "0x" + format(raw_of(item, value), "X").rjust(digits, "0")
    if display.startswith("decimal:"):
        return java_format_fixed(value, int(display[8:]))
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if value == math.floor(value) and abs(value) < 1e15:
        return str(int(value))
    return java_double_text(value)


def java_format_fixed(value, decimals):
    """String.format(Locale.ROOT, "%.<n>f", value): HALF_UP on the exact double."""
    from decimal import ROUND_HALF_UP, Decimal
    quantum = Decimal(1).scaleb(-decimals)
    return str(Decimal(value).quantize(quantum, rounding=ROUND_HALF_UP))


def text_of(item, value):
    """SettingText.format for a single value of a text box ("" for None)."""
    if value is None:
        return ""
    if isinstance(value, (bytes, bytearray)):
        if item.display in ("ipv4", "mac"):
            return address_text(item, list(value))
        return " ".join(f"{byte:02X}" for byte in value)
    if isinstance(value, list) and item.display in ("ipv4", "mac"):
        return address_text(item, value)
    if isinstance(value, str):
        return value
    return number_text(item, value)


def address_text(item, octets):
    if item.display == "mac":
        return ":".join(f"{int(octet):02X}" for octet in octets)
    return ".".join(str(int(octet)) for octet in octets)


def option_text(item, value, unit=None):
    """The text a drop-down list shows for a value: its label (unit after a number label), or "Unknown (n)"."""
    raw = raw_of(item, value)
    unit = item.unit if unit is None else unit
    for option in item.options:
        if option.value == raw:
            numeric = bool(option.label) and option.label[0].isdigit()
            return f"{option.label} {unit}" if numeric and unit else option.label
    return f"Unknown ({raw})"


def limit_text(limit):
    """ValueCodec.formatLimit / FieldEditors.number: "-" for none, no needless ".0"."""
    if limit is None:
        return "-"
    if limit == math.floor(limit):
        return str(int(limit))
    return repr(limit)


def range_text(item):
    if item.min is None or item.max is None:
        return ""
    return f"{limit_text(item.min)} to {limit_text(item.max)}"


def box_tooltip(item):
    """TextEditor: "<label>: <min> to <max> <unit>" (a trailing space when there is no unit), or None."""
    text = range_text(item)
    return f"{item.label}: {text} {item.unit}" if text else None


def out_of_range_message(item):
    unit = f" {item.unit}" if item.unit else ""
    return f"{item.label} must be between {limit_text(item.min)} and {limit_text(item.max)}{unit}"


def whole_number_field(item):
    return item.type not in FLOAT_TYPES and item.scale == 1.0


def empty_message(item):
    return f"{item.label}: enter a value"


def not_a_number_message(item):
    return f"{item.label}: enter a number"


def whole_number_message(item):
    return f"{item.label} must be a whole number"


def step_of(item):
    """One step outside a limit: 1 for whole numbers, else the field's scale or one unit of its shown decimals."""
    if whole_number_field(item):
        return 1.0
    if item.display.startswith("decimal:"):
        return 10.0 ** -int(item.display[8:])
    return item.scale if item.scale != 1.0 else 0.1


def typed_text(value):
    """A number as a person would type it: no needless ".0", at most 6 decimals."""
    if value == math.floor(value):
        return str(int(value))
    return f"{value:.6f}".rstrip("0").rstrip(".")


def is_hex(item):
    return item.display.startswith("hex:")


def box_text(item, value):
    """What to type into a number box for ``value``: hexadecimal ("0x1F") for a hex box (SettingText.parseHex reads
    hexadecimal only), else ``typed_text``. None for a value a hex box cannot take (below 0)."""
    if is_hex(item):
        raw = raw_of(item, value)
        return None if raw < 0 else "0x" + format(raw, "X")
    return typed_text(value)


def stored_value(item, value):
    """The engineering value the device keeps for ``value``: f32 rounding, or the raw integer times the scale."""
    if item.type == "f32":
        return struct.unpack("<f", struct.pack("<f", value))[0] * 1.0
    if item.type == "f64":
        return float(value)
    return raw_of(item, value) * item.scale + item.offset


def number_boxes(product, tab, software):
    """([(Prop, Field, element, tooltip, n)], [(Prop, Field)]): the text boxes with both limits (TextEditor tooltip)
    of a tab's settings outside the port sheet, in tab order, and the number boxes without both limits (no tooltip).
    ``element`` is the index in a list field (ListEditor: one box per element, all with the field's tooltip), else
    None; n counts the earlier boxes with the same tooltip (Lever arm X / Y / Z of GNSS and of Output)."""
    _, controls = registered_controls(product, tab, software)
    boxes, unlimited, seen = [], [], {}
    for prop in controls:
        if not prop.writable or is_sequence(prop):
            continue
        for item in shown_fields(prop):
            listed = item.count > 1
            if (listed and (not is_list(item) or is_address(item))) or (not listed and editor_kind(item) != "text"):
                continue
            if item.type in ("char", "bytes"):
                continue
            tooltip = box_tooltip(item)
            if tooltip is None:
                unlimited.append((prop, item))
                continue
            for element in (range(item.count) if listed else [None]):
                boxes.append((prop, item, element, tooltip, seen.get(tooltip, 0)))
                seen[tooltip] = seen.get(tooltip, 0) + 1
    return boxes, unlimited


# ---- rules across settings -----------------------------------------------------------------------------------------

def sequence_duplicate_message(prop):
    return f"Select unique priority of {prop.name.lower()}"


def sequence_empty_message(prop):
    return f"{prop.name}: choose at least one source"


def min_selected_rules(product):
    return [(item["key"], int(item.get("min", 1))) for item in product.get("constraints", [])
            if item.get("type") == "minSelected"]


def select_at_least_message(prop, minimum):
    return f"{prop.name}: select at least {minimum}"


def named_bits_set(item, value):
    """SelectionRules: how many of the field's named bits are set."""
    return sum(1 for bit in item.bits if (int(value) >> bit.bit) & 1)


def rule_breaks(product, software, values):
    """[(Prop, message)]: shown values a Save of the untouched tab refuses before it looks for changes (a measurement
    sequence with no offered source; a bit selection under its minSelected), in tab order."""
    minimums = dict(min_selected_rules(product))
    breaks = []
    for tab in tabs(product, software):
        for prop in settings_of(tab, product, software):
            shown = values.get(prop.key)
            if not prop.writable or shown is None:
                continue
            if is_sequence(prop):
                item = shown_fields(prop)[0]
                offered = {option.value for option in offered_sources(item)}
                if not any(value in offered for value in shown.get(item.name, [])):
                    breaks.append((prop, sequence_empty_message(prop)))
            elif prop.key in minimums:
                item = next(item for item in shown_fields(prop) if item.has_bits)
                if named_bits_set(item, shown.get(item.name, 0)) < minimums[prop.key]:
                    breaks.append((prop, select_at_least_message(prop, minimums[prop.key])))
    return breaks


def valid_payload(prop, product):
    """A write-layout payload that meets the rule ``rule_breaks`` names: a sequence with its first offered source at
    priority 1, a bit selection with its lowest named bits up to the minimum. Only for one-field u8 settings."""
    if len(prop.fields) != 1 or prop.fields[0].type != "u8":
        raise ValueError(f"{prop.name}: no valid value known for this layout")
    item = prop.fields[0]
    if is_sequence(prop):
        return bytes([offered_sources(item)[0].value] + [0] * (item.count - 1))
    minimum = dict(min_selected_rules(product))[prop.key]
    mask = sum(1 << bit.bit for bit in item.bits[:minimum])
    return bytes([mask])


def fits_write_layout(prop, values):
    """True if values read can be encoded with the write fields (ValueCodec.encode: every value there, a list of
    exactly ``count`` items). SettingsTab.isChanged counts a setting that does not fit as changed, so Save writes it
    even when nothing was typed."""
    for item in prop.fields:
        if item.is_constant:
            continue
        if item.name not in values:
            return False
        if item.count > 1 and (not isinstance(values[item.name], list) or len(values[item.name]) != item.count):
            return False
    return True


def bandwidth_rule(product):
    for item in product.get("constraints", []):
        if item.get("type") == "bandwidth" and "params" in item:
            return item
    return None


def rate_keys_of(product, port):
    return [node["key"] for node in product["properties"] if node.get("port") == port]


def baud_property(product, port):
    for node in product.get("ports", []):
        if node.get("id") == port and node.get("baudProperty"):
            wanted = int(node["baudProperty"], 16)
            return next((prop for prop in properties(product) if prop.id == wanted), None)
    return None


def leading_number(label):
    try:
        return float(label.strip().split()[0])
    except (ValueError, IndexError):
        return 0.0


def rate_hz(item, value):
    """BandwidthCheck.rateOf: the number at the start of the chosen entry's label ("OFF" = 0)."""
    raw = raw_of(item, value)
    for option in item.options:
        if option.value == raw:
            return leading_number(option.label)
    return float(raw)


def port_load(product, port, baud, rates):
    """Load of a port in % (BandwidthCheck.loadOf); ``rates`` = {rate setting key: {field name: value}}."""
    rule = bandwidth_rule(product)
    params = rule["params"]
    by_setting = {}
    for key in rate_keys_of(product, port):
        if key not in rates:
            continue
        prop = property_by_key(product, key)
        messages = []
        for item in prop.fields:
            hz = rate_hz(item, rates[key].get(item.name)) if isinstance(rates[key].get(item.name), (int, float)) else 0
            size = params.get("frameBytes", {}).get(item.label)
            if hz > 0 and isinstance(size, (int, float)):
                messages.append((float(size), hz))
        by_setting[key] = messages
    if params.get("rule") != "perMessage":
        bits = sum(size * hz * 10 for messages in by_setting.values() for size, hz in messages)
        return bits / baud * 100
    overhead = float(params.get("overheadMs", 0))
    worst = 0.0
    for messages in by_setting.values():
        send_ms = sum(10 * size / baud * 1000 + overhead for size, _ in messages)
        fastest = max((hz for _, hz in messages), default=0)
        if fastest > 0:
            worst = max(worst, send_ms / (1000 / fastest) * 100)
    return worst


def overload_message(port, percent, baud):
    """BandwidthCheck.Overload.message (Java "%.0f": HALF_UP)."""
    return f"{port} is overloaded: the chosen messages need {java_format_fixed(percent, 0)} % of {baud} bit/s"


# ---- what the inputs show: FieldEditors, SettingRow, SequenceTable, PortSheet ---------------------------------------

ON_WORDS = ("on", "enable", "enabled", "yes", "true")  # SwitchEditor
OFF_WORDS = ("off", "disable", "disabled", "no", "false")
SEGMENTED_MAX_CHOICES = 3  # SegmentedEditor.MAX_CHOICES
SEGMENTED_MAX_LABEL = 12


def is_address(item):
    return item.display in ("ipv4", "mac")


def is_priority_list(item):
    return item.count > 1 and item.is_enumerated


def is_list(item):
    return item.count > 1 and not is_address(item) and not is_priority_list(item)


def _meaning(item, words):
    return next((option for option in item.options if option.label.strip().lower() in words), None)


def editor_kind(item):
    """FieldEditors.createSingle: "bits", "switch", "segmented", "choice", "octets" or "text"."""
    if item.has_bits:
        return "bits"
    if item.type == "bool8" and not item.is_enumerated:
        return "switch"
    if item.is_enumerated and len(item.options) == 2 and _meaning(item, ON_WORDS) and _meaning(item, OFF_WORDS):
        return "switch"
    if item.is_enumerated and 2 <= len(item.options) <= SEGMENTED_MAX_CHOICES \
            and all(len(option.label) <= SEGMENTED_MAX_LABEL for option in item.options):
        return "segmented"
    if item.is_enumerated:
        return "choice"
    if is_address(item) or (item.type == "bytes" and item.size > 1 and item.display.startswith("hex")):
        return "octets"
    return "text"


def switch_on_raw(item):
    return 1 if not item.is_enumerated else _meaning(item, ON_WORDS).value


def octet_texts(item, value):
    """OctetsEditor.show: one text per box (decimal for an IPv4 address, else two hex digits)."""
    count = 4 if item.display == "ipv4" else 6 if item.display == "mac" else item.size
    octets = list(value) if isinstance(value, (list, bytes, bytearray)) else []
    texts = []
    for index in range(count):
        if index < len(octets):
            octet = int(round(octets[index])) & 0xFF
            texts.append(str(octet) if item.display == "ipv4" else f"{octet:02X}")
        else:
            texts.append("")
    return texts


def single_tokens(item, value, hide_unit=False):
    """What the input of one value shows, as tokens in tree order: ("edit", text), ("combo", None, text) or
    ("toggle", button name, selected)."""
    kind = editor_kind(item)
    number = isinstance(value, (int, float)) and not isinstance(value, bool)
    raw = raw_of(item, value) if number else None
    if kind == "bits":
        return [("toggle", bit.label, raw is not None and (raw >> bit.bit) & ((1 << bit.width) - 1) != 0)
                for bit in item.bits]
    if kind == "switch":
        return [("toggle", item.label, raw == switch_on_raw(item))]
    if kind == "segmented":
        return [("toggle", option.label, raw == option.value) for option in item.options]
    if kind == "choice":
        return [("combo", None, option_text(item, value, unit="" if hide_unit else None) if number else "")]
    if kind == "octets":
        return [("edit", text) for text in octet_texts(item, value)]
    return [("edit", text_of(item, value))]


def field_tokens(item, value):
    """FieldEditors.create: a list (ListEditor) is one input per element, anything else one input."""
    if is_list(item):
        values = value if isinstance(value, list) else [None] * item.count
        return [token for element in values for token in single_tokens(item, element)]
    return single_tokens(item, value)


def sequence_tokens(prop, values):
    """SequenceTable line: per offered source a priority list "Priority of <label>" showing its place + 1 or "–"."""
    item = shown_fields(prop)[0]
    sources = offered_sources(item)
    places = values.get(item.name) if isinstance(values.get(item.name), list) else []
    shown = {}
    for place, value in enumerate(places):
        raw = raw_of(item, value)
        if raw not in shown and place + 1 <= len(sources):
            shown[raw] = str(place + 1)
    return [("combo", f"Priority of {source.label}", shown.get(source.value, UNUSED_PRIORITY)) for source in sources]


def reported_fields(prop):
    """SettingRow.addReportedValues: reply fields that are not written, shown read-only after the inputs."""
    if not prop.writable or not prop.readable or prop.reply_block is not None:
        return []
    written = {item.name for item in prop.fields}
    return [item for item in prop.reply_fields
            if item.count <= 1 and not item.is_constant and item.name not in written]


def control_tokens(prop, values):
    """Every token one setting's line shows for ``values`` (its inputs, then its reported values)."""
    if is_sequence(prop):
        return sequence_tokens(prop, values)
    tokens = [token for item in shown_fields(prop) for token in field_tokens(item, values.get(item.name))]
    tokens += [token for item in reported_fields(prop) for token in single_tokens(item, values.get(item.name))]
    return tokens


def worth_a_table(prop):
    shown = shown_fields(prop)
    return len(shown) >= 2 or (len(shown) == 1 and is_list(shown[0]))


def shape_of(prop):
    return ";".join(f"{item.label}:{item.type}:{item.count}" for item in shown_fields(prop))


def group_by_shape(props):
    """SettingTable.groupByShape: settings of one shape together at the first one's place, the rest on own lines."""
    runs = {}
    for prop in props:
        key = shape_of(prop) if worth_a_table(prop) else "line:" + prop.key
        runs.setdefault(key, []).append(prop)
    return list(runs.values())


def card_controls(props, product, software):
    """SettingsTab.addCard: the settings a card registers, in order (sequences first, then the runs)."""
    wmm = wmm_key(product, software)
    sequences = [prop for prop in props if is_sequence(prop)]
    rest = [prop for prop in props if not is_sequence(prop)]
    ordered = sequences + [prop for run in group_by_shape(rest) for prop in run]
    return [prop for prop in ordered if not is_command(prop) and prop.key != wmm]


def group_cards(tab):
    """SettingsTab.addGroupCards: neighbouring groups of one setting each that form one table become one card."""
    groups, cards, index = tab.groups, [], 0
    while index < len(groups):
        end = index
        together = []
        while end < len(groups) and len(groups[end][1]) == 1:
            together.append(groups[end][1][0])
            runs = group_by_shape(together)
            if len(runs) != 1 or len(runs[0]) != len(together):
                break
            end += 1
        end = max(end, index + 1)
        cards.append([prop for _, props in groups[index:end] for prop in props])
        index = end
    return cards


@dataclass
class Sheet:
    """PortSheet: port columns (id, label), spread settings, per-port groups, rate groups, the other settings."""

    columns: list  # [(port id, label)]
    spread: list  # [(Prop, {field name or "name#i": port id})]
    per_port: list  # [(group name, {port id: Prop})]
    rates: list  # [(group name, {port id: Prop})]
    others: list  # [Prop], in tab order


def port_sheet(product, tab):
    """PortSheet.of for a tab, or None when fewer than two port columns are concerned."""
    baud_ports = {int(port["baudProperty"], 16): port["id"] for port in product.get("ports", [])
                  if port.get("baudProperty")}
    spread, per_port, rates, others, used = [], {}, {}, [], []
    for prop in tab.properties:
        field_ports = {}
        for node in prop.node.get("fields", []):
            if "forPort" in node:
                field_ports[node["name"]] = node["forPort"]
            for index, port in enumerate(node.get("forPorts", [])):
                field_ports[f"{node['name']}#{index}"] = port
        rate_port = prop.node.get("port")
        own_port = prop.node.get("forPort", baud_ports.get(prop.id))
        if field_ports:
            spread.append((prop, field_ports))
            used += [port for port in field_ports.values() if port not in used]
        elif rate_port is not None:
            rates.setdefault(prop.group, {})[rate_port] = prop
            if rate_port not in used:
                used.append(rate_port)
        elif own_port is not None:
            per_port.setdefault(prop.group, {})[own_port] = prop
        else:
            others.append(prop)
    columns = [(port["id"], port.get("label", port["id"])) for port in product.get("ports", []) if port["id"] in used]
    if len(columns) < 2:
        return None
    kept = []
    for group, by_port in per_port.items():
        in_columns = {port: prop for port, prop in by_port.items() if port in used}
        others += [prop for port, prop in by_port.items() if port not in used]
        if in_columns:
            kept.append((group, in_columns))
    order = [prop.key for prop in tab.properties]
    others.sort(key=lambda prop: order.index(prop.key))
    return Sheet(columns, spread, kept, list(rates.items()), others)


def registered_controls(product, tab, software):
    """The tab's settings in the order SettingsTab registers them (= the order of their marks), without the port
    sheet's: (sheet or None, [Prop])."""
    sheet = port_sheet(product, tab)
    if sheet is not None:
        return sheet, card_controls(sheet.others, product, software)
    return None, [prop for card in group_cards(tab) for prop in card_controls(card, product, software)]
