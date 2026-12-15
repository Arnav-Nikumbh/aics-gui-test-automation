"""The Distance Calculator view (DistanceCalculatorView, DistanceText, GeodesicDistance) through UI Automation.

Seen on the team PC (2026-12-15, OCT3-NS7700T with the simulator): in tree order the plate "DISTANCE" with its number
("-" before the first measurement) and unit (an empty Label until then), the card "START POINT" with the Edits
(tooltips "Latitude of the start point: -90 to 90 degrees", "Longitude of the start point: -180 to 180 degrees") and
"Use current position", the card "CURRENT POSITION" (Latitude / Longitude values with 8 decimals, unit "°"), then
the Buttons Start, Stop, Continue and the message Label (tooltip = its text once set).
"""

import math
from dataclasses import dataclass

from Frame_Work_AICS2.helpers.tool_view import buttons_named, message_beside, view_items
from Frame_Work_AICS2.helpers.ui_find import is_glyph

VIEW = "Distance Calculator"
LATITUDE_TOOLTIP = "Latitude of the start point: -90 to 90 degrees"
LONGITUDE_TOOLTIP = "Longitude of the start point: -180 to 180 degrees"
USE_POSITION = "Use current position"
START, STOP, CONTINUE = "Start", "Stop", "Continue"
MEASURING, STOPPED = "Measuring", "Stopped"
NO_DISTANCE = "-"

# WGS-84 (GeodesicDistance)
SEMI_MAJOR_AXIS_M = 6378137.0
FLATTENING = 1 / 298.257223563
SEMI_MINOR_AXIS_M = (1 - FLATTENING) * SEMI_MAJOR_AXIS_M


@dataclass
class DistanceState:
    plate: tuple  # (number text, unit text) of the DISTANCE plate
    current: tuple  # (latitude text, longitude text) of the CURRENT POSITION card
    inputs: tuple  # (latitude text, longitude text) of the start point Edits
    inputs_enabled: bool
    buttons: dict  # {name: enabled} for Use current position, Start, Stop, Continue
    message: str
    items: list

    def edits(self):
        return [item for item in self.items if item.kind == "Edit"]

    def button(self, name):
        found = buttons_named(self.items, name)
        return found[0] if found else None


def _labels(items):
    """Shown label texts once each, in tree order (the inner duplicate of a label left out)."""
    names = []
    for item in items:
        if item.kind == "Text" and item.name and not is_glyph(item.name) and (not names or names[-1] != item.name):
            names.append(item.name)
    return names


def read_state(window):
    """The Distance Calculator as it is now."""
    items = view_items(window, VIEW)
    names = _labels(items)
    plate = tuple(names[names.index("DISTANCE") + 1:names.index("START POINT")]) if "DISTANCE" in names else ()
    current = ()
    if "CURRENT POSITION" in names:
        after = names[names.index("CURRENT POSITION") + 1:]
        current = tuple(after[after.index(caption) + 1] for caption in ("Latitude", "Longitude") if caption in after)
    edits = {item.help: item for item in items if item.kind == "Edit"}
    inputs = tuple(edits[tip].value if tip in edits else None for tip in (LATITUDE_TOOLTIP, LONGITUDE_TOOLTIP))
    buttons = {name: found[0].enabled for name in (USE_POSITION, START, STOP, CONTINUE)
               for found in [buttons_named(items, name)] if found}
    continue_button = buttons_named(items, CONTINUE)
    message = message_beside(items, continue_button[0]) if continue_button else None
    return DistanceState(plate if len(plate) == 2 else (plate + ("",))[:2], current, inputs,
                         all(item.enabled for item in edits.values()), buttons, message, items)


def stable_state(window, reads=4):
    """A state read twice in a row with the same plate and current position (a frame may land between the reads of
    a cached read), or the last read after ``reads`` tries."""
    last = read_state(window)
    for _ in range(reads):
        now = read_state(window)
        if (now.plate, now.current) == (last.plate, last.current):
            return now
        last = now
    return last


def geodesic_metres(lat1, lon1, lat2, lon2):
    """Distance on the WGS-84 ellipsoid by Vincenty's inverse method (as GeodesicDistance; 0 for equal points)."""
    a, b, f = SEMI_MAJOR_AXIS_M, SEMI_MINOR_AXIS_M, FLATTENING
    big_l = math.radians(lon2 - lon1)
    u1 = math.atan((1 - f) * math.tan(math.radians(lat1)))
    u2 = math.atan((1 - f) * math.tan(math.radians(lat2)))
    sin_u1, cos_u1, sin_u2, cos_u2 = math.sin(u1), math.cos(u1), math.sin(u2), math.cos(u2)
    lam = big_l
    for _ in range(200):
        sin_lam, cos_lam = math.sin(lam), math.cos(lam)
        sin_sigma = math.hypot(cos_u2 * sin_lam, cos_u1 * sin_u2 - sin_u1 * cos_u2 * cos_lam)
        if sin_sigma == 0:
            return 0.0
        cos_sigma = sin_u1 * sin_u2 + cos_u1 * cos_u2 * cos_lam
        sigma = math.atan2(sin_sigma, cos_sigma)
        sin_alpha = cos_u1 * cos_u2 * sin_lam / sin_sigma
        cos2_alpha = 1 - sin_alpha ** 2
        cos_2sigma_m = cos_sigma - 2 * sin_u1 * sin_u2 / cos2_alpha if cos2_alpha else 0.0
        c = f / 16 * cos2_alpha * (4 + f * (4 - 3 * cos2_alpha))
        previous = lam
        lam = big_l + (1 - c) * f * sin_alpha * (
            sigma + c * sin_sigma * (cos_2sigma_m + c * cos_sigma * (-1 + 2 * cos_2sigma_m ** 2)))
        if abs(lam - previous) < 1e-12:
            break
    u_sq = cos2_alpha * (a * a - b * b) / (b * b)
    big_a = 1 + u_sq / 16384 * (4096 + u_sq * (-768 + u_sq * (320 - 175 * u_sq)))
    big_b = u_sq / 1024 * (256 + u_sq * (-128 + u_sq * (74 - 47 * u_sq)))
    delta = big_b * sin_sigma * (cos_2sigma_m + big_b / 4 * (
        cos_sigma * (-1 + 2 * cos_2sigma_m ** 2)
        - big_b / 6 * cos_2sigma_m * (-3 + 4 * sin_sigma ** 2) * (-3 + 4 * cos_2sigma_m ** 2)))
    return b * big_a * (sigma - delta)


def distance_text(metres):
    """DistanceText.of: (number with 2 decimals, unit) in cm below 1 m, m below 1 km, else km."""
    if metres < 1:
        return f"{metres * 100:.2f}", "cm"
    if metres < 1000:
        return f"{metres:.2f}", "m"
    return f"{metres / 1000:.2f}", "km"


def plate_metres(plate):
    """The plate's distance in metres, or None if it shows no number."""
    try:
        return float(plate[0]) * {"cm": 0.01, "m": 1.0, "km": 1000.0}[plate[1]]
    except (ValueError, KeyError, IndexError):
        return None
