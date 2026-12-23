"""Axis selection for the Plot menu, independent of the main window selectors."""
import tkinter as tk
from tkinter import ttk

import numpy as np


class ScatterDialog(tk.Toplevel):
    def __init__(self, parent, data, x, y, on_plot):
        super().__init__(parent)
        self.withdraw()
        self.title("Scatter Plot")
        self.transient(parent)
        self.resizable(False, False)
        self.data = data
        self.on_plot = on_plot
        columns = list(map(str, data.columns))
        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Choose two numeric columns for this scatter plot.").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        def selector(row, label, current):
            ttk.Label(body, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12))
            combo = ttk.Combobox(body, values=columns, state="readonly", width=32)
            combo.grid(row=row, column=1, sticky="ew", pady=4)
            if current in columns:
                combo.current(columns.index(current))
            combo.bind("<<ComboboxSelected>>", self._preview)
            return combo

        self.x_box = selector(1, "X-axis", x)
        self.y_box = selector(2, "Y-axis", y)
        self.notice = ttk.Label(body)
        self.notice.grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 16))
        actions = ttk.Frame(body)
        actions.grid(row=4, column=0, columnspan=2, sticky="e")
        self.plot = ttk.Button(actions, text="Generate Scatter Plot", command=self._submit)
        self.plot.pack(side="left", padx=(0, 8))
        self.cancel = ttk.Button(actions, text="Cancel", command=self.destroy)
        self.cancel.pack(side="left")
        self.bind("<Escape>", lambda event: self.destroy())
        self.bind("<Return>", self._enter)
        self._preview()

        self.update_idletasks()
        left = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_reqwidth()) // 2
        top = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_reqheight()) // 2
        self.geometry(f"+{left}+{top}")
        self.deiconify()
        self.grab_set()
        self.x_box.focus_set()

    def _preview(self, event=None):
        x, y = self.x_box.current(), self.y_box.current()
        self.points = None
        if x < 0 or y < 0:
            message = "Choose both X and Y columns."
        elif x == y:
            message = "Choose different columns for X and Y."
        else:
            pair = self.data.iloc[:, [x, y]]
            valid = np.isfinite(pair.to_numpy(dtype=float, na_value=np.nan)).all(axis=1)
            if valid.any():
                self.points = pair.loc[valid]
                message = f"Valid points: {len(self.points):,} of {len(pair):,}"
            else:
                message = "No rows have valid numbers for both axes."
        ready = self.points is not None
        self.notice.configure(text=message, foreground="#475569" if ready else "#a5450b")
        self.plot.configure(state="normal" if ready else "disabled")

    def _enter(self, event):
        if event.widget == self.cancel:
            self.destroy()
        else:
            self._submit()

    def _submit(self):
        if self.points is None:
            return
        points = self.points
        self.destroy()
        self.on_plot(points, *points.columns)
