"""The Product Info view of AICS v2 (ProductInfoView.java): the MODEL plate and the identity rows.

The view shows "MODEL" with the product name (or "Not supported in this version"), then one row per value: "Serial
number", "Part ID", "Hardware version", "Software version" and, when the firmware was read, "Firmware checksum"; with
"NA" as checksum the note CHECKSUM_NOTE follows. Each row is two labels, name then value, so a value is the label that
follows its name in the tree. Without a device the view shows "No device connected".
"""

import time

from Frame_Work_AICS2.helpers.ui_find import labels, snapshot, wait_until
from Frame_Work_AICS2.helpers.views import VIEW_OPEN_TIMEOUT, close_all_views, open_view

VIEW = "Product Info"
MODEL = "MODEL"
ROW_NAMES = ("Serial number", "Part ID", "Hardware version", "Software version", "Firmware checksum")
CHECKSUM_NOTE = "The firmware checksum could not be read from the device."
NOT_SUPPORTED = "Not supported in this version"
READ_TIMEOUT = 5  # s: from the view window being shown to its rows being read
CHECKSUM_TIMEOUT = 5  # s: from the rows being shown to the "Firmware checksum" row (read just after the product)
CHECKSUM = "Firmware checksum"
PART_ID_SUFFIX = "-SIM"  # the simulator's Part ID is "<product>-SIM" (SimulatorMain)
NOT_AVAILABLE = "NA"


def read_product_info(window):
    """{"MODEL": ..., "<row name>": value, ...} of the open Product Info view, plus "note": True if CHECKSUM_NOTE is
    shown. Values are the label after the name; a name not shown is left out."""
    names = [name for name, _ in labels(snapshot(window))]
    values = {}
    for key in (MODEL,) + ROW_NAMES:
        if key in names and names.index(key) + 1 < len(names):
            values[key] = names[names.index(key) + 1]
    values["note"] = CHECKSUM_NOTE in names
    return values


def wait_for_product_info(window):
    """Wait until the open Product Info view shows its serial number row; return read_product_info (maybe partial)."""
    wait_until(lambda: "Serial number" in read_product_info(window), READ_TIMEOUT)
    return read_product_info(window)


def identity_checks(window, name, serial, software, checksum, log, label=None):
    """Open Product Info from the sidebar, read it (waiting up to CHECKSUM_TIMEOUT for the checksum row) and close it.
    Return named checks that it shows MODEL ``name``, ``serial``, Part ID "<name>-SIM" (simulator), ``software`` and
    the firmware checksum ``checksum``: None = no checksum row (it is not shown), "NA" = "NA" with CHECKSUM_NOTE,
    otherwise exactly that text and no note. ``label`` prefixes the check names (default ``name``)."""
    label = label or name
    opened_in = open_view(window, VIEW)
    info, waited = {}, None
    if opened_in is not None:
        wait_for_product_info(window)
        start = time.monotonic()
        shown = wait_until(lambda: CHECKSUM in read_product_info(window), CHECKSUM_TIMEOUT)
        waited = time.monotonic() - start if shown else None
        info = read_product_info(window)
    close_all_views(window)
    log.append(f"{label}: {VIEW} " + (f"opened in {opened_in:.1f} s" if opened_in is not None
                                     else f"not open within {VIEW_OPEN_TIMEOUT} s")
               + (f", checksum row {waited:.1f} s after the other rows" if waited is not None else "")
               + f"; it shows {info}.")
    checks = {
        f"{label}: {VIEW} shows MODEL \"{name}\"": info.get(MODEL) == name,
        f"{label}: Serial number is \"{serial}\"": info.get("Serial number") == serial,
        f"{label}: Part ID is \"{name}{PART_ID_SUFFIX}\"": info.get("Part ID") == name + PART_ID_SUFFIX,
        f"{label}: Software version is \"{software}\"": info.get("Software version") == software,
    }
    if checksum is None:
        checks[f"{label}: no {CHECKSUM} row (within {CHECKSUM_TIMEOUT} s)"] = (
            opened_in is not None and CHECKSUM not in info)
    elif checksum == NOT_AVAILABLE:
        checks[f"{label}: {CHECKSUM} is \"NA\" with \"{CHECKSUM_NOTE}\""] = (
            info.get(CHECKSUM) == NOT_AVAILABLE and info.get("note") is True)
    else:
        checks[f"{label}: {CHECKSUM} is \"{checksum}\", without the \"could not be read\" note"] = (
            info.get(CHECKSUM) == checksum and info.get("note") is False)
    return checks
