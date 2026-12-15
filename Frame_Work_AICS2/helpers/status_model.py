"""What the status cards of a product show (Health Byte Decoder, Diagnostics view), worked out from its descriptor.

A Python copy of the rules in the AICS v2 source, so a test can predict every chip and compare it with the screen:
  - ``TelemetryCatalog.mergeStatus``: the product's words = the common words it "use"s (or all), its own "words",
    minus the "remove"d item keys; each "override" replaces the item with the same key or bit (it takes label,
    bit, width, kind, values and levels from the override; group, show and duplicateOf from the common item);
    items sorted by bit. Tabs: the product's "diagnosticTabs", else the common ones.
  - ``StatusDecoder``: word order insStatus, hwStatus, gpsStatus, alignStatus, then others by name; an item's value
    is ``(word >> bit) & (2^width - 1)``; levels: active -> ON / OFF, failure -> FAILURE / OK, ok -> OK / CAUTION,
    enum and value -> the "levels" entry for the value, else INFO; text: the "values" name, else "Unknown (n)" for
    an enum and the number for a value.
  - ``StatusPanel`` / ``StatusRow``: an item repeating another ("duplicateOf" an item the product has) has no chip;
    groups ("Filter source/Position" = group and sub-group) in order of first item; groups on the tab that lists
    them, the others on the last tab, empty tabs left out; card title in upper case; "Filter source" has one line
    per sub-group (its name, then its chips); other cards put text chips first. A "show": "choices" item has one
    chip per distinct value name (green when it is the value); a value item, or an enum without levels, is a text
    chip (name and text, "No data" while its word is empty); every other item is an LED chip. LED colours:
    ON and OK green, CAUTION amber, FAILURE red, everything else (OFF, INFO, no data) grey.
"""

from dataclasses import dataclass, field

from Frame_Work_AICS2.helpers.build_files import common, products

STANDARD_WORD_ORDER = ("insStatus", "hwStatus", "gpsStatus", "alignStatus")
WORD_NAMES = {"insStatus": "INS status", "hwStatus": "Hardware status", "gpsStatus": "GNSS status",
              "alignStatus": "Alignment status"}  # HealthByteDecoderView.WORD_NAMES; other words show their id
DEFAULT_GROUP = "Other"
FILTER_SOURCE = "Filter source"
SINGLE_TAB_NAME = "Status"
NO_DATA = "No data"
LIGHT_OF_LEVEL = {"ON": "ok", "OK": "ok", "CAUTION": "caution", "FAILURE": "failure"}  # else "off"


@dataclass
class Item:
    word: str
    key: str
    bit: int
    width: int
    label: str
    group: str
    kind: str
    values: dict
    levels: dict
    show: str
    duplicate_of: str

    def extract(self, word_value):
        return (word_value >> self.bit) & ((1 << self.width) - 1)


@dataclass
class Chip:
    """One chip: ``display`` is "light", "choice" or "text"; ``name`` is the text the chip shows as its name."""

    name: str
    item: Item
    display: str
    choice: str = ""
    second: Item = None  # the item repeating this one, read too (the newer word is shown)


@dataclass
class Card:
    title: str  # as shown (upper case)
    lines: list = field(default_factory=list)  # [(sub-group name or "", [Chip])]; one line with "" for other cards


def _item(word, node, inherited=None):
    group = inherited.group if inherited else DEFAULT_GROUP
    show = inherited.show if inherited else ""
    duplicate_of = inherited.duplicate_of if inherited else ""
    return Item(word, node.get("key", ""), int(node.get("bit", 0)), int(node.get("width", 1)), node.get("label", ""),
                node.get("group", group), node.get("kind", "active"), dict(node.get("values", {})),
                dict(node.get("levels", {})), node.get("show", show), node.get("duplicateOf", duplicate_of))


class ProductStatus:
    """The status words, tabs, cards and chips of one product, as AICS builds them."""

    def __init__(self, product_name):
        self.product = product_name
        status_common = common("status_words.json")
        node = products()[product_name].get("statusWords", {})
        common_words = {word["id"]: [_item(word["id"], item) for item in word.get("items", [])]
                        for word in status_common["words"]}
        used = list(node.get("use", [])) or list(common_words)
        words = {word: list(common_words[word]) for word in used if word in common_words}
        for word in node.get("words", []):
            words[word["id"]] = [_item(word["id"], item) for item in word.get("items", [])]
        removed = set(node.get("remove", []))
        for word in words:
            words[word] = [item for item in words[word] if item.key not in removed]
        for override in node.get("overrides", []):
            inherited = next((item for items in common_words.values() for item in items
                              if item.key == override.get("key")), None)
            item = _item(override["word"], override, inherited)
            items = words.setdefault(item.word, [])
            items[:] = [old for old in items if old.key != item.key and old.bit != item.bit] + [item]
        for word in words:
            words[word].sort(key=lambda item: item.bit)
        order = [word for word in STANDARD_WORD_ORDER if word in words]
        order += sorted(word for word in words if word not in STANDARD_WORD_ORDER)
        self.words = {word: words[word] for word in order}
        self.tabs_listed = node.get("diagnosticTabs", status_common.get("diagnosticTabs", []))
        self.tabs = self._build_tabs()

    def word_names(self):
        """Captions of the word inputs of the Health Byte Decoder, in order."""
        return [WORD_NAMES.get(word, word) for word in self.words]

    def _build_tabs(self):
        keys = {item.key for items in self.words.values() for item in items}
        groups, seconds = {}, {}
        for items in self.words.values():
            for item in items:
                if item.duplicate_of and item.duplicate_of in keys:
                    seconds[item.duplicate_of] = item
                    continue
                group, _, subgroup = item.group.partition("/")
                groups.setdefault(group, {}).setdefault(subgroup, []).append(item)
        per_tab, listed, last = {}, [], SINGLE_TAB_NAME
        for tab in self.tabs_listed:
            per_tab[tab["tab"]] = [group for group in tab["groups"] if group in groups]
            listed += tab["groups"]
            last = tab["tab"]
        per_tab.setdefault(last, [])
        per_tab[last] += [group for group in groups if group not in listed]
        tabs = {}
        for tab, group_names in per_tab.items():
            if not group_names:
                continue
            cards = []
            for group in group_names:
                card = Card(group.upper())
                if group == FILTER_SOURCE:
                    for subgroup, items in groups[group].items():
                        card.lines.append((subgroup, self._chips(items, seconds)))
                else:
                    chips = self._chips([item for items in groups[group].values() for item in items], seconds)
                    card.lines.append(("", [chip for chip in chips if chip.display == "text"]
                                       + [chip for chip in chips if chip.display != "text"]))
                cards.append(card)
            tabs[tab] = cards
        return tabs

    @staticmethod
    def _chips(items, seconds):
        chips = []
        for item in items:
            if item.show == "choices":
                names = []
                for name in item.values.values():
                    if name not in names:
                        names.append(name)
                chips += [Chip(name, item, "choice", name) for name in names]
            elif item.kind == "value" or (item.kind == "enum" and not item.levels):
                chips.append(Chip(item.label, item, "text"))
            else:
                chips.append(Chip(item.label, item, "light"))
            if item.key in seconds:
                chips[-1].second = seconds[item.key]
        return chips


def decode(item, value):
    """(level name, text) of an item's value, as StatusDecoder.decodeItem."""
    set_ = value != 0
    if item.kind == "active":
        return ("ON", "Active") if set_ else ("OFF", "Inactive")
    if item.kind == "failure":
        return ("FAILURE", "Failure") if set_ else ("OK", "OK")
    if item.kind == "ok":
        return ("OK", "Yes") if set_ else ("CAUTION", "No")
    name = item.values.get(str(value))
    text = name if name is not None else (f"Unknown ({value})" if item.kind == "enum" else str(value))
    level = item.levels.get(str(value), "INFO").upper()
    return (level if level in ("ON", "OK", "CAUTION", "FAILURE", "OFF") else "INFO"), text


def expected(chip, typed):
    """What a chip shows for the typed words ({word id: int}; a missing word = left empty): for a text chip its
    text, for an LED or choice chip its light ("ok", "caution", "failure" or "off")."""
    item = chip.item
    if item.word not in typed and chip.second is not None and chip.second.word in typed:
        item = chip.second  # only the repeating word was typed: the chip shows that one
    if item.word not in typed:
        return NO_DATA if chip.display == "text" else "off"
    level, text = decode(item, item.extract(typed[item.word]))
    if chip.display == "text":
        return text
    if chip.display == "choice":
        return "ok" if text == chip.choice else "off"
    return LIGHT_OF_LEVEL.get(level, "off")


def consistent_words(status, words):
    """``words`` with every repeating item's bits set to the value of the item it repeats, so a chip read from two
    words shows the same whichever is newer."""
    words = dict(words)
    items = {item.key: item for word_items in status.words.values() for item in word_items}
    for word_items in status.words.values():
        for item in word_items:
            main = items.get(item.duplicate_of) if item.duplicate_of else None
            if main is None or main.word not in words or item.word not in words:
                continue
            value = main.extract(words[main.word]) & ((1 << item.width) - 1)
            mask = ((1 << item.width) - 1) << item.bit
            words[item.word] = (words[item.word] & ~mask) | (value << item.bit)
    return words


def second_chip(chip):
    """The chip as read from its repeat in the other word (``Chip.second``), or None."""
    return None if chip.second is None else Chip(chip.name, chip.second, chip.display, chip.choice)


def live_expected(chip, typed):
    """What a chip may show with live frames: ``expected``, except for an LED chip read from two words whose items
    give different colours: then either colour (a frozenset). StatusRow.newestIndicator shows the second word only
    when it is strictly newer in milliseconds, so with both words in one burst of frames it depends on whether the
    burst crossed a millisecond."""
    main = expected(chip, typed)
    other = second_chip(chip)
    if other is None or chip.display == "text":
        return main
    second = expected(other, typed)
    return main if second == main else frozenset((main, second))


def disagreeing_repeats(status):
    """[(chip as "CARD/name", value, colour by its item, colour by its repeat)] for every LED chip read from two words
    whose items give different colours for the same value of their bits (all values of the item's width)."""
    found = []
    for cards in status.tabs.values():
        for card in cards:
            for _, chips in card.lines:
                for chip in chips:
                    other = second_chip(chip)
                    if other is None or chip.display == "text":
                        continue
                    for value in range(1 << min(chip.item.width, chip.second.width)):
                        typed = {chip.item.word: value << chip.item.bit}
                        typed[chip.second.word] = typed.get(chip.second.word, 0) | (value << chip.second.bit)
                        main, second = expected(chip, typed), expected(other, typed)
                        if main != second:
                            found.append((f"{card.title}/{chip.name}", value, main, second))
    return found


def expected_texts(cards, typed, expect=expected):
    """The labels a tab shows, top to bottom (each once), for the typed words: card titles, sub-group names, chip
    names and the texts of text chips (``expect``: status_model.expected or live_expected)."""
    shown = []
    for card in cards:
        shown.append(card.title)
        for subgroup, chips in card.lines:
            if subgroup:
                shown.append(subgroup)
            for chip in chips:
                shown.append(chip.name)
                if chip.display == "text":
                    shown.append(expect(chip, typed))
    return shown
