"""The connect checks of GEN-011 and OCT-001: press Connect with the simulator running and check the progress
messages, the connected state and the status bar afterwards.

Texts from the v2 source: Session.connect ("Opening <port>..."), ConnectionService.connect ("Searching for device at
<baud> baud (<n> of 6)...", "Device detected at <baud> baud", "<product> detected at <baud> baud"), Session.runConnect
("Reading firmware information..."), StatusBar (link text, "<port> · <baud>", messages other than progress hidden after
5 s, the search progress bar bound to the CONNECTING state).
"""

import re
import time

from Frame_Work_AICS2.helpers.connection import (
    CONNECT_TIMEOUT, PORT_TOOLTIP, connect, connected_text, describe_changes, is_link_text,
)
from Frame_Work_AICS2.helpers.simulator import SIM_HOST, SIM_PORT
from Frame_Work_AICS2.helpers.ui_find import find, snapshot

BAUD_STEPS = 6  # ConnectionService.baudOrder: the six baud rates tried
PORT_AND_BAUD = re.compile(r"^(Simulator|COM\d+) · (\d+)$")
MESSAGE_GONE_LIMITS = (4.0, 6.5)  # s after "Connected" was seen: StatusBar hides the message after 5 s
SETTLE_AFTER_CONNECTED = 0.3  # s: reads are not atomic; a read this long after "Connected" must be consistent
MESSAGE_WATCH = 8.0  # s: how long the status bar is watched after connecting


def expected_steps(product, port_name=f"Simulator ({SIM_HOST}:{SIM_PORT})"):
    """The progress messages in their order: (label, pattern)."""
    return (
        ("Opening", re.compile(rf"^Opening {re.escape(port_name)}\.\.\.$")),
        ("Searching", re.compile(rf"^Searching for device at (\d+) baud \((\d) of {BAUD_STEPS}\)\.\.\.$")),
        ("Device detected", re.compile(r"^Device detected at (\d+) baud$")),
        ("Reading firmware", re.compile(r"^Reading firmware information\.\.\.$")),
        ("Identified", re.compile(rf"^{re.escape(product)} detected at (\d+) baud$")),
    )


def messages_of(changes):
    """The message texts in the order they first appeared (not the link text, not "<port> · <baud>")."""
    shown = []
    for _, texts, _ in changes:
        for text in texts:
            if not is_link_text(text) and not PORT_AND_BAUD.match(text) and text not in shown:
                shown.append(text)
    return shown


def order_problems(messages, steps):
    """What is wrong with the order of the messages seen ([] if nothing): each must match a step, the steps must not
    go back, and "Searching" may repeat only with a rising step number."""
    problems, last_step, last_try = [], -1, 0
    for message in messages:
        index = next((i for i, (_, pattern) in enumerate(steps) if pattern.match(message)), None)
        if index is None:
            problems.append(f"\"{message}\" is not an expected message")
            continue
        if index < last_step:
            problems.append(f"\"{message}\" came after the {steps[last_step][0]} step")
        if steps[index][0] == "Searching":
            attempt = int(steps[index][1].match(message).group(2))
            if index == last_step and attempt <= last_try:
                problems.append(f"\"{message}\" did not count up")
            last_try = attempt
        last_step = max(last_step, index)
    return problems


def connect_and_check(window, bar, product):
    """Press Connect (the simulator for ``product`` running, AICS disconnected) and check the result.
    Return (checks, details, summary): named checks, readable details, and a one-line summary for remarks."""
    steps = expected_steps(product)
    texts_before, search_before = bar.read()
    seconds, changes = connect(window, product, bar=bar)
    connected_at = time.monotonic()
    seen = snapshot(window)
    connects = find(seen, control_type="Button", name="Connect", shown_only=True)
    disconnects = find(seen, control_type="Button", name="Disconnect", shown_only=True)
    ports = find(seen, control_type="ComboBox", help=PORT_TOOLTIP)
    final = next((m for m in reversed(messages_of(changes)) if steps[-1][1].match(m)), None)
    watch_from = time.monotonic() - connected_at  # the snapshot above took this long
    gone_in, after = bar.watch(lambda texts: final is None or final not in texts, MESSAGE_WATCH)
    gone_after = watch_from + gone_in if gone_in is not None else None
    later = [(t, texts, searching) for t, texts, searching in after if watch_from + t >= SETTLE_AFTER_CONNECTED]
    last_texts = after[-1][1] if after else []

    messages = messages_of(changes)
    baud = steps[-1][1].match(final).group(1) if final else None
    port_texts = [text for text in last_texts if PORT_AND_BAUD.match(text)]
    order = order_problems(messages, steps)
    seen_steps = [label for label, pattern in steps if any(pattern.match(m) for m in messages)]
    missed = [label for label, _ in steps if label not in seen_steps]
    searched_while = sorted({texts[0] if texts else "" for _, texts, searching in changes if searching})

    details = [
        f"{product}: before Connect the status bar showed {texts_before}"
        + (" with the search progress bar" if search_before else "") + ".",
        f"Status bar from pressing Connect ({'connected' if seconds is not None else 'not connected'} after "
        + (f"{seconds:.2f} s" if seconds is not None else f"{CONNECT_TIMEOUT} s") + "):\n" + describe_changes(changes),
        f"Messages seen, in order: {messages}. Steps seen: {seen_steps}; not seen: {missed or 'none'}"
        + (" (shown for less than one status bar read: the reads take about 0.05-0.1 s, see connection.py)"
           if missed else "") + ".",
        f"Search progress bar seen with the link text {searched_while or 'never'}.",
        f"After connecting: buttons {[item.describe() for item in connects + disconnects]}; port list "
        f"{', '.join(item.describe() for item in ports) or 'not found'}.",
        f"Status bar after connecting (times from {watch_from:.2f} s after \"Connected\" was seen):\n"
        + describe_changes(after),
        f"Final message gone {gone_after:.1f} s after \"Connected\" was seen." if gone_after is not None
        else f"Final message still shown {MESSAGE_WATCH:.0f} s after \"Connected\" was seen.",
    ]
    checks = {
        f"{product}: \"{connected_text(product)}\" within {CONNECT_TIMEOUT} s of pressing Connect":
            seconds is not None,
        f"{product}: every message seen is an expected one, in the expected order":
            bool(messages) and not order,
        f"{product}: the last message is \"{product} detected at <baud> baud\"":
            bool(messages) and final is not None and messages[-1] == final,
        f"{product}: the port is shown as \"Simulator · <baud>\" with that baud":
            baud is not None and port_texts == [f"Simulator · {baud}"],
        f"{product}: \"Disconnect\" replaces \"Connect\"": len(disconnects) == 1 and not connects,
        f"{product}: the port list is disabled": len(ports) == 1 and not ports[0].enabled,
        f"{product}: the search progress bar is shown only while connecting (not before, not "
        f"{SETTLE_AFTER_CONNECTED} s after \"Connected\")":
            not search_before and bool(later) and not any(searching for _, _, searching in later),
        f"{product}: the final message is gone {MESSAGE_GONE_LIMITS[0]:.0f}-{MESSAGE_GONE_LIMITS[1]} s after "
        f"connecting, link text and port staying":
            gone_after is not None and MESSAGE_GONE_LIMITS[0] <= gone_after <= MESSAGE_GONE_LIMITS[1]
            and connected_text(product) in last_texts and bool(port_texts),
    }
    if order:
        details.append("Order problems: " + "; ".join(order) + ".")
    summary = (f"{product}: connected in {seconds:.2f} s at {baud} baud, messages {seen_steps}"
               if seconds is not None else f"{product}: not connected")
    return checks, details, summary
