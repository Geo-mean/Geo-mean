"""Interactive condition, binning and interval controls for Proportion Analysis."""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

from ui.proportion_chart import METHODS, OPERATORS, draw_proportions, proportion_table


class ProportionWindow(tk.Toplevel):
    def __init__(self, parent, data, x="", y=""):
        super().__init__(parent)
        self.title("[Scientific] Proportion Analysis")
        self.data = data
        self.table = None
        self.matched_mask = None
        self.pending = None
        w, h = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1350, int(w*.92))}x{min(820, int(h*.88))}+20+20")
        self.minsize(750, 580)
        self.configure(bg="white")
        header = tk.Frame(self, bg="white")
        header.pack(fill="x", padx=12, pady=8)
        self.toggle = ttk.Button(header, text="Hide Panel", command=self._toggle)
        self.toggle.pack(side="right")
        self.summary = tk.Label(header, anchor="w", bg="white", fg="#475569")
        self.summary.pack(fill="x", expand=True)

        self.panel = ttk.Frame(self, padding=10)
        self.panel.pack(side="right", fill="y")
        self.view = ttk.Button(self.panel, text="View Data", command=self._view)
        self.save = ttk.Button(self.panel, text="Save Chart", command=lambda: self.toolbar.save_figure())
        self.view.grid(row=3, column=0, sticky="ew", padx=(0, 4))
        self.save.grid(row=3, column=1, sticky="ew")
        self.panel.columnconfigure((0, 1), weight=1)
        self.panel.rowconfigure(0, weight=1)
        self.tabs = ttk.Notebook(self.panel)
        self.tabs.grid(row=0, column=0, columnspan=2, sticky="nsew")
        self.notice = ttk.Label(self.panel, wraplength=280, foreground="#a5450b")
        self.notice.grid(row=1, column=0, columnspan=2, sticky="ew", pady=5)
        self.plot = ttk.Button(self.panel, text="Plot", command=self._redraw)
        self.plot.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        self._settings(x, y)

        chart = tk.Frame(self, bg="white")
        chart.pack(side="left", expand=True, fill="both")
        figure = Figure(figsize=(8, 6), layout="constrained")
        self.ax = figure.add_subplot()
        self.canvas = FigureCanvasTkAgg(figure, chart)
        self.toolbar = NavigationToolbar2Tk(self.canvas, chart)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self.bind("<Return>", lambda event: self._redraw())
        self._schedule()
        self._redraw()

    def _settings(self, x, y):
        p = ttk.Frame(self.tabs, padding=(10, 6))
        self.tabs.add(p, text="Analysis")
        p.columnconfigure(1, weight=1)
        self.fields = {}
        self.widgets = {}

        def field(row, name, label, default="", choices=None):
            var = self.fields[name] = tk.StringVar(self, default)
            caption = ttk.Label(p, text=label)
            caption.grid(row=row, column=0, sticky="w", padx=(0, 8))
            if choices is None:
                control = ttk.Entry(p, textvariable=var, width=20)
            else:
                control = ttk.Combobox(p, textvariable=var, state="readonly",
                                       values=choices, width=20)
            control.grid(row=row, column=1, sticky="ew", pady=2)
            self.widgets[name] = (caption, control)
            var.trace_add("write", self._schedule)

        columns = list(map(str, self.data.columns))
        numeric = list(map(str, self.data.select_dtypes(include=[np.number]).columns))
        if x not in columns:
            x = next((c for c in numeric if "age" in c.lower()), (numeric or columns)[0])
        if y not in columns or y == x:
            y = next((c for c in numeric + columns if c != x), columns[1])
        field(0, "x", "X variable", x, columns)
        field(1, "y", "Y variable", y, columns)
        field(2, "comparison", "Condition", OPERATORS[0], OPERATORS)
        field(3, "threshold", "Threshold")
        field(4, "upper", "Upper (incl.)")
        ttk.Separator(p).grid(row=5, column=0, columnspan=2, sticky="ew", pady=6)
        field(6, "width", "Bin width")
        field(7, "start", "Start value")
        field(8, "end", "End value")
        ttk.Label(p, text="Blank width and limits use automatic bins.",
                  foreground="#475569").grid(row=9, column=0, columnspan=2, sticky="w")
        field(10, "minimum", "Minimum n", "1")
        ttk.Separator(p).grid(row=11, column=0, columnspan=2, sticky="ew", pady=6)
        field(12, "method", "95% CI", METHODS[0], METHODS)
        field(13, "iterations", "Iterations", "10000")

        display = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(display, text="Display")
        self.options = {}
        for key, text in (("errors", "Show 95% error bars"), ("counts", "Show matched / valid (%)"),
                          ("labels", "Show percentage"), ("grid", "Show horizontal grid"),
                          ("fixed_scale", "Keep Y scale at 0–100%")):
            var = self.options[key] = tk.BooleanVar(self, key == "errors")
            ttk.Checkbutton(display, text=text, variable=var, command=self._draw).pack(
                anchor="w", pady=4)
        ttk.Separator(display).pack(fill="x", pady=10)
        ttk.Label(display, text="Reading the chart", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(display, wraplength=260, justify="left", foreground="#475569",
                  text="Each bar uses valid X/Y pairs in its bin.\n\n"
                       "A dot at zero means no matches. Gaps indicate missing data or bins "
                       "below Minimum n. View Data shows matched samples and a bin summary.\n\n"
                       "Both methods assume independent samples. Bootstrap uses percentile "
                       "limits and a fixed seed (42).").pack(anchor="w", pady=6)

    def _toggle(self):
        if self.panel.winfo_manager():
            self.panel.pack_forget()
            self.toggle.configure(text="Show Panel")
        else:
            self.panel.pack(side="right", fill="y", before=self.canvas.get_tk_widget().master)
            self.toggle.configure(text="Hide Panel")

    def _schedule(self, *args):
        between = self.fields["comparison"].get() == "Between"
        self.widgets["threshold"][0].configure(text="Lower (incl.)" if between else "Threshold")
        for name, visible in (("upper", between),
                              ("iterations", self.fields["method"].get() == "Bootstrap")):
            for widget in self.widgets[name]:
                if visible:
                    widget.grid()
                else:
                    widget.grid_remove()
        if self.pending is not None:
            self.after_cancel(self.pending)
        self.pending = self.after(350, self._redraw)
        for button in (self.view, self.save):
            button.configure(state="disabled")

    def _redraw(self):
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending = None
        params = {key: var.get().strip() for key, var in self.fields.items()
                  if key not in ("x", "y")}
        self.notice.configure(text="")
        self.table = None
        self.matched_mask = None
        try:
            if not params["threshold"]:
                raise ValueError("Enter a threshold to plot the proportion of matching samples.")
            x, y = (self.widgets[key][1].current() for key in ("x", "y"))
            if x == y:
                raise ValueError("Select different X and Y variables.")
            table, self.matched_mask = proportion_table(
                self.data.iloc[:, x], self.data.iloc[:, y], return_mask=True, **params)
        except ValueError as exc:
            self.summary.configure(text="Proportion Analysis")
            self.ax.clear()
            self.ax.set_axis_off()
            self.ax.text(.5, .5, str(exc), transform=self.ax.transAxes, ha="center",
                         va="center", wrap=True, color="#475569")
            for button in (self.view, self.save):
                button.configure(state="disabled")
            self.toolbar.update()
            self.canvas.draw_idle()
            return

        self.table = table
        shown = table.Status == "Shown"
        self.summary.configure(text=f"In range: {table.Valid.sum():,} valid pairs     "
                               f"Matched: {table.Matched.sum():,}     "
                               f"Invalid Y: {table['Invalid Y'].sum():,}     "
                               f"Bins shown: {shown.sum()}/{len(table)}")
        if "CI note" in table and (shown & table["CI note"].ne("")).any():
            self.notice.configure(text="At 0% or 100%, Bootstrap gives zero-width intervals. "
                                       "Switch to Wilson to see uncertainty.")
        self.view.configure(state="normal")
        self.save.configure(state="normal" if shown.any() else "disabled")
        self._draw()

    def _draw(self):
        if self.table is not None:
            draw_proportions(self.ax, self.table, **{k: v.get() for k, v in self.options.items()})
            self.toolbar.update()
            self.canvas.draw_idle()

    def _view(self):
        from tksheet import Sheet

        # Freeze both tabs at the same analysis, even if the plot is changed later.
        table = self.table
        samples = self.data.iloc[self.matched_mask]
        popup = tk.Toplevel(self)
        popup.title(f"Proportion Analysis — {table.Condition.iloc[0]} | {table.Method.iloc[0]}")
        popup.geometry(f"{min(1100, int(self.winfo_screenwidth()*.88))}x520")
        bar = ttk.Frame(popup, padding=10)
        bar.pack(fill="x")
        tabs = ttk.Notebook(popup)
        tabs.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        def export():
            active = tabs.index("current")
            frame = (samples, table)[active]
            path = filedialog.asksaveasfilename(
                parent=popup, title=f"Export {tabs.tab(active, 'text')}", defaultextension=".csv",
                filetypes=[("CSV", "*.csv"), ("Excel", "*.xlsx")])
            if path:
                try:
                    if path.lower().endswith(".xlsx"):
                        frame.to_excel(path, index=False)
                    else:
                        frame.to_csv(path, index=False, encoding="utf-8-sig")
                except (OSError, ValueError) as exc:
                    messagebox.showerror("Export", str(exc), parent=popup)

        ttk.Button(bar, text="Export", command=export).pack(side="right")
        ttk.Label(bar, text=f"{table.Condition.iloc[0]}    |    {table['X variable'].iloc[0]}: "
                  f"{table.Lower.iloc[0]:.12g} to {table.Upper.iloc[-1]:.12g}").pack(side="left")

        def add_tab(title, frame, hint):
            page = ttk.Frame(tabs)
            tabs.add(page, text=f"{title} ({len(frame):,})")
            ttk.Label(page, text=hint, foreground="#475569").pack(anchor="w", padx=8, pady=6)
            if frame.empty:
                ttk.Label(page, text="No samples match this condition in the selected range.").pack(
                    expand=True)
                return
            sheet = Sheet(page, font=("Arial", 9, "normal"), header_font=("Arial", 9, "bold"),
                          row_height=22, column_width=120)
            sheet.enable_bindings(("single_select", "drag_select", "column_select", "row_select",
                                   "column_width_resize", "double_click_column_resize", "arrowkeys", "copy"))
            sheet.pack(fill="both", expand=True)
            sheet.headers(list(map(str, frame.columns)))
            sheet.set_sheet_data(frame.astype(object).where(frame.notna(), "").values.tolist())
            sheet.set_all_column_widths(120)

        hidden = table.loc[table.Status == "Below minimum", "Matched"].sum()
        hint = f"{len(samples.columns)} columns. Export saves the selected tab."
        if hidden:
            hint += f" Matches in bins hidden by Minimum n: {hidden:,}."
        add_tab("Matched Samples", samples, hint)
        add_tab("Bin Summary", table,
                "Each bin includes its lower edge. Only the last includes its upper edge.")

    def destroy(self):
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending = None
        canvas = getattr(self, "canvas", None)
        idle_draw = getattr(canvas, "_idle_draw_id", None)
        if idle_draw:
            canvas.get_tk_widget().after_cancel(idle_draw)
            canvas._idle_draw_id = None
        super().destroy()
