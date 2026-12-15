"""Colour of a status LED chip, read from the screen (the LED is a JavaFX Circle: UIA does not show it).

A chip is "● Name": the LED (radius 6) stands 6 px left of the name's label (StatusRow). The pixels in a strip left
of the label are compared with the LED colours of both themes (theme-dark.css / theme-light.css: -aics-ok,
-aics-caution, -aics-failure, -aics-not-available); the colour most pixels are close to wins. The window must be in
front and the chip on screen (not scrolled away or covered).
"""

from PIL import ImageGrab
from pywinauto import mouse

from Frame_Work_AICS2.helpers.status_model import expected, expected_texts
from Frame_Work_AICS2.helpers.ui_find import bring_to_front, find, labels, scroll_into_view, snapshot, wait_until

TAB_TIMEOUT = 3  # s: from selecting a tab to its first card being shown

LED_COLOURS = {
    "ok": ((0x34, 0xD3, 0x99), (0x15, 0x80, 0x3D)),
    "caution": ((0xFB, 0xBF, 0x24), (0xB4, 0x53, 0x09)),
    "failure": ((0xF8, 0x71, 0x71), (0xDC, 0x26, 0x26)),
    "off": ((0x47, 0x55, 0x69), (0x94, 0xA3, 0xB8)),
}
STRIP_WIDTH = 24  # px left of the label: the LED (12 px) and the gap (6 px), with room for scaling
CLOSE_ENOUGH = 30  # colour distance counted as the same colour (anti-aliased edges are further away)


def _distance(first, second):
    return sum((a - b) ** 2 for a, b in zip(first, second)) ** 0.5


def light_of(label_control):
    """("ok" | "caution" | "failure" | "off" | None, pixels per colour) of the LED left of a chip's name label."""
    rect = label_control.rectangle()
    middle = (rect.top + rect.bottom) // 2
    box = (max(rect.left - STRIP_WIDTH, 0), middle - 3, rect.left, middle + 4)
    image = ImageGrab.grab(bbox=box).convert("RGB")
    counts = {name: 0 for name in LED_COLOURS}
    for pixel in image.getdata():
        best = min(((min(_distance(pixel, colour) for colour in colours), name)
                    for name, colours in LED_COLOURS.items()))
        if best[0] <= CLOSE_ENOUGH:
            counts[best[1]] += 1
    winner = max(counts, key=counts.get)
    return (winner if counts[winner] else None), counts


def tab_contents(tab_control):
    """(name, control) of the labels of a status panel's selected tab (each label once, tab headers left out), in tree
    order: card titles, sub-group names, chip names and text chips' values (StatusPanel; moved from GEN-074)."""
    seen = snapshot(tab_control)
    headers = [item.control.rectangle() for item in find(seen, control_type="TabItem")]
    inside = []
    for name, control in labels(seen):
        middle = control.rectangle().mid_point()
        if not any(rect.left <= middle.x <= rect.right and rect.top <= middle.y <= rect.bottom for rect in headers):
            inside.append((name, control))
    return inside


def _inside(rect, outer):
    return (outer.left <= rect.left and rect.right <= outer.right
            and outer.top <= rect.top and rect.bottom <= outer.bottom)


def check_tabs(window, status, typed, log, indent="  ", expect=expected, lights_seen=None):
    """Select each tab of the one status panel shown in ``window`` (Health Byte Decoder or Diagnostics) and compare it
    with the model for the words ``typed`` ({word id: int}; status_model): the labels (card titles, sub-groups, chip
    names, text values) and every LED chip's colour, each chip scrolled into view first and the mouse on the title
    bar (no tooltip over a chip). ``expect``: status_model.expected (words decoded together) or live_expected (live
    frames; a frozenset means any of those colours). ``lights_seen``, if given, gets {"CARD/name": colour read}.
    Return (problems, LEDs read); no problems = all as expected (moved from GEN-074)."""
    problems, lights_read = [], 0
    tabs = find(snapshot(window), control_type="Tab", shown_only=True)
    if len(tabs) != 1:
        return [f"{len(tabs)} status tab panes shown"], 0
    tab_control = tabs[0].control
    headers = [item.name for item in find(snapshot(tab_control), control_type="TabItem")]
    if headers != list(status.tabs):
        problems.append(f"tabs {headers}, expected {list(status.tabs)}")
    for header in [name for name in headers if name in status.tabs]:
        cards = status.tabs[header]
        tab_item = find(snapshot(tab_control), control_type="TabItem", name=header)[0].control
        tab_item.iface_selection_item.Select()
        want = expected_texts(cards, typed, expect)
        wait_until(lambda: [name for name, _ in tab_contents(tab_control)][:1] == want[:1], TAB_TIMEOUT)
        shown = tab_contents(tab_control)
        names = [name for name, _ in shown]
        if names != want:
            problems.append(f"{header}: shows {names}, expected {want}")
            continue
        bring_to_front(window)
        rect = window.rectangle()
        mouse.move(coords=((rect.left + rect.right) // 2, rect.top + 8))  # title bar: no tooltip over a chip
        wrong, position = [], 0
        for card in cards:
            position += 1
            for subgroup, chips in card.lines:
                position += 1 if subgroup else 0
                for chip in chips:
                    control = shown[position][1]
                    position += 2 if chip.display == "text" else 1
                    if chip.display == "text":
                        continue
                    where = f"{card.title}/{subgroup + '/' if subgroup else ''}{chip.name}"
                    on_screen = scroll_into_view(control) and _inside(control.rectangle(), window.rectangle())
                    if not on_screen:
                        wrong.append(f"{where}: could not be scrolled into view, LED not read")
                        continue
                    light, counts = light_of(control)
                    lights_read += 1
                    if lights_seen is not None:
                        lights_seen[f"{card.title}/{chip.name}"] = light
                    wanted = expect(chip, typed)
                    if light not in (wanted if isinstance(wanted, frozenset) else {wanted}):
                        shown_wanted = " or ".join(sorted(wanted)) if isinstance(wanted, frozenset) else wanted
                        wrong.append(f"{where}: {light} (pixels {counts}), expected {shown_wanted}")
        lights = sum(1 for card in cards for _, chips in card.lines for chip in chips if chip.display != "text")
        log.append(f"{indent}{header}: {len(names)} labels as expected; {lights - len(wrong)} of {lights} LEDs as "
                   "decoded.")
        problems += [f"{header}: {item}" for item in wrong]
    return problems, lights_read
