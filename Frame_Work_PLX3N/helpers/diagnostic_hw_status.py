"""Read the Diagnostic View's health LEDs and reset flag as one 32-bit HW_STS, for a test to compare with the HW_STS a packet carries.

The hardware status twin of helpers/diagnostic_ins_status.py. Run on an open Diagnostic View, it finds the LEDs whose help
texts helpers/hw_status.py lists and the reset flag field, reads them from the screen (helpers/diagnostic_view.py) and
turns them into one word in the layout of the Hardware Health Status Flag table (docs/hw_status_flag.png):
- a health LED: red = its bit set (not OK), green = clear;
- the reset flag text (bit 14): "WDT Reset" = set, "PWR Reset" = clear.
The word is returned; the comparison with the packet's HW_STS is the test's (in the bits the view shows: ``SHOWN_MASK``):

    word, problems = hw_status_from_view(window, pane)     # one call: find the LEDs and read them

    leds = find_leds(window, pane)                          # or find them once, after the view is opened ...
    word, problems = read_hw_status(window, leds)           # ... and read them for every packet (finding takes long)

    equal = not problems and (word ^ packet_hw_status) & SHOWN_MASK == 0

``problems`` is ``[(help text, what was seen)]`` for every indicator that cannot be read as a bit: not found, a LED that is
neither red nor green (grey: the GUI does not drive it), or a reset flag text other than the two above. Such an indicator
adds nothing to the word, so with a problem the word cannot be trusted.

Example (the real run of 2026-11-06): the packet carries 0x00C00001; the view shows GPS red, every other health LED green
and "PWR Reset", which reads back as 0x00000001: equal in every bit the view shows; bits 22 and 23 have no LED here (see
helpers/hw_status.py).
"""

from Frame_Work_PLX3N.helpers import diagnostic_view, hw_status


LEDS = tuple(hw_status.HEALTH_BITS)  # the help texts it looks for (and the reset flag field)
# the bits the view shows: those with a health LED, and the Reset Flag (bit 14)
SHOWN_MASK = sum(1 << bit for bit in hw_status.HEALTH_BITS.values()) | (1 << hw_status.RESET_FLAG_BIT)
SHOWN_BITS = bin(SHOWN_MASK).count("1")
HIDDEN_BITS = tuple(bit for bit in range(32) if not (SHOWN_MASK >> bit) & 1)


def find_leds(window, pane):
    """The health LEDs of the open Diagnostic View ``pane`` that hw_status.py lists, and its reset flag field.

    Raises LookupError if no LED is found or one lies outside the GUI window. A LED that is not found is reported by
    ``read_hw_status`` as a problem.
    """
    return diagnostic_view.locate(window, pane, LEDS, reset_flag=True)


def read_hw_status(window, leds):
    """``(word, problems)``: grab the screen once and turn the found LEDs and the reset flag into the HW_STS they show."""
    return word_of(diagnostic_view.read(window, leds))


def hw_status_from_view(window, pane):
    """``(word, problems)`` of the open Diagnostic View ``pane``: ``find_leds`` and ``read_hw_status`` in one call."""
    return read_hw_status(window, find_leds(window, pane))


def word_of(colours):
    """``(word, problems)``: the HW_STS that ``{help text: colour or text}`` shows (see the module docstring)."""
    word, problems = 0, []
    for led, bit in hw_status.HEALTH_BITS.items():
        colour = colours.get(led, "not found")
        if colour == "red":
            word |= 1 << bit
        elif colour != "green":
            problems.append((led, colour))
    text = colours.get(diagnostic_view.RESET_FLAG, "not found")
    if text in hw_status.RESET_FLAG_TEXTS:
        word |= hw_status.RESET_FLAG_TEXTS[text] << hw_status.RESET_FLAG_BIT
    else:
        problems.append((diagnostic_view.RESET_FLAG, f"'{text}'"))
    return word, problems


def differences(packet, view):
    """``[(what, packet's value, view's value)]`` for every bit the view shows where the two words differ."""
    differ = (packet ^ view) & SHOWN_MASK
    return [
        (f"bit {bit} {parameter}", str((packet >> bit) & 1), str((view >> bit) & 1))
        for bit, parameter, _, _ in hw_status.TABLE
        if (differ >> bit) & 1
    ]


def hidden_set(packet):
    """What is set in the packet's HW_STS that the view has no indicator for (not compared)."""
    hidden = [f"bit {bit} {parameter}" for bit, parameter, _, _ in hw_status.TABLE if bit in HIDDEN_BITS and (packet >> bit) & 1]
    if hw_status.gnss_fix_type_code(packet):
        hidden.append(f"bits 20..17 GNSS Fix Type {hw_status.gnss_fix_type_code(packet):04b} = {hw_status.gnss_fix_type(packet)}")
    return hidden
