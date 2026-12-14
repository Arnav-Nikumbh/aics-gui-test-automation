"""The firmware checksum Product Info shows (GEN-022, OCT-002): Python copies of aics-core's rule and of the
checksums the simulator holds, so a test can compute the exact value it expects.

aics-core (FirmwareChecksums, Crc32Mpeg2, UpdatePlanner.isAtLeast, FirmwareUpdate.perProcessorFrom):
  - each processor's checksum is read from its descriptor checksum property and shown as 8 upper-case hex digits;
  - Product Info combines them (forProductInfo): software at or after the descriptor's
    capabilities.firmwareUpdate.params.perProcessorFrom (default "0"): all processors combined; older software with
    several processors: the first processor's checksum only; older software with one processor: no checksum row;
  - combined: one checksum = itself; two = low 2 bytes of the XOR of both, then each one's byte-XOR; three = low byte
    of the XOR of all three, then each one's byte-XOR; "NA" if any is not 8 hex digits;
  - versions are compared as decimal numbers made of their first two parts ("1.1" -> 1.1), as isAtLeast does.
aics-sim (SimulatedBootloader, DeviceSimulator): every processor with a bootloader starts with a 4096-byte factory
image, byte i = (i * 7 + bootloader id) & 0xFF, and reports its CRC-32/MPEG-2 in its checksum property.
"""

import re

NOT_AVAILABLE = "NA"
FACTORY_IMAGE_BYTES = 4096
CHECKSUM_PATTERN = re.compile(r"[0-9A-F]{8}")


def crc32_mpeg2(data):
    """CRC-32/MPEG-2: polynomial 0x04C11DB7, start 0xFFFFFFFF, most significant bit first, no final XOR."""
    crc = 0xFFFFFFFF
    for value in data:
        crc ^= value << 24
        for _ in range(8):
            crc = ((crc << 1) ^ 0x04C11DB7) if crc & 0x80000000 else crc << 1
            crc &= 0xFFFFFFFF
    return crc


def simulator_checksums(product):
    """{processor id: checksum text} the simulator reports for ``product`` (descriptor JSON) before any update."""
    found = {}
    for processor in product["identity"]["processors"]:
        image = bytes((index * 7 + processor["bootloaderId"]) & 0xFF for index in range(FACTORY_IMAGE_BYTES))
        found[processor["id"]] = f"{crc32_mpeg2(image):08X}"
    return found


def per_processor_from(product):
    return product.get("capabilities", {}).get("firmwareUpdate", {}).get("params", {}).get("perProcessorFrom", "0")


def is_at_least(version, minimum):
    def number(text):
        parts = text.strip().split(".")
        return float(".".join(parts[:2]))
    return number(version) >= number(minimum)


def is_checksum(text):
    """True for 8 upper-case hexadecimal digits."""
    return bool(text) and CHECKSUM_PATTERN.fullmatch(text) is not None


def _byte_xor(checksum):
    value = 0
    for index in range(0, len(checksum), 2):
        value ^= int(checksum[index:index + 2], 16)
    return value


def combined(checksums):
    """One checksum from several, as v1.3 (FirmwareChecksums.combined)."""
    if not all(checksum and len(checksum) == 8 and re.fullmatch(r"[0-9A-Fa-f]{8}", checksum)
               for checksum in checksums):
        return NOT_AVAILABLE
    if len(checksums) == 1:
        return checksums[0].upper()
    xor_all = 0
    for checksum in checksums:
        xor_all ^= int(checksum, 16)
    if len(checksums) == 2:
        text = f"{xor_all & 0xFFFF:04X}"
    elif len(checksums) == 3:
        text = f"{xor_all & 0xFF:02X}"
    else:
        return NOT_AVAILABLE
    return text + "".join(f"{_byte_xor(checksum):02X}" for checksum in checksums)


def product_info_checksum(product, checksums, software):
    """The "Firmware checksum" Product Info shows (FirmwareChecksums.forProductInfo), or None when it has no such
    row. ``checksums``: {processor id: checksum} or a list in descriptor order."""
    if isinstance(checksums, dict):
        checksums = [checksums[processor["id"]] for processor in product["identity"]["processors"]]
    if not checksums:
        return NOT_AVAILABLE
    if is_at_least(software, per_processor_from(product)):
        return combined(checksums)
    if len(checksums) == 1:
        return None
    return combined(checksums[:1])
