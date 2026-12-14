"""Where AICS v2 is on this PC, and the version the tests expect.

Set AICS2_ROOT once: the AICS v2 folder that holds run-app.ps1, already built with ``.\\run-app.ps1 -Build``.
EXPECTED_VERSION is the version the window title and the top bar must show; change it when a new version is
tested.
"""

from pathlib import Path

AICS2_ROOT = r"C:\AICS2\java"  # the folder with run-app.ps1, e.g. r"C:\Users\<you>\Projects\aics"
EXPECTED_VERSION = "2.0.0-M1"
APP_NAME = "Aeron INS Connect Suite"


def get_aics2_root():
    """Return the AICS v2 folder; RuntimeError with the reason if it is not set or has no run-app.ps1."""
    if not AICS2_ROOT:
        raise RuntimeError("AICS2_ROOT is not set in Frame_Work_AICS2/helpers/app_config.py.")
    root = Path(AICS2_ROOT)
    if not (root / "run-app.ps1").is_file():
        raise RuntimeError(f"run-app.ps1 not found in {root} (AICS2_ROOT in app_config.py).")
    return root
