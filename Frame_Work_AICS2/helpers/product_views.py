"""Which views a connected product offers, and the check that every view opens accordingly (GEN-010, OCT-003).

A view is locked when its capability (view_catalog.VIEW_CAPABILITY) is missing from the product's descriptor,
disabled, or limited by minSw / maxSw to other software versions (ProductDescriptor.Capability.isAvailableOn,
SwVersion.isWithin: both limits inclusive). Locked: the sidebar tooltip's last line and the view window say
"Not available on <product> with firmware <software>." and the window shows "<view> is not available".
"""

import time

from Frame_Work_AICS2.helpers.ui_find import find, snapshot, wait_until
from Frame_Work_AICS2.helpers.view_catalog import VIEW_CAPABILITY, VIEW_TITLES
from Frame_Work_AICS2.helpers.views import (
    SLOW_VIEW_NOTE_AFTER, SLOW_VIEW_OPEN_TIMEOUT, VIEW_OPEN_TIMEOUT, close_all_views, open_view, window_texts,
)

CONTENT_TIMEOUT = 5  # s: from the view window being seen to its content (or reason) being shown
PLANNED = "Planned for milestone"


def version(text):
    """SwVersion as a tuple of numbers ("1.1" -> (1, 1)); missing parts count as 0 when compared."""
    return tuple(int(part) for part in text.split("."))


def at_least(software, limit):
    a, b = version(software), version(limit)
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) >= b + (0,) * (width - len(b))


def capability_available(product, capability, software):
    """True if the product (descriptor JSON) offers ``capability`` at ``software``."""
    found = product.get("capabilities", {}).get(capability)
    if not found or not found.get("enabled", False):
        return False
    minimum, maximum = found.get("minSw"), found.get("maxSw")
    if minimum and not at_least(software, minimum):
        return False
    return not maximum or at_least(maximum, software)


def locked_views(product, software):
    """{view: reason} of the views the product does not offer at ``software``."""
    name = product["identity"]["name"]
    return {view: f"Not available on {name} with firmware {software}."
            for view, capability in VIEW_CAPABILITY.items()
            if not capability_available(product, capability, software)}


def unavailable_title(view):
    return f"{view} is not available"


def sidebar_tooltips(window):
    """{view title: its sidebar button's tooltip} (title, description and, for a locked view, the reason)."""
    return {item.name: item.help for item in find(snapshot(window), control_type="Button") if item.name in VIEW_TITLES}


def check_view(window, view, reason, tooltip, before):
    """Check one view: its sidebar ``tooltip`` ends with ``reason`` (None: only title and description); open it from
    the sidebar and wait for "<view> is not available" with ``reason``, or (reason None) for content of its own (texts
    not in ``before``, the main window's texts before, and no "not available" or "Planned for milestone" text); close
    it. Return {"tooltip": lines, "tooltip_problems": [...], "view_problems": [...], "shown": the window's own texts,
    "seconds": open + content + close, or None if the window was not seen, "observation": text or None}."""
    lines = tooltip.split("\n")
    result = {"tooltip": lines, "tooltip_problems": [], "view_problems": [], "shown": [], "seconds": None,
              "observation": None}
    if reason is not None and lines[-1] != reason:
        result["tooltip_problems"].append(f"{view}: tooltip ends with \"{lines[-1]}\", not \"{reason}\"")
    elif reason is None and len(lines) != 2:
        result["tooltip_problems"].append(
            f"{view}: tooltip has {len(lines)} lines {lines} (title and description expected)")

    start = time.monotonic()
    opened_in = open_view(window, view)
    limit = SLOW_VIEW_OPEN_TIMEOUT if view == "Logging & CSV Export" else VIEW_OPEN_TIMEOUT
    if opened_in is None or opened_in > limit:
        result["view_problems"].append(f"{view}: window not seen within {limit} s")
        close_all_views(window)
        return result
    if view == "Logging & CSV Export" and opened_in > SLOW_VIEW_NOTE_AFTER:
        result["observation"] = (f"{view}'s window was seen {opened_in:.1f} s after the click (over "
                                 f"{SLOW_VIEW_NOTE_AFTER} s: the slow UIA reads with this view open, likely AICS defect)")
    if reason is not None:
        shown = wait_until(lambda: {unavailable_title(view), reason} <= set(window_texts(window)), CONTENT_TIMEOUT)
        result["shown"] = [t for t in window_texts(window) if t not in before]
        if not shown:
            result["view_problems"].append(f"{view}: \"{unavailable_title(view)}\" / \"{reason}\" not shown; texts "
                                           f"{result['shown']}")
    else:
        def has_content():
            own = [t for t in window_texts(window) if t not in before and t != view]
            return own and not any(t.endswith(" is not available") or t.startswith("Not available on")
                                   or t.startswith(PLANNED) for t in own)
        shown = wait_until(has_content, CONTENT_TIMEOUT)
        result["shown"] = [t for t in window_texts(window) if t not in before and t != view]
        if not shown:
            result["view_problems"].append(f"{view}: no content of its own, or a \"not available\" / \"planned\" "
                                           f"text: {result['shown'][:12]}")
    result["seconds"] = time.monotonic() - start
    if not close_all_views(window):
        result["view_problems"].append(f"{view}: its window did not close")
    return result


def check_views(window, product, software, log, per_view=None):
    """Read every sidebar tooltip, then check each view with ``check_view`` (locked or not as the descriptor says).
    Return named checks; readable lines go to ``log``. If ``per_view`` is a dict, it gets {view: {"tooltip": lines,
    "problems": [...], "shown": the window's own texts}} for a test that checks single views by name (OCT-003)."""
    name = product["identity"]["name"]
    locked = locked_views(product, software)
    log.append(f"{name} (software {software}): views locked by its descriptor: {locked or 'none'}.")
    tooltips = sidebar_tooltips(window)
    before = set(window_texts(window))
    results = {view: check_view(window, view, locked.get(view), tooltips.get(view, ""), before)
               for view in VIEW_TITLES}
    bad_tooltips = [problem for result in results.values() for problem in result["tooltip_problems"]]
    bad_views = [problem for result in results.values() for problem in result["view_problems"]]
    timings = [f"{view} {result['seconds']:.1f} s" for view, result in results.items() if result["seconds"] is not None]
    log.append(f"{name}: views opened and closed (open + content + close): {', '.join(timings)}.")
    log += [f"{name}: observation (not failed): {result['observation']}." for result in results.values()
            if result["observation"]]
    if bad_tooltips:
        log.append(f"{name}: tooltip problems: " + "; ".join(bad_tooltips) + ".")
    if bad_views:
        log.append(f"{name}: view problems: " + "; ".join(bad_views) + ".")
    if per_view is not None:
        per_view.update({view: {"tooltip": result["tooltip"], "shown": result["shown"],
                                "problems": result["tooltip_problems"] + result["view_problems"]}
                         for view, result in results.items()})
    return {
        f"{name}: every sidebar tooltip ends with the reason for exactly the locked views {sorted(locked)}":
            not bad_tooltips,
        f"{name}: every view opens; the locked ones show \"<view> is not available\" and the reason, the others "
        "show content of their own": not bad_views,
    }
