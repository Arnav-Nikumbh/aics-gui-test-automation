"""GEN-030: GNSS view against Raw Data.

The setup, the watch of 5 new lines of each message, the checks and the history rule are in helpers/view_vs_raw.py.
The view (GnssView) is sensor cards; captions repeat between cards and with status texts, so every field names its
card:
  - STATUS: one row per GNSS status item the product's status word has (Fix type, Satellites, Fix, Dual antenna fix,
    Corrections, Jamming, Spoofing), each showing the item's text (status_model.decode of GPS_PARA's GNSS status word);
  - POSITION: Latitude, Longitude ("°", 8 decimals), Altitude, Undulation ("m", 2) from GPS_PARA (0xA2A4);
  - DILUTION OF PRECISION: PDOP, HDOP, GDOP (no unit, 2) from GPS_PARA, and VDOP from EXTD_GPS_PARA (0xA2A8);
  - ACCURACY (Horizontal, Vertical "m", Speed "m/s") and GNSS VELOCITY (North, East, Down "m/s"), all 2 decimals,
    from EXTD_GPS_PARA.
A product shows only what it sends (LivePage: values of quantities it does not deliver and status items it does not
have are left out, and so are cards left empty). The fields and the texts that must be absent come from the
descriptors: OCT3-NS7700T has Fix type, Satellites, Fix and Dual antenna fix, no EXTD_GPS_PARA, so no Corrections,
Jamming, Spoofing, VDOP, ACCURACY or GNSS VELOCITY; PLX3-N has Corrections, Jamming and Spoofing instead of Dual antenna
fix, and EXTD_GPS_PARA.
Steps: OCT3-NS7700T as every live view, then the absent texts; then (extra) the views are closed, Disconnect, the
simulator restarted for PLX3-N, Connect, GNSS and Raw Data tiled again and the same watch and checks for PLX3-N's
fields (GPS_PARA and EXTD_GPS_PARA lines), then its absent texts.
"""

import sys
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.binary_frames import message_definitions
from Frame_Work_AICS2.helpers.status_model import ProductStatus
from Frame_Work_AICS2.helpers.view_vs_raw import (
    DEGREES, EXTD_GPS_PARA, FRAMES, GPS_PARA, NO_UNIT, PRODUCT, SHOW_LIMIT, Spec, frame_checks, number,
    open_side_by_side, status_text, switch_product, run, watch,
)
from Frame_Work_AICS2.helpers.views import window_texts

VIEW = "GNSS"
SECOND_PRODUCT = "PLX3-N"
STATUS, POSITION, DOP, ACCURACY, VELOCITY = (
    "STATUS", "POSITION", "DILUTION OF PRECISION", "ACCURACY", "GNSS VELOCITY")
STATUS_ITEMS = (("Fix type", "gps.fixType"), ("Satellites", "gps.sats"), ("Fix", "gps.fix"),
                ("Dual antenna fix", "gps.dualAnt"), ("Corrections", "gps.diffCorr"), ("Jamming", "gps.jamming"),
                ("Spoofing", "gps.spoofing"))  # GnssView.statusCard, in display order


def status_keys(product):
    return {item.key for items in ProductStatus(product).words.values() for item in items}


def extended(product):
    return EXTD_GPS_PARA in message_definitions(product)


def gnss_fields(product):
    """The GNSS view's fields for ``product``, card by card."""
    keys = status_keys(product)
    fields = [status_text(caption, GPS_PARA, product, key, card=STATUS) for caption, key in STATUS_ITEMS
              if key in keys]
    fields += [number("Latitude", GPS_PARA, "gnss.lat", DEGREES, 8, card=POSITION),
               number("Longitude", GPS_PARA, "gnss.lon", DEGREES, 8, card=POSITION),
               number("Altitude", GPS_PARA, "gnss.alt", "m", 2, card=POSITION),
               number("Undulation", GPS_PARA, "gnss.undulation", "m", 2, card=POSITION)]
    dops = ["PDOP", "HDOP"] + (["VDOP"] if extended(product) else []) + ["GDOP"]
    fields += [number(name, EXTD_GPS_PARA if name == "VDOP" else GPS_PARA, f"gnss.{name.lower()}", NO_UNIT, 2,
                      card=DOP) for name in dops]
    if extended(product):
        fields += [number("Horizontal", EXTD_GPS_PARA, "gnss.hAcc", "m", 2, card=ACCURACY),
                   number("Vertical", EXTD_GPS_PARA, "gnss.vAcc", "m", 2, card=ACCURACY),
                   number("Speed", EXTD_GPS_PARA, "gnss.sAcc", "m/s", 2, card=ACCURACY)]
        fields += [number(name, EXTD_GPS_PARA, f"gnss.v{name[0].lower()}", "m/s", 2, card=VELOCITY)
                   for name in ("North", "East", "Down")]
    return fields


def absent_texts(product):
    """Captions and card titles the GNSS view must not show for ``product``."""
    keys = status_keys(product)
    texts = [caption for caption, key in STATUS_ITEMS if key not in keys]
    if not extended(product):
        texts += ["VDOP", ACCURACY, VELOCITY]
    return texts


def check_absent(window, product, log, checks):
    texts = window_texts(window)
    absent = absent_texts(product)
    shown = [text for text in absent if text in texts]
    cards = [title for title in (STATUS, POSITION, DOP, ACCURACY, VELOCITY) if title in texts]
    log.append(f"{product}: GNSS cards shown: {cards}; must be absent: {absent}; shown of these: {shown or 'none'}.")
    checks[f"{product}: the GNSS view does not show {', '.join(absent)}"] = not shown


def extra(window, log, checks):
    check_absent(window, PRODUCT, log, checks)

    switch_product(window, SECOND_PRODUCT, log)
    side_by_side = open_side_by_side(window, VIEW, log)
    checks[f"{SECOND_PRODUCT}: {VIEW} and Raw Data open side by side again"] = side_by_side
    fields = gnss_fields(SECOND_PRODUCT)
    definitions = message_definitions(SECOND_PRODUCT)
    results = watch(window, VIEW, fields, definitions, log)
    second = {}
    frame_checks(VIEW, fields, definitions, results, log, second)
    checks.update({f"{SECOND_PRODUCT}: {name}": passed for name, passed in second.items()})
    check_absent(window, SECOND_PRODUCT, log, checks)


SPEC = Spec(
    "GEN-030",
    "GNSS view against Raw Data",
    VIEW,
    gnss_fields(PRODUCT),
    f"For {FRAMES} new GPS_PARA frames, STATUS (the product's GNSS status items: Fix type, Satellites, Fix, Dual "
    "antenna fix / Corrections, Jamming, Spoofing), POSITION (Latitude, Longitude 8 decimals, Altitude, Undulation) "
    f"and DILUTION OF PRECISION (PDOP, HDOP, GDOP) match the frame within {SHOW_LIMIT:g} s of the line, on "
    f"{PRODUCT} and on {SECOND_PRODUCT}; VDOP, ACCURACY and GNSS VELOCITY (EXTD_GPS_PARA) are shown and match only on "
    f"{SECOND_PRODUCT}; status items a product does not have are not shown.",
    extra=extra,
)

if __name__ == "__main__":
    raise SystemExit(run(SPEC))
