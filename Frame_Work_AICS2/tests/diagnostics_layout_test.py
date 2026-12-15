"""GEN-040: Diagnostics tabs and cards per product.

Setup: one AICS v2 session; for each product of the build (build_files.products(): PLX2-NS10, PLX3-N,
OCT2-NS7300D-01A, OCT3-NS7700T, OCT3-NS7710-HP) a simulator at RATE (5 Hz), connected (the previous simulator is
disconnected and stopped first).
Steps per product: open Raw Data, press "Clear", wait WORD_WAIT, press "Pause" and read its list: the latest status
words (quantities status.ins / .hw / .gps / .align ..., StatusDecoder.quantityOf) decoded from the frames; close the
views; open Diagnostics and select each tab, reading its labels (each once, tab headers left out).
Expected (workbook GEN-040; StatusPanel, the same panel as the Health Byte Decoder, GEN-074; the model is
helpers/status_model.py, built from status_words.json and the product's descriptor, with the words from the frames):
  - the tabs are "Navigation (EKF)", "Hardware", "GNSS & Links" (workbook), as the model builds them;
  - FILTER SOURCE has one line per quantity the product's INS status word reports (Position, Attitude, Heading,
    Horizontal speed, Altitude, Vertical speed), in that order;
  - every tab shows exactly the model's cards, lines, chip names and text chip values, top to bottom;
  - the text chips (satellites, fix type, operation mode) show values, not "No data".
LED colours are not checked here (workbook note; GEN-074 checks them in the Health Byte Decoder).
Side effects: none (the simulators are stopped).
"""

import struct
import sys
import time
import traceback
from pathlib import Path

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_AICS2.helpers.binary_frames import decode, parse_line, streamed_messages
from Frame_Work_AICS2.helpers.build_files import products
from Frame_Work_AICS2.helpers.checks import report_checks
from Frame_Work_AICS2.helpers.connection import connect, connected_text, disconnect
from Frame_Work_AICS2.helpers.launch_app import close_app, launch_app
from Frame_Work_AICS2.helpers.main_window import wait_for_start_screen
from Frame_Work_AICS2.helpers.raw_data import RAW_DATA, clear_button, list_element, list_lines, pause_button, set_paused
from Frame_Work_AICS2.helpers.scenario_runner import Row, summarize, write_rows
from Frame_Work_AICS2.helpers.simulator import start_simulator, stop_simulator
from Frame_Work_AICS2.helpers.status_lights import tab_contents
from Frame_Work_AICS2.helpers.status_model import FILTER_SOURCE, NO_DATA, ProductStatus, expected_texts
from Frame_Work_AICS2.helpers.ui_find import find, snapshot, wait_until
from Frame_Work_AICS2.helpers.views import close_all_views, open_view

RATE = 5  # Hz
WORD_WAIT = 2  # s of frames in Raw Data before reading the words (10 periods at 5 Hz)
WORKBOOK_TABS = ["Navigation (EKF)", "Hardware", "GNSS & Links"]
DIAGNOSTICS = "Diagnostics"
TAB_TIMEOUT = 3  # s: from selecting a tab to its first card title being shown
WORD_SUFFIX, QUANTITY_PREFIX = "Status", "status."  # StatusDecoder.quantityOf


def quantity_of(word):
    return QUANTITY_PREFIX + (word[:-len(WORD_SUFFIX)] if word.endswith(WORD_SUFFIX) and word != WORD_SUFFIX else word)


def words_from_raw_data(window, product, log):
    """{word id: value} of the latest status words in Raw Data's frames, and text about where each came from."""
    if open_view(window, RAW_DATA) is None:
        raise RuntimeError(f"{RAW_DATA} did not open")
    element, pause = list_element(window), pause_button(window)
    clear_button(window).invoke()
    time.sleep(WORD_WAIT)
    set_paused(pause, True)
    lines = list_lines(element)
    streamed = streamed_messages(product)
    values, sources = {}, {}
    for line in lines:
        frame = parse_line(line)
        if frame is None or len(frame) < 8:
            continue
        message = struct.unpack(">H", frame[6:8])[0]
        if message not in streamed:
            continue
        for quantity, value in decode(frame, streamed[message]).items():
            if quantity.startswith(QUANTITY_PREFIX):
                values[quantity] = int(value)
                sources.setdefault(quantity, {}).setdefault(streamed[message]["name"], set()).add(int(value))
    close_all_views(window)
    status = ProductStatus(product)
    typed = {word: values[quantity_of(word)] for word in status.words if quantity_of(word) in values}
    log.append(f"  Raw Data: {len(lines)} lines; words " + ", ".join(
        f"{word} 0x{value:08X}" for word, value in typed.items()) + "; from " + "; ".join(
        f"{quantity}: " + ", ".join(f"{name} {sorted(f'0x{v:08X}' for v in seen)}" for name, seen in by.items())
        for quantity, by in sources.items()) + ".")
    missing = [word for word in status.words if word not in typed]
    if missing:
        log.append(f"  Words in no streamed message: {missing} (their chips have no data).")
    return status, typed


def text_values(cards, names):
    """The values shown for the text chips, walking the shown labels as the model lays them out."""
    values, position = [], 0
    for card in cards:
        position += 1
        for subgroup, chips in card.lines:
            position += 1 if subgroup else 0
            for chip in chips:
                position += 1
                if chip.display == "text":
                    values.append((chip.name, names[position] if position < len(names) else None))
                    position += 1
    return values


def read_diagnostics(window, status, typed, log):
    """(tab headers, {tab: shown labels}, {tab: expected labels}) of the Diagnostics view."""
    if open_view(window, DIAGNOSTICS) is None:
        raise RuntimeError(f"{DIAGNOSTICS} did not open")
    tabs = find(snapshot(window), control_type="Tab", shown_only=True)
    if len(tabs) != 1:
        raise RuntimeError(f"{len(tabs)} tab panes shown in {DIAGNOSTICS}")
    tab_control = tabs[0].control
    headers = [item.name for item in find(snapshot(tab_control), control_type="TabItem")]
    shown, wanted = {}, {}
    for header in headers:
        find(snapshot(tab_control), control_type="TabItem", name=header)[0].control.iface_selection_item.Select()
        want = expected_texts(status.tabs.get(header, []), typed)
        wait_until(lambda: [name for name, _ in tab_contents(tab_control)][:1] == want[:1], TAB_TIMEOUT)
        shown[header] = [name for name, _ in tab_contents(tab_control)]
        wanted[header] = want
        log.append(f"  {header}: " + ("as the model" if shown[header] == want else
                                      f"shows {shown[header]}, expected {want}") + f" ({len(shown[header])} labels).")
    close_all_views(window)
    return headers, shown, wanted


def main():
    row = Row(
        "GEN-040",
        "Diagnostics tabs and cards per product",
        "For every product: tabs \"Navigation (EKF)\", \"Hardware\", \"GNSS & Links\"; FILTER SOURCE with Position, "
        "Attitude, Heading, Horizontal speed, Altitude, Vertical speed; every card and line as the product's status "
        "words describe; text chips (satellites, fix type) showing values, not \"No data\".",
    )
    running, simulator, log, fatal_error, checks = None, None, [], None, {}
    try:
        try:
            running = launch_app()
        except RuntimeError as error:
            row.fail("AICS v2 did not start.", str(error))
            return summarize({row.test_case_id: row})
        window = running.window
        wait_for_start_screen(window, log)
        connected = False
        for product in products():
            if connected:
                seconds, _ = disconnect(window)
                if seconds is None:
                    raise RuntimeError("\"Disconnected\" not shown after pressing Disconnect")
            stop_simulator(simulator)
            simulator = start_simulator(product, rate=RATE)
            seconds, _ = connect(window, product)
            if seconds is None:
                raise RuntimeError(f"\"{connected_text(product)}\" not shown after pressing Connect")
            connected = True
            log.append(f"{product}: simulator at {RATE} Hz, connected in {seconds:.2f} s.")
            status, typed = words_from_raw_data(window, product, log)
            headers, shown, wanted = read_diagnostics(window, status, typed, log)

            filter_tab = next((tab for tab, cards in status.tabs.items()
                               if any(card.title == FILTER_SOURCE.upper() for card in cards)), None)
            lines = [subgroup for tab_cards in status.tabs.values() for card in tab_cards
                     if card.title == FILTER_SOURCE.upper() for subgroup, _ in card.lines]
            seen = shown.get(filter_tab, [])
            start = seen.index(FILTER_SOURCE.upper()) if FILTER_SOURCE.upper() in seen else None
            in_order = start is not None and [name for name in seen[start:] if name in lines][:len(lines)] == lines
            texts = [value for tab in headers for _, value in text_values(status.tabs.get(tab, []), shown[tab])]
            text_list = ", ".join(f"{name} \"{value}\"" for tab in headers
                                  for name, value in text_values(status.tabs.get(tab, []), shown[tab]))
            log.append(f"  Text chips: {text_list}.")
            checks.update({
                f"{product}: tabs {', '.join(WORKBOOK_TABS)}, as the model builds them": (
                    headers == WORKBOOK_TABS == list(status.tabs)),
                f"{product}: FILTER SOURCE has the lines {', '.join(lines)}": (
                    lines == ["Position", "Attitude", "Heading", "Horizontal speed", "Altitude", "Vertical speed"]
                    and in_order),
                f"{product}: every tab shows exactly the model's cards, lines, chips and text values": (
                    bool(headers) and all(shown[tab] == wanted[tab] for tab in headers)),
                f"{product}: the text chips show values, not \"{NO_DATA}\"": (
                    bool(texts) and all(value not in (None, NO_DATA) for value in texts)),
            })
            other = [card for cards in status.tabs.values() for card in cards if card.title == "OTHER"]
            if other:
                count = sum(len(chips) for card in other for _, chips in card.lines)
                words = sorted({chip.item.word for card in other for _, chips in card.lines for chip in chips})
                log.append(f"  Observation: the OTHER card's {count} LEDs come from {words}, which no binary output "
                           "message carries (descriptor: visibility \"ascii-only\"), so they never show data on a "
                           "binary link.")

        passed, text = report_checks(checks, [])
        log.append(text)
        row.finish(passed, "\n\n".join(log))
        if not passed:
            row.remarks = "Failed: " + "; ".join(name for name, ok in checks.items() if not ok)
    except Exception as error:
        fatal_error = f"{type(error).__name__}: {error}"
        row.fail("Test did not complete.", "\n\n".join(log + [fatal_error, traceback.format_exc()]))
    finally:
        try:
            write_rows({row.test_case_id: row}, fatal_error)
        finally:
            close_app(running)
            stop_simulator(simulator)
    return summarize({row.test_case_id: row})


if __name__ == "__main__":
    raise SystemExit(main())
