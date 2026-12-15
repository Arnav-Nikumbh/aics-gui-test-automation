"""External Aiding Simulator window: its cards, Start / Stop and messages (GEN-068, OCT-031).

The cards, labels and limits come from descriptors/common/aiding_packets.json (the packets with a range). Each card is
its title (upper case), its Edits, one Start / Stop ToggleButton (UIA Toggle) and its own message beside the button
(AidingSimulatorView). A warning at the top says when the product ignores aiding on the connection port
(AidingRules.connectionWarning: "... does not use external aiding data ..." or "... ignores aiding data on the port used
for this connection ..."), and a card note "<product> ignores this data." when it ignores a packet.
"""

from Frame_Work_AICS2.helpers import config_view as cv
from Frame_Work_AICS2.helpers.build_files import common
from Frame_Work_AICS2.helpers.tool_view import message_beside, view_items

VIEW = "External Aiding Simulator"
SENDING = "Sending every 0.5 s"
STOPPED = "Stopped"
ALL_EQUAL = "Sending, but the device ignores three equal values"
VALID = {  # title: one value per input, all inside the limits and not all equal
    "MAGNETIC DATA": ["20000", "-1500", "35000"],
    "POSITION DATA": ["18.52", "73.85", "560"],
    "NED VELOCITY": ["1.5", "-0.5", "0.2"],
    "HEADING DATA": ["45"],
    "ALTITUDE DATA": ["560"],
    "SPEED DATA": ["12.5"],
}
WARNING_WORDS = ("ignores", "does not use")  # the connection warning and the card notes


def limit_text(limit):
    """AidingPacket.formatLimit: an integer limit without ".0", "-" for none."""
    if limit is None:
        return "-"
    return str(int(limit)) if float(limit) == int(limit) else repr(float(limit))


def packets():
    """[(title upper case, [input fields])] of the aiding packets with typed fields, in file order."""
    found = []
    for packet in common("aiding_packets.json")["packets"]:
        inputs = [field for field in packet["fields"] if field.get("min") is not None or field.get("max") is not None]
        if inputs:
            found.append(((packet.get("title") or packet.get("name")).upper(), inputs))
    return found


def read_cards(window, titles):
    """{title: (edits, toggle, message)} read now; items of a card run from its title to the next card's title."""
    items = view_items(window, VIEW)
    starts = []
    for title in titles:
        index = next((i for i, item in enumerate(items) if item.kind == "Text" and item.name == title), None)
        if index is None:
            raise RuntimeError(f"no card titled \"{title}\"")
        starts.append(index)
    cards = {}
    for number, title in enumerate(titles):
        part = items[starts[number]:starts[number + 1] if number + 1 < len(starts) else len(items)]
        edits = [item for item in part if item.kind == "Edit"]
        toggles = [item for item in part if item.kind == "Button" and item.toggled is not None]
        if len(toggles) != 1:
            raise RuntimeError(f"{len(toggles)} Start / Stop buttons in the card \"{title}\"")
        cards[title] = (edits, toggles[0], message_beside(part, toggles[0]))
    return cards, items


def warnings(items):
    """The texts shown that are a connection warning or a card note."""
    return sorted({item.name for item in items if item.kind == "Text" and any(word in item.name
                                                                               for word in WARNING_WORDS)})


def state(card):
    """(button text, pressed, inputs enabled, message) of a card, for the log and the checks."""
    edits, toggle, message = card
    return toggle.name, toggle.toggled, all(edit.enabled for edit in edits), message


def press(window, titles, title):
    """Press a card's Start / Stop button and read every card again."""
    cards, _ = read_cards(window, titles)
    cv.toggle(cards[title][1])
    return read_cards(window, titles)[0]


def type_values(window, titles, title, values):
    edits = read_cards(window, titles)[0][title][0]
    for edit, value in zip(edits, values):
        cv.set_text(edit, value)
