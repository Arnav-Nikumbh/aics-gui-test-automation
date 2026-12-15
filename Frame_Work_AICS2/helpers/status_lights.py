"""Colour of a status LED chip, read from the screen (the LED is a JavaFX Circle: UIA does not show it).

A chip is "● Name": the LED (radius 6) stands 6 px left of the name's label (StatusRow). The pixels in a strip left
of the label are compared with the LED colours of both themes (theme-dark.css / theme-light.css: -aics-ok,
-aics-caution, -aics-failure, -aics-not-available); the colour most pixels are close to wins. The window must be in
front and the chip on screen (not scrolled away or covered).
"""

from PIL import ImageGrab

from Frame_Work_AICS2.helpers.ui_find import find, labels, snapshot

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
