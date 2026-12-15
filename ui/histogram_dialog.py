"""Histogram window with a live, single-variable settings panel."""
import math
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from ui.histogram_chart import (
    METHODS, STATISTICS, NoSamplesError, draw_histogram, finite_values, histogram_table
)


class HistogramWindow(tk.Toplevel):
    def __init__(self, parent, data, preferred=""):
        super().__init__(parent)
        self.data = data
        self.table = None
        self.pending = None
        self.variable = tk.StringVar(self)
        self.method = tk.StringVar(self, METHODS[0])
        self.parameter = tk.StringVar(self)
        self.start = tk.StringVar(self)
        self.end = tk.StringVar(self)
        self.statistic = tk.StringVar(self, STATISTICS[0])
        self.limits = [tk.StringVar(self) for _ in range(4)]
        self.configure(bg="white")
        w, h = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1350, int(w*.92))}x{min(800, int(h*.88))}+20+20")
        self.minsize(730, 480)
        top = tk.Frame(self, bg="white")
        top.pack(fill="x", padx=12, pady=8)
        self.toggle = ttk.Button(top, text="Hide Panel", command=self._toggle)
        self.toggle.pack(side="right")
        self.summary = tk.Label(top, bg="white", fg="#475569", anchor="w")
        self.summary.pack(side="left", fill="x", expand=True)

        self.panel = ttk.Frame(self, padding=12)
        self.panel.pack(side="right", fill="y", padx=(0, 8), pady=(0, 8))
        self._settings()
        chart = tk.Frame(self, bg="white")
        chart.pack(side="left", expand=True, fill="both")
        figure = Figure(figsize=(8, 6), layout="constrained")
        self.ax = figure.add_subplot()
        self.canvas = FigureCanvasTkAgg(figure, chart)
        self.toolbar = NavigationToolbar2Tk(self.canvas, chart)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

        labels = list(map(str, data.columns))
        self.selector.configure(values=labels)
        self.selector.current(labels.index(preferred) if preferred in labels else 0)
        self.selector.bind("<<ComboboxSelected>>", self._select)
        self.method_box.bind("<<ComboboxSelected>>", self._method_changed)
        self.stat_box.bind("<<ComboboxSelected>>", self._schedule)
        for var in (self.parameter, self.start, self.end):
            var.trace_add("write", self._schedule)
        self._select()

    def _settings(self):
        p = self.panel
        p.columnconfigure(1, weight=1)
        ttk.Label(p, text="Histogram", font=("Segoe UI", 12, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))

        def field(row, text, var, options=None):
            ttk.Label(p, text=text).grid(row=row, column=0, sticky="w", padx=(0, 8))
            if options is None:
                widget = ttk.Entry(p, textvariable=var, width=20)
            else:
                widget = ttk.Combobox(p, textvariable=var, values=options, width=20,
                                      state="readonly")
            widget.grid(row=row, column=1, sticky="ew", pady=3)
            return widget

        self.selector = field(1, "Variable", self.variable, ())
        self.method_box = field(2, "Binning", self.method, METHODS)
        self.value_entry = field(3, "Width / Count", self.parameter)
        field(4, "Start Value", self.start)
        field(5, "End Value", self.end)
        ttk.Label(p, text="Inclusive limits. Leave blank for auto.", foreground="#475569").grid(
            row=6, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self.stat_box = field(7, "Statistic", self.statistic, STATISTICS)
        self.notice = ttk.Label(p, wraplength=280, foreground="#b42318")
        self.notice.grid(row=8, column=0, columnspan=2, sticky="ew", pady=4)
        box = ttk.LabelFrame(p, text="Axis Range", padding=6)
        box.grid(row=9, column=0, columnspan=2, sticky="ew")
        for col, name in enumerate(("Min", "Max"), 1):
            box.columnconfigure(col, weight=1)
            ttk.Label(box, text=name).grid(row=0, column=col)
        for row, name in enumerate(("X", "Y"), 1):
            ttk.Label(box, text=name).grid(row=row, column=0)
            for col in (1, 2):
                var = self.limits[2 * (row - 1) + col - 1]
                ttk.Entry(box, width=11, textvariable=var).grid(
                    row=row, column=col, padx=3, pady=2, sticky="ew")
        self.apply = ttk.Button(box, text="Apply Range", command=self._apply_range)
        self.apply.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(5, 0))
        ttk.Button(p, text="Reset Settings", command=self._reset).grid(
            row=10, column=0, columnspan=2, sticky="ew", pady=8)
        self.view = ttk.Button(p, text="View Data", command=self._view)
        self.view.grid(row=11, column=0, sticky="ew", padx=(0, 6))
        self.save = ttk.Button(p, text="Save Chart", command=lambda: self.toolbar.save_figure())
        self.save.grid(row=11, column=1, sticky="ew")

    def _toggle(self):
        if self.panel.winfo_manager():
            self.panel.pack_forget()
            self.toggle.configure(text="Show Panel")
        else:
            self.panel.pack(side="right", fill="y", padx=(0, 8), pady=(0, 8))
            self.toggle.configure(text="Hide Panel")

    def _select(self, event=None):
        # Only the selected column determines the sample population.
        self.values = finite_values(self.data.iloc[:, self.selector.current()])
        self.title(f"[Scientific] Histogram - {self.variable.get()}")
        self.method.set(METHODS[0])
        self.start.set("")
        self.end.set("")
        self.parameter.set("")
        self.value_entry.configure(state="disabled")
        self._redraw()

    def _reset(self):
        self.statistic.set(STATISTICS[0])
        self._select()

    def _method_changed(self, event=None):
        method = self.method.get()
        self.value_entry.configure(state="disabled" if method == "Automatic" else "normal")
        value = ""
        if method == "Bin Count":
            value = str(len(self.table)) if self.table is not None else "10"
        elif method == "Bin Width":
            value = "1"
            if self.table is not None:
                row = self.table.iloc[0]
                value = f"{row['Upper'] - row['Lower']:.10g}"
        self.parameter.set(value)

    def _schedule(self, *args):
        if self.pending is not None:
            self.after_cancel(self.pending)
        self.pending = self.after(220, self._redraw)
        for button in (self.apply, self.view, self.save):
            button.configure(state="disabled")

    def _sample_summary(self, included):
        return (f"Included: {included:,}     Out of range: {len(self.values) - included:,}"
                f"     Invalid: {len(self.data) - len(self.values):,}")

    def _redraw(self):
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending = None
        try:
            table = histogram_table(self.values, self.method.get(),
                                    self.parameter.get(), self.start.get(), self.end.get())
        except ValueError as exc:
            self.table = None
            self.notice.configure(text=str(exc))
            status = self._sample_summary(0) if isinstance(exc, NoSamplesError) else "Histogram  |  Check settings"
            self.summary.configure(text=status)
            self.ax.clear()
            self.ax.set_axis_off()
            self.ax.text(.5, .5, str(exc), transform=self.ax.transAxes,
                         ha="center", va="center", wrap=True, color="#475569")
            self.toolbar.update()
            self.canvas.draw_idle()
            return
        self.table = table
        self.notice.configure(text="")
        self.ax.set_axis_on()
        draw_histogram(self.ax, table, self.variable.get(), self.statistic.get())
        widths = table["Upper"] - table["Lower"]
        width, last = widths.iloc[0], widths.iloc[-1]
        summary = self._sample_summary(int(table["Count"].sum()))
        summary += f"     Bins: {len(table)}     Width: {width:.8g}"
        if not math.isclose(width, last):
            summary += f"     Last width: {last:.8g}"
        self.summary.configure(text=summary)
        for var, value in zip(self.limits, self.ax.get_xlim() + self.ax.get_ylim()):
            var.set(f"{value:.12g}")
        for button in (self.apply, self.view, self.save):
            button.configure(state="normal")
        self.toolbar.update()
        self.canvas.draw_idle()

    def _apply_range(self):
        try:
            x0, x1, y0, y1 = [float(var.get()) for var in self.limits]
            if not all(map(math.isfinite, (x0, x1, y0, y1))) or x0 >= x1 or y0 >= y1:
                raise ValueError
        except ValueError:
            self.notice.configure(text="Enter finite limits with Min below Max.")
            return
        self.notice.configure(text="")
        self.ax.set_xlim(x0, x1)
        self.ax.set_ylim(y0, y1)
        self.canvas.draw_idle()

    def _view(self):
        table = self.table
        popup = tk.Toplevel(self)
        popup.title(f"Histogram data - {self.variable.get()}")
        bar = ttk.Frame(popup, padding=10)
        bar.pack(fill="x")
        ttk.Label(bar, text="Intervals include the lower edge and only the final upper edge.").pack(
            side="left", padx=(0, 12))

        def export():
            path = filedialog.asksaveasfilename(
                parent=popup, defaultextension=".csv",
                filetypes=[("CSV", "*.csv"), ("Excel", "*.xlsx")])
            if path:
                try:
                    if path.lower().endswith(".xlsx"):
                        table.to_excel(path, index=False)
                    else:
                        table.to_csv(path, index=False, encoding="utf-8-sig")
                except (OSError, ValueError) as exc:
                    messagebox.showerror("Export", str(exc), parent=popup)

        ttk.Button(bar, text="Export", command=export).pack(side="right")
        grid = ttk.Treeview(popup, columns=list(table.columns), show="headings", height=16)
        scroll = ttk.Scrollbar(popup, command=grid.yview)
        grid.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        grid.pack(fill="both", expand=True)
        for col in table.columns:
            grid.heading(col, text=col)
            grid.column(col, width=140, anchor="center")
        for row in table.itertuples(index=False, name=None):
            grid.insert("", "end", values=[f"{x:.10g}" for x in row])

    def destroy(self):
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending = None
        # TkAgg queues a draw on its own canvas widget, independently of our timer.
        canvas = getattr(self, "canvas", None)
        idle_draw = getattr(canvas, "_idle_draw_id", None)
        if idle_draw:
            canvas.get_tk_widget().after_cancel(idle_draw)
            canvas._idle_draw_id = None
        super().destroy()
