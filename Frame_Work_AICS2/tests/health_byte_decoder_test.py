"""GEN-074: Health Byte Decoder - product codes, status words decoded on the cards, wrong input explained.

Steps: start AICS v2 (no device needed), open Health Byte Decoder from the sidebar (UIA Invoke). Type "123" and press
Open, then "12345", then each product code (17004, 17014, 19021, 19029, 19031). For each product: type its status
words except the last one (left empty) and press Decode, then select each status tab and read it. With the last
product still open: type "0xZZ", then "123456789", into the first word and press Decode; finally type "12345" again.
Typing uses the UIA Value pattern (SetValue), buttons UIA Invoke.
Expected (messages copied from HealthByteDecoderView / HexWord):
  - "123": "Type the 5-digit product code."; "12345": "Unknown product.";
  - each code opens its product (the descriptor whose serialPrefixes hold it): "<product>: type the status words in
    hexadecimal, then press Decode.", with one input per status word of the product, captioned as in the source
    ("INS status", "Hardware status", "GNSS status", "Alignment status", other words by their id);
  - Decode gives "Decoded <n-1> of <n> status words." (the empty word is skipped), and every tab shows exactly the
    cards, sub-group names, chip names and text values worked out from the product's descriptor in the build AICS
    runs from (helpers/status_model.py, a copy of the source's rules), the empty word's chips showing "No data" or
    a grey LED, and every LED chip in the colour its decoded bits give (read from the screen next to the chip's
    name, helpers/status_lights.py; UIA cannot see the LED);
  - "0xZZ" and "123456789" (9 digits) give "INS status: type up to 8 hexadecimal digits (0-9, A-F), with or
    without 0x." (the v1 defect TC-089 gave no message); the 9-digit case is beyond the workbook (HexWord: at most 8);
  - "12345" with a product open gives "Unknown product." and removes the inputs and cards (beyond the workbook,
    HealthByteDecoderView.closeProduct).
Each LED chip is scrolled into view before its colour is read (the cards of a tab can be taller than the window);
a chip that cannot be brought into view counts as wrong.
The words typed are fixed (WORDS), with every item repeated in two words given the same bits
(status_model.consistent_words). The mouse is moved to the window's title bar before the LEDs are read, so no
tooltip covers a chip.
Not checked: the red mark on a tab holding a failure, the red border of a wrong input (colours), the window fitting
its content. Side effects: none (the view is left open; AICS is ended by killing java.exe, no exit question).
If AICS2_ROOT is not set, run-app.ps1 fails, or AICS is already open, the row fails with the reason.
"""

import sys
import time
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from pywinauto import mouse

from Frame_Work_AICS2.helpers.build_files import describe_source, products
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.status_lights import light_of
from Frame_Work_AICS2.helpers.status_model import ProductStatus, consistent_words, expected, expected_texts
from Frame_Work_AICS2.helpers.ui_find import (
    bring_to_front, find, labels, scroll_into_view, snapshot, wait_until,
)

VIEW = "Health Byte Decoder"
CODE_TOOLTIP = ("The 5-digit product code printed on the unit's label plate; it is also the first 5 digits of the "
                "serial number in log and CSV file names.")
WORD_PROMPT = "e.g. 0x0001A2F3"  # an empty word input reads as its prompt text through UIA
PRODUCT_CODES = ("17004", "17014", "19021", "19029", "19031")  # workbook GEN-074
NOT_A_CODE = "Type the 5-digit product code."
UNKNOWN = "Unknown product."
OPENED = "{product}: type the status words in hexadecimal, then press Decode."
DECODED = "Decoded {done} of {total} status words."
BAD_WORD = "{word}: type up to 8 hexadecimal digits (0-9, A-F), with or without 0x."
BAD_INPUTS = ("0xZZ", "123456789")
WORDS = {"insStatus": 0x00001C05, "hwStatus": 0x0007C012, "gpsStatus": 0x00052C0E, "alignStatus": 0x0000002B}
OTHER_WORD = 0x00000003  # words without a standard name (OCT2-NS7300D-01A health words)

VIEW_OPEN_TIMEOUT = 5  # s: from pressing the sidebar button to the product code input being shown
MESSAGE_TIMEOUT = 3  # s: from pressing Open / Decode to the message changing
TAB_TIMEOUT = 3  # s: from selecting a tab to its first card being shown


def message_of(window):
    """The decoder's message: the label after the "Open" button's text, or ""."""
    names = [name for name, _ in labels(snapshot(window))]
    return names[names.index("Open") + 1] if "Open" in names and names.index("Open") + 1 < len(names) else ""


def wait_message(window, text):
    """Wait until the message is ``text``; return the message shown last."""
    shown = wait_until(lambda: message_of(window) == text and text, MESSAGE_TIMEOUT)
    return text if shown else message_of(window)


def type_into(control, text):
    control.iface_value.SetValue(text)


def press(window, name):
    buttons = find(snapshot(window), control_type="Button", name=name, shown_only=True)
    if len(buttons) != 1:
        raise RuntimeError(f"{len(buttons)} shown buttons \"{name}\"")
    buttons[0].control.invoke()


def word_inputs(window):
    return [item for item in find(snapshot(window), control_type="Edit", shown_only=True) if item.help != CODE_TOOLTIP]


def inside(rect, outer):
    return (outer.left <= rect.left and rect.right <= outer.right
            and outer.top <= rect.top and rect.bottom <= outer.bottom)


def tab_contents(tab_control):
    """(name, control) of the labels of the selected tab's content (not the tab headers)."""
    seen = snapshot(tab_control)
    headers = [item.control.rectangle() for item in find(seen, control_type="TabItem")]
    inside = []
    for name, control in labels(seen):
        middle = control.rectangle().mid_point()
        if not any(rect.left <= middle.x <= rect.right and rect.top <= middle.y <= rect.bottom for rect in headers):
            inside.append((name, control))
    return inside


def read_tabs(window, status, typed, log):
    """Select each tab and compare it with the model; return the problems found (empty = all as expected)."""
    problems = []
    tabs = find(snapshot(window), control_type="Tab", shown_only=True)
    if len(tabs) != 1:
        return [f"{len(tabs)} status tab panes shown"]
    tab_control = tabs[0].control
    headers = [item.name for item in find(snapshot(tab_control), control_type="TabItem")]
    if headers != list(status.tabs):
        problems.append(f"tabs {headers}, expected {list(status.tabs)}")
    for header in [name for name in headers if name in status.tabs]:
        cards = status.tabs[header]
        tab_item = find(snapshot(tab_control), control_type="TabItem", name=header)[0].control
        tab_item.iface_selection_item.Select()
        want = expected_texts(cards, typed)
        wait_until(lambda: [name for name, _ in tab_contents(tab_control)][:1] == want[:1], TAB_TIMEOUT)
        shown = tab_contents(tab_control)
        names = [name for name, _ in shown]
        if names != want:
            problems.append(f"{header}: shows {names}, expected {want}")
            continue
        bring_to_front(window)
        rect = window.rectangle()
        mouse.move(coords=((rect.left + rect.right) // 2, rect.top + 8))  # title bar: no tooltip over a chip
        wrong, position = [], 0
        for card in cards:
            position += 1
            for subgroup, chips in card.lines:
                position += 1 if subgroup else 0
                for chip in chips:
                    control = shown[position][1]
                    position += 2 if chip.display == "text" else 1
                    if chip.display == "text":
                        continue
                    on_screen = scroll_into_view(control) and inside(control.rectangle(), window.rectangle())
                    if not on_screen:
                        wrong.append(f"{card.title}/{subgroup + '/' if subgroup else ''}{chip.name}: could not be "
                                     "scrolled into view, LED not read")
                        continue
                    light, counts = light_of(control)
                    if light != expected(chip, typed):
                        wrong.append(f"{card.title}/{subgroup + '/' if subgroup else ''}{chip.name}: "
                                     f"{light} (pixels {counts}), expected {expected(chip, typed)}")
        lights = sum(1 for card in cards for _, chips in card.lines for chip in chips if chip.display != "text")
        log.append(f"  {header}: {len(names)} labels as expected; {lights - len(wrong)} of {lights} LEDs as decoded.")
        problems += [f"{header}: {item}" for item in wrong]
    return problems


def main():
    row = Row(
        "GEN-074",
        "Health Byte Decoder",
        f"\"123\" gives \"{NOT_A_CODE}\", \"12345\" gives \"{UNKNOWN}\". Each product code "
        f"({', '.join(PRODUCT_CODES)}) opens its product with one input per status word; Decode with the last word "
        "left empty gives \"Decoded n-1 of n status words.\" and every tab shows the cards, chips, texts and LED "
        "colours the product's descriptor gives for the typed words. \"0xZZ\" and a 9-digit word give "
        f"\"{BAD_WORD.format(word='INS status')}\". \"12345\" with a product open gives \"{UNKNOWN}\" and removes "
        "its inputs and cards.",
    )
    running, log, fatal_error = None, [], None
    try:
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
        else:
            window = running.window
            log.append(f"Window \"{window.window_text()}\" ready {running.start_seconds:.1f} s after launch "
                       f"(run-app.ps1 output: {running.output_path.name}).")
            wait_for_start_screen(window, log)
            built = products()
            log.append(f"Descriptors read from {describe_source()}.")
            by_code = {code: name for name, parsed in built.items()
                       for code in parsed["identity"].get("serialPrefixes", [])}

            bring_to_front(window)
            find(snapshot(window), control_type="Button", name=VIEW)[0].control.invoke()
            codes = wait_until(lambda: find(snapshot(window), control_type="Edit", help=CODE_TOOLTIP, shown_only=True),
                               VIEW_OPEN_TIMEOUT)
            checks = {f"\"{VIEW}\" opens with the product code input (tooltip \"{CODE_TOOLTIP}\") and \"Open\"":
                      bool(codes) and len(find(snapshot(window), control_type="Button", name="Open")) == 1}
            if codes:
                code = codes[0].control
                for typed, want in (("123", NOT_A_CODE), ("12345", UNKNOWN)):
                    type_into(code, typed)
                    press(window, "Open")
                    shown = wait_message(window, want)
                    log.append(f"Product code \"{typed}\": message \"{shown}\".")
                    checks[f"Product code \"{typed}\" gives \"{want}\""] = shown == want

                status = None
                for product_code in PRODUCT_CODES:
                    product = by_code.get(product_code, "(no product with this code in the build)")
                    status = ProductStatus(product) if product in built else None
                    type_into(code, product_code)
                    press(window, "Open")
                    want = OPENED.format(product=product)
                    shown = wait_message(window, want)
                    names = status.word_names() if status else []
                    shown_labels = [name for name, _ in labels(snapshot(window))]
                    captions = [name for name in shown_labels if name in names]
                    inputs = word_inputs(window)
                    log.append(f"Product code {product_code} ({product}): message \"{shown}\"; word captions "
                               f"{captions}; {len(inputs)} word inputs.")
                    checks[f"{product_code} opens {product}: its message and one input per status word ({names})"] = (
                        status is not None and shown == want and captions == names and len(inputs) == len(names))
                    if status is None or len(inputs) != len(names):
                        checks[f"{product_code} ({product}): Decode with the last word empty shows every card as "
                               "decoded"] = False
                        continue

                    words = {word: WORDS.get(word, OTHER_WORD) for word in status.words}
                    words = consistent_words(status, words)
                    typed = {word: value for word, value in list(words.items())[:-1]}
                    for item, word in zip(inputs, status.words):
                        type_into(item.control, f"0x{typed[word]:08X}" if word in typed else "")
                    press(window, "Decode")
                    want = DECODED.format(done=len(typed), total=len(status.words))
                    shown = wait_message(window, want)
                    log.append(f"  Typed {', '.join(f'{word} 0x{value:08X}' for word, value in typed.items())}, "
                               f"{list(status.words)[-1]} empty; Decode: \"{shown}\".")
                    problems = read_tabs(window, status, typed, log)
                    if problems:
                        log.append("  Different from the descriptor: " + "; ".join(problems))
                    checks[f"{product_code} ({product}): Decode with the last word empty gives \"{want}\", and every "
                           "tab shows the cards, chip names, texts and LED colours the descriptor gives (the empty "
                           "word: \"No data\" / grey)"] = shown == want and not problems

                inputs = word_inputs(window)
                first = status.word_names()[0] if status else "INS status"
                for bad in BAD_INPUTS:
                    want = BAD_WORD.format(word=first)
                    if inputs:
                        type_into(inputs[0].control, bad)
                        press(window, "Decode")
                        shown = wait_message(window, want)
                    else:
                        shown = "(no word input)"
                    log.append(f"Word \"{bad}\" in {first}: message \"{shown}\".")
                    checks[f"Word \"{bad}\" gives \"{want}\""] = shown == want

                type_into(code, "12345")
                press(window, "Open")
                shown = wait_message(window, UNKNOWN)
                left_inputs = word_inputs(window)
                left_tabs = find(snapshot(window), control_type="Tab", shown_only=True)
                log.append(f"Product code \"12345\" with {status.product if status else 'no product'} open: message "
                           f"\"{shown}\"; {len(left_inputs)} word inputs and {len(left_tabs)} tab panes left.")
                checks[f"\"12345\" with a product open gives \"{UNKNOWN}\" and removes its inputs and cards"] = (
                    shown == UNKNOWN and not left_inputs and not left_tabs)

            passed, text = report_checks(checks, [f"Product codes in the build: {by_code}."])
            log.append(text)
            row.finish(passed, "\n\n".join(log))
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        row.fail("Test did not complete.", "\n\n".join(log + [fatal_error]))
    finally:
        try:
            write_rows({row.test_case_id: row}, fatal_error)
        finally:
            close_app(running)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
