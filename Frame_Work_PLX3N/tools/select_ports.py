"""Window to choose which of the PLX3N's two COM ports is RS232 and which is USB.

Run by run_tests.py before the first test; the choice is saved and every test
uses it as it is. Can also be run on its own.
"""

import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from Frame_Work_PLX3N.helpers.hw_config import (
    list_physical_ports,
    load_selected_ports,
    save_selected_ports,
)


NOT_USED = "Not used"


class PortSelector(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("PLX3N port selection")
        self.resizable(False, False)
        self.submitted = False
        self._labels = {}

        frame = ttk.Frame(self, padding=16)
        frame.grid()
        ttk.Label(
            frame,
            text="Choose which COM port of the PLX3N is the RS232 port and which is the USB port.",
            wraplength=420,
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        self.rs232 = self._add_dropdown(frame, 1, "RS232 port")
        self.usb = self._add_dropdown(frame, 2, "USB port")

        buttons = ttk.Frame(frame)
        buttons.grid(row=3, column=0, columnspan=2, sticky="e", pady=(16, 0))
        ttk.Button(buttons, text="Refresh", command=self.refresh).grid(row=0, column=0, padx=4)
        ttk.Button(buttons, text="Submit", command=self.submit).grid(row=0, column=1, padx=4)

        self.refresh()
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Return>", lambda _event: self.submit())

    def _add_dropdown(self, frame, row, text):
        ttk.Label(frame, text=text).grid(row=row, column=0, sticky="w", pady=4)
        dropdown = ttk.Combobox(frame, state="readonly", width=60)
        dropdown.grid(row=row, column=1, sticky="w", padx=(12, 0), pady=4)
        return dropdown

    def refresh(self):
        """Reload the connected ports, keeping the earlier choice where possible."""
        ports = list_physical_ports()
        label_of = {device: label for device, label in ports}
        label_of[None] = NOT_USED
        previous = load_selected_ports()
        for dropdown, saved_index in ((self.rs232, 0), (self.usb, 1)):
            if dropdown.get() in self._labels:
                keep = self._labels[dropdown.get()]
            elif previous:
                keep = previous[saved_index]
            else:
                keep = ""  # nothing chosen yet; the user must pick deliberately
            dropdown["values"] = [NOT_USED, *(label for device, label in ports)]
            dropdown.set(label_of.get(keep, ""))
        self._labels = {label: device for device, label in label_of.items()}

    def submit(self):
        if not self.rs232.get() or not self.usb.get():
            messagebox.showwarning(
                "Select ports",
                f"Choose a port or '{NOT_USED}' for both the RS232 port and the USB port.",
            )
            return
        rs232 = self._labels[self.rs232.get()]
        usb = self._labels[self.usb.get()]
        if rs232 is None and usb is None:
            messagebox.showwarning("Select ports", "Select at least one port; both cannot be 'Not used'.")
            return
        if rs232 == usb:
            messagebox.showwarning("Select ports", "The RS232 port and the USB port must be different.")
            return
        save_selected_ports(rs232, usb)
        self.submitted = True
        self.destroy()


def select_ports():
    """Show the window; return ``True`` if the user submitted a choice."""
    selector = PortSelector()
    selector.mainloop()
    return selector.submitted


if __name__ == "__main__":
    raise SystemExit(0 if select_ports() else 1)
