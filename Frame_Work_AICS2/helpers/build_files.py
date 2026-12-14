"""Files built into the AICS v2 that runs: the device description files inside the aics-core jar.

run-app.ps1 writes the class path it starts AICS with to ``%TEMP%\\aics-app.cp`` at every start; the aics-core entry
of it (the jar in the local Maven repository, or a classes folder) holds ``descriptors/``. Reading the files from
there means a test compares the screen with exactly what AICS loaded, not with a copy that may differ.
"""

import hashlib
import json
import re
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

CLASS_PATH_FILE = Path(tempfile.gettempdir()) / "aics-app.cp"  # written by run-app.ps1 at every start


def aics_core_source():
    """The aics-core jar or classes folder on the class path of the last AICS start, as a Path."""
    entries = [entry for entry in CLASS_PATH_FILE.read_text(encoding="utf-8").strip().split(";")
               if re.search(r"aics-core", entry)]
    if len(entries) != 1:
        raise RuntimeError(f"{len(entries)} aics-core entries in {CLASS_PATH_FILE}: {entries}")
    return Path(entries[0])


def read_build_file(name):
    """Bytes of a file inside aics-core, e.g. ``descriptors/index.json``."""
    source = aics_core_source()
    if source.is_dir():
        return (source / name).read_bytes()
    with zipfile.ZipFile(source) as jar:
        return jar.read(name)


def describe_source():
    """Where the files are read from, with its modification time, for a test log."""
    source = aics_core_source()
    return f"{source} (modified {datetime.fromtimestamp(source.stat().st_mtime):%Y-%m-%d %H:%M:%S})"


def product_files():
    """File names of the product descriptors, in the order of descriptors/index.json."""
    return json.loads(read_build_file("descriptors/index.json"))["products"]


def descriptor(file_name):
    """(parsed JSON, raw bytes) of one product descriptor file."""
    content = read_build_file(f"descriptors/products/{file_name}")
    return json.loads(content), content


def products():
    """{product name: parsed descriptor} in index.json order."""
    found = {}
    for file_name in product_files():
        parsed, _ = descriptor(file_name)
        found[parsed["identity"]["name"]] = parsed
    return found


def descriptor_versions():
    """{product name: (descriptorVersion, first 12 hex characters of the file's SHA-256)} in index.json order."""
    found = {}
    for file_name in product_files():
        parsed, content = descriptor(file_name)
        found[parsed["identity"]["name"]] = (parsed.get("descriptorVersion", "?"),
                                             hashlib.sha256(content).hexdigest()[:12])
    return found


def common(file_name):
    """A parsed file of descriptors/common/, e.g. ``status_words.json``."""
    return json.loads(read_build_file(f"descriptors/common/{file_name}"))
