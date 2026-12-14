"""Named checks for the report (same output as Frame_Work_PLX3N's connection_checks.report_checks)."""

import time


def report_checks(checks, details):
    """Return ``(all_passed, text)`` for named checks plus the values read."""
    stamp = time.strftime("%H:%M:%S")
    lines = [f"[{stamp}] {detail}" for detail in details]
    lines.extend(
        f"[{stamp}] CHECK {'PASS' if passed else 'FAIL'}: {name}"
        for name, passed in checks.items()
    )
    text = "\n".join(lines)
    print(text)
    return all(checks.values()), text
