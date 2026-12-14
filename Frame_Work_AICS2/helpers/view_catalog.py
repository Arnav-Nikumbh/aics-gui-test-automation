"""The views of AICS v2 and their sidebar sections, in sidebar order (from the app's ViewCatalog.java)."""

SECTIONS = ("MONITOR", "DIAGNOSE", "CONFIGURE", "CALIBRATE", "TOOLS", "MAINTAIN")

VIEWS = (  # (title, section)
    ("Cockpit", "MONITOR"),
    ("Heading", "MONITOR"),
    ("Velocity", "MONITOR"),
    ("Altitude", "MONITOR"),
    ("Position", "MONITOR"),
    ("Map", "MONITOR"),
    ("GNSS", "MONITOR"),
    ("ECEF & Quaternion", "MONITOR"),
    ("IMU", "MONITOR"),
    ("Pure Inertial", "MONITOR"),
    ("Raw Data", "MONITOR"),
    ("Diagnostics", "DIAGNOSE"),
    ("Health Byte Decoder", "DIAGNOSE"),
    ("Configuration", "CONFIGURE"),
    ("Magnetic Calibration", "CALIBRATE"),
    ("URFR (Orientation)", "CALIBRATE"),
    ("Harmonisation", "CALIBRATE"),
    ("External Aiding Simulator", "TOOLS"),
    ("Distance Calculator", "TOOLS"),
    ("Logging & CSV Export", "TOOLS"),
    ("Product Info", "MAINTAIN"),
    ("Firmware Update", "MAINTAIN"),
)

VIEW_TITLES = tuple(title for title, _ in VIEWS)

# Views that open without a connected device (needsConnection false in ViewCatalog.java). Every other view is locked
# until a device connects.
NO_DEVICE_VIEWS = ("Health Byte Decoder", "Logging & CSV Export", "Firmware Update")

# The descriptor capability each view needs (ViewCatalog.java, 6th argument of add(); None: none). A view whose
# capability the connected product lacks, has disabled, or limits to other software versions (minSw / maxSw) opens
# with "Not available on <product> with firmware <x.y>." (ViewCatalog.unavailableReason).
VIEW_CAPABILITY = {
    "Position": "positionViews",
    "Map": "positionViews",
    "GNSS": "gnssView",
    "Pure Inertial": "pureInertialView",
    "Magnetic Calibration": "magCalibration",
    "URFR (Orientation)": "urfr",
    "Harmonisation": "harmonisation",
    "Distance Calculator": "positionViews",
}
