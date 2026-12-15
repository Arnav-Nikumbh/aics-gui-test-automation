"""AICS v2's saved settings (AppSettings.java): Java Preferences node com/aeronsystems/aics, which Java keeps on
Windows under HKCU\\Software\\JavaSoft\\Prefs\\com\\aeronsystems\\aics.

Java writes names and values with "/" before each upper-case letter (WindowsPreferences), so the key "sidebarCollapsed"
is the registry value "sidebar/Collapsed" and the theme "DARK" is stored as "/D/A/R/K". AICS saves the theme and the
sidebar state the moment they change (with a flush). Tests that change one read its raw registry value first and put
exactly that back at the end (``restore``), deleting the value if it was not there.
"""

import winreg

PREFS_KEY = r"Software\JavaSoft\Prefs\com\aeronsystems\aics"
THEME = "theme"
SIDEBAR_COLLAPSED = "sidebar/Collapsed"
ANGLE_UNIT = "angle/Unit"  # "/D/E/G/R/E/E/S" or "/R/A/D/I/A/N/S"; none means degrees
ONLINE_MAP = "online/Map"  # key onlineMap: "true" / "false"; no value means on (AppSettings.loadOnlineMap)


LAST_BAUD_KEY = PREFS_KEY + r"\last/Baud"  # sub-node lastBaud: the baud rate each port last connected at


def java_name(name):
    """The registry form of a Java key or value: "/" before each upper-case letter ("COM10" -> "/C/O/M10")."""
    return "".join("/" + character if character.isupper() else character for character in name)


def last_baud(port):
    """The baud rate AICS remembers for ``port`` (AppSettings.loadLastBaud: tried first at the next connect), or 0."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, LAST_BAUD_KEY) as key:
            return int(java_value(winreg.QueryValueEx(key, java_name(port))[0]))
    except (FileNotFoundError, ValueError):
        return 0


def read_raw(name):
    """The registry string of ``name``, or None if it is not stored (AICS then uses its default)."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, PREFS_KEY) as key:
            return winreg.QueryValueEx(key, name)[0]
    except FileNotFoundError:
        return None


def java_value(raw):
    """The Java value of a registry string ("/D/A/R/K" -> "DARK"); None stays None."""
    if raw is None:
        return None
    return raw.replace("/", "")


def restore(name, raw):
    """Put ``name`` back to ``raw`` (None: delete the value). Return True if the registry now holds ``raw``."""
    if read_raw(name) == raw:
        return True
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, PREFS_KEY) as key:
        if raw is None:
            try:
                winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass
        else:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, raw)
    return read_raw(name) == raw
