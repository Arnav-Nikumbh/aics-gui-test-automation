"""Read the Diagnostic View's Filter Source LEDs as one 32-bit INS_STS, for a test to compare with the INS_STS a packet carries.

Run on an open Diagnostic View, it finds the LEDs whose help texts helpers/ins_status.py lists, reads their colours from
the screen (helpers/diagnostic_view.py) and turns them into one word in the layout of the INS Status Flag table
(docs/ins_status_flag.png), in two parts:
- bits 0..27 (ins_status.TABLE): one LED per bit, a green LED sets its bit, a grey LED leaves it clear;
- bits 28..31 (ins_status.VERTICAL_SPEED): not one bit per LED. The one green Vertical Speed LED gives the code in bits
  31..30 (Inertial 00, GNSS 01, Barometer 10, External 11); bits 28 and 29 are reserved and stay 0.
The word is returned; the comparison with the packet's INS_STS is the test's (in the bits the view has LEDs for:
``SHOWN_MASK``):

    word, problems = ins_status_from_view(window, pane)    # one call: find the LEDs and read them

    leds = find_leds(window, pane)                          # or find them once, after the view is opened ...
    word, problems = read_ins_status(window, leds)          # ... and read them for every packet (finding takes long)

    equal = not problems and (word ^ packet_ins_status) & SHOWN_MASK == 0

``problems`` is ``[(LED help text, what was seen)]`` for every LED that cannot be read as a bit: not found, a colour that
is neither green nor grey, or not exactly one green Vertical Speed LED. Such a LED adds nothing to the word, so with a
problem the word cannot be trusted.

Example (the picture's): the packet carries 0x21040884; the view shows Position Inertial, Attitude Inertial, Heading
External, Horizontal Speed Inertial, Altitude Inertial and Vertical Speed Inertial green, which reads back as 0x01040884:
equal in every bit the view shows; bit 29 (reserved) has no LED.

The view has no LED for the reserved bits 3, 4, 8, 9, 15, 19, 20, 21, 26, 27, 28 and 29: they stay 0 in the returned word
and are left out of the comparison (``HIDDEN_BITS``).
"""

from Frame_Work_PLX3N.helpers import diagnostic_view, ins_status


LEDS = tuple(ins_status.FILTER_BITS) + tuple(ins_status.VERTICAL_SPEED_LEDS)  # the help texts it looks for
VERTICAL_SPEED_MASK = 0b11 << ins_status.VERTICAL_SPEED_SHIFT
# the bits the view has LEDs for: those of bits 0..27 with a LED, and the Vertical Speed code (bits 31..30)
SHOWN_MASK = sum(1 << bit for bit in ins_status.FILTER_BITS.values()) | VERTICAL_SPEED_MASK
SHOWN_BITS = bin(SHOWN_MASK).count("1")
HIDDEN_BITS = tuple(bit for bit in range(32) if not (SHOWN_MASK >> bit) & 1)


def find_leds(window, pane):
    """The LEDs of the open Diagnostic View ``pane`` whose help texts ins_status.py lists (a ``diagnostic_view.Located``).

    Raises LookupError if none is found or one lies outside the GUI window. A LED that is not found is reported by
    ``read_ins_status`` as a problem.
    """
    return diagnostic_view.locate(window, pane, LEDS)


def read_ins_status(window, leds):
    """``(word, problems)``: grab the screen once and turn the colours of the found LEDs into the INS_STS they show."""
    return word_of(diagnostic_view.read(window, leds))


def ins_status_from_view(window, pane):
    """``(word, problems)`` of the open Diagnostic View ``pane``: ``find_leds`` and ``read_ins_status`` in one call."""
    return read_ins_status(window, find_leds(window, pane))


def word_of(colours):
    """``(word, problems)``: the INS_STS that ``{LED help text: colour}`` shows (see the module docstring)."""
    word, problems = 0, []
    # bits 0..27: one LED per bit, green = 1, grey = 0
    for led, bit in ins_status.FILTER_BITS.items():
        colour = colours.get(led, "not found")
        if colour == "green":
            word |= 1 << bit
        elif colour != "grey":
            problems.append((led, colour))
    # bits 28..31: the one green Vertical Speed LED gives the code in bits 31..30; bits 28 and 29 (reserved) stay 0
    vertical = {led: colours.get(led, "not found") for led in ins_status.VERTICAL_SPEED_LEDS}
    problems += [(led, colour) for led, colour in vertical.items() if colour not in ("green", "grey")]
    green = [led for led, colour in vertical.items() if colour == "green"]
    if len(green) == 1:
        word |= ins_status.VERTICAL_SPEED_LEDS[green[0]] << ins_status.VERTICAL_SPEED_SHIFT
    else:
        problems.append(("Vertical Speed", f"{len(green)} LEDs green instead of one {green or ''}".rstrip()))
    return word, problems


def differences(packet, view):
    """``[(what, packet's value, view's value)]`` for everything the view shows where the two words differ: a bit of bits
    0..27 (``"bit 11 Heading External"``, ``"1"``, ``"0"``), or the Vertical Speed code (``"bits 31..30 Vertical Speed"``,
    ``"01 GNSS"``, ``"10 Barometer"``)."""
    differ = (packet ^ view) & SHOWN_MASK
    result = [
        (f"bit {bit} {parameter} {source}", str((packet >> bit) & 1), str((view >> bit) & 1))
        for bit, parameter, source, _ in ins_status.TABLE
        if (differ >> bit) & 1
    ]
    if differ & VERTICAL_SPEED_MASK:
        result.append((
            "bits 31..30 Vertical Speed",
            f"{ins_status.vertical_speed_code(packet):02b} {ins_status.vertical_speed(packet)}",
            f"{ins_status.vertical_speed_code(view):02b} {ins_status.vertical_speed(view)}",
        ))
    return result


def hidden_set(packet):
    """The bits set in the packet's INS_STS that the view has no LED for (not compared)."""
    hidden = [f"bit {bit} {parameter} {source}" for bit, parameter, source, _ in ins_status.TABLE if bit in HIDDEN_BITS and (packet >> bit) & 1]
    return hidden + [f"bit {bit} Vertical Speed Reserved" for bit in ins_status.VERTICAL_SPEED_RESERVED_BITS if (packet >> bit) & 1]
