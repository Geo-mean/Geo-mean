import io
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from ui.proportion_chart import draw_proportions, proportion_table


class ProportionTests(unittest.TestCase):
    def test_matched_samples_use_the_same_rows_as_bins(self):
        data = pd.DataFrame({
            "AGE": [0, 100, 150, 200, 250, 300, 350, 400, 500, None, np.inf],
            "SIO2": [46, "45", 44.9, 50, 50.1, "BDL", np.inf, 47, 48, 49, 45],
            "Site": list("ABCDEFGHIJK"),
        }, index=[5] * 11)
        for method in ("Wilson", "Bootstrap"):
            table, mask = proportion_table(data.AGE, data.SIO2, "Between", 45, upper=50,
                                           width="100", start="100", end="400", minimum=2,
                                           method=method, return_mask=True)
            self.assertEqual(data.iloc[mask].Site.tolist(), ["B", "D", "H"])
            self.assertEqual(table.Matched.tolist(), [1, 1, 1])
            self.assertEqual(table.Status.iloc[-1], "Below minimum")
            self.assertEqual(mask.sum(), table.Matched.sum())
        for op, threshold, expected in [(">", 50, "E"), ("≥", 50, "DE"), ("=", 45, "B"),
                                         ("<", 45, "C"), ("≤", 45, "BC"), (">", 99, "")]:
            table, mask = proportion_table(data.AGE, data.SIO2, op, threshold, return_mask=True)
            self.assertEqual("".join(data.iloc[mask].Site), expected)
            self.assertEqual(mask.sum(), table.Matched.sum())

    def test_sample_label(self):
        from matplotlib.backends.backend_agg import FigureCanvasAgg

        x = pd.Series([1] * 1001 + [2] * 3 + [3, 4])
        y = pd.Series([1] * 400 + [0] * 600 + [np.nan, 1, 0, 0, 0, 1])
        table = proportion_table(x, y, "=", 1, width="1", start="1", end="5")
        fig = Figure(figsize=(9, 4))
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_subplot()

        def captions():
            canvas.draw()
            return [t.get_text().replace("（", "(").replace("）", ")").replace(" ", "")
                    for t in ax.texts]

        expected = ["400/1000(40%)", "1/3(33.3%)", "0/1(0%)", "1/1(100%)"]
        for labels in (False, True):
            draw_proportions(ax, table, counts=True, labels=labels)
            self.assertEqual(captions(), expected)
            self.assertEqual(ax.texts[0].xy[1], table["CI High (%)"].iloc[0])
        fig.set_size_inches(3, 4)
        self.assertEqual(captions()[0], "400/1000\n(40%)")
        fig.set_size_inches(9, 4)
        self.assertEqual(captions(), expected)
        draw_proportions(ax, table, labels=True)
        self.assertEqual(captions(), ["40.0%", "33.3%", "0.0%", "100.0%"])
        draw_proportions(ax, table)
        self.assertEqual(captions(), [])

    def test_counts_and_intervals(self):
        age = pd.Series(np.repeat([1., 11., 21., 31.], [10, 10, 10, 100]), name="Age")
        ni = pd.Series([0]*10 + [100]*10 + [100]*2 + [0]*8 + [100]*20 + [0]*80, name="Ni")
        def analyze(**kwargs):
            return proportion_table(age, ni, "≥", 100, width="10", **kwargs)

        wilson = analyze()
        self.assertEqual(wilson.Percent.tolist(), [0, 100, 20, 20])
        np.testing.assert_allclose(wilson["CI Low (%)"], [0, 72.247, 5.668, 13.337], atol=.01)
        np.testing.assert_allclose(wilson["CI High (%)"], [27.753, 100, 50.984, 28.883], atol=.01)
        boot = analyze(method="Bootstrap")
        pd.testing.assert_frame_equal(boot, analyze(method="Bootstrap"))
        pd.testing.assert_series_equal(wilson.Percent, boot.Percent)
        np.testing.assert_allclose(boot["CI Low (%)"], [0, 100, 0, 12], atol=1)
        np.testing.assert_allclose(boot["CI High (%)"], [0, 100, 50, 28], atol=1)
        self.assertEqual(boot["CI note"].ne("").tolist(), [True, True, False, False])
        ax = Figure().add_subplot()
        draw_proportions(ax, wilson)
        for i, segment in enumerate(ax.collections[0].get_segments()):
            np.testing.assert_allclose(segment[:, 1], [wilson["CI Low (%)"][i], wilson["CI High (%)"][i]])

    def test_missing_and_partial_bins(self):
        x = pd.Series([-1, 0, .1, .2, .3, .35, .4, np.inf, np.nan])
        y = pd.Series([5, 1, "BDL", None, "5", 6, 5, 5, 1])
        table = proportion_table(x, y, "Between", 5, upper=6, width=".1", start="0",
                                 end=".35", minimum=2)
        self.assertEqual(table.Valid.tolist(), [1, 0, 0, 2])
        self.assertEqual(table.Matched.tolist(), [0, 0, 0, 2])
        self.assertEqual(table.Status.tolist(), ["Below minimum", "No data", "No data", "Shown"])
        self.assertEqual(table["Invalid Y"].sum(), 2)
        np.testing.assert_equal(table.Percent.to_numpy(), [0, np.nan, np.nan, 100])
        self.assertTrue(table["CI Low (%)"].iloc[1:3].isna().all())
        ax = Figure().add_subplot()
        draw_proportions(ax, table, errors=False, labels=True, counts=True, fixed_scale=True)
        self.assertEqual(ax.get_ylim(), (0., 100.))
        self.assertEqual(len(ax.patches), 1)
        self.assertEqual(ax.get_xlim(), (0., .35))
        self.assertEqual(len(ax.collections), 0)

    def test_conditions_and_validation(self):
        x = pd.Series([1., 2., 3.])
        y = pd.Series([10., 10., 20.])
        for op, count in [(">", 1), ("≥", 3), ("=", 2), ("≤", 2), ("<", 0)]:
            self.assertEqual(proportion_table(x, y, op, "10").Matched.sum(), count)
        for opts in [dict(width="-1"), dict(start="2", end="1"), dict(minimum="2.1"),
                     dict(method="Bootstrap", iterations="0"), dict(method="other")]:
            with self.assertRaises(ValueError):
                proportion_table(x, y, "≥", "10", **opts)
        with self.assertRaises(ValueError):
            proportion_table(x, y, "Between", 20, upper=5)
        with self.assertRaises(ValueError):
            proportion_table(x, y * np.nan, "≥", 1)


class ProportionWindowTests(unittest.TestCase):
    def test_menu_switch_and_export(self):
        from tksheet import Sheet
        from ui.main_window_i18n import ModernExcelAnalyzerGUI
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        errors = []
        self.root.report_callback_exception = lambda *args: errors.append(args[1])
        app = ModernExcelAnalyzerGUI(self.root)
        menu = self.root.nametowidget(self.root["menu"])
        analysis = self.root.nametowidget(menu.entrycget("Analysis", "menu"))
        data = pd.DataFrame({"Site": list("ABCDE"), "Age": [1., 2., 12., 15., 20.],
                             "Ni": [1., 2., 4., 5., np.nan]})
        original = data.copy()
        app.x_col_var.set("Age")
        app.y_col_var.set("Ni")
        with patch.object(app.global_data_manager, "get_current_data", return_value=data):
            analysis.invoke("Proportion Analysis")
        self.assertFalse(errors)
        win = app.chart_controller.chart_windows[-1]
        win.withdraw()
        self.assertTrue(win.save.instate(["disabled"]))
        self.assertFalse(win.widgets["iterations"][1].winfo_manager())
        for key, value in dict(width="10", threshold="5", start="0").items():
            win.fields[key].set(value)
        win.plot.invoke()
        self.assertEqual(win.table.Method.iloc[0], "Wilson 95% CI")
        self.assertEqual(win.table.Percent.tolist(), [0, 50])
        win.fields["method"].set("Bootstrap")
        self.root.after(540, self.root.quit)
        self.root.mainloop()
        self.assertTrue(win.widgets["iterations"][1].winfo_manager())
        self.assertIn("zero-width", win.notice.cget("text"))
        self.assertEqual(win.table.Iterations.iloc[0], 10000)
        self.assertEqual([bar.get_height() for bar in win.ax.patches], [0, 50])
        win.toggle.invoke()
        win.toggle.invoke()
        win.view.invoke()
        popup = next(w for w in win.winfo_children() if isinstance(w, tk.Toplevel))
        tabs = next(w for w in popup.winfo_children() if isinstance(w, ttk.Notebook))
        self.assertEqual(tabs.index("current"), 0)
        self.assertEqual(tabs.tab(0, "text"), "Matched Samples (1)")
        self.assertEqual(tabs.tab(1, "text"), "Bin Summary (2)")
        page = tabs.nametowidget(tabs.select())
        sheet = next(w for w in page.winfo_children() if isinstance(w, Sheet))
        self.assertEqual(sheet.headers(), list(data.columns))
        self.assertEqual(sheet.get_sheet_data(), [["D", 15., 5.]])
        export = next(button for frame in popup.winfo_children() for button in frame.winfo_children()
                      if isinstance(button, ttk.Button) and button["text"] == "Export")
        snapshot = win.table.copy()
        win.fields["threshold"].set("99")
        win.plot.invoke()
        self.assertEqual(win.matched_mask.sum(), 0)
        win.view.invoke()
        empty = next(w for w in win.winfo_children() if isinstance(w, tk.Toplevel) and w != popup)
        empty_tabs = next(w for w in empty.winfo_children() if isinstance(w, ttk.Notebook))
        self.assertEqual(empty_tabs.tab(0, "text"), "Matched Samples (0)")
        with tempfile.TemporaryDirectory() as folder, patch("tkinter.messagebox.showerror") as error:
            for tab, expected in enumerate((data.iloc[[3]].reset_index(drop=True), snapshot)):
                tabs.select(tab)
                for ext in ("csv", "xlsx"):
                    path = Path(folder) / (f"results-{tab}." + ext)
                    with patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)):
                        export.invoke()
                    error.assert_not_called()
                    reader = pd.read_csv if ext == "csv" else pd.read_excel
                    pd.testing.assert_frame_equal(reader(path).fillna(""), expected, check_dtype=False)
        image = io.BytesIO()
        win.canvas.figure.savefig(image, format="png")
        self.assertTrue(image.getvalue().startswith(b"\x89PNG"))
        win.fields["iterations"].set("invalid")
        win.plot.invoke()
        self.assertTrue(win.view.instate(["disabled"]))
        win.fields["method"].set("Wilson")
        win.plot.invoke()
        self.assertFalse(win.view.instate(["disabled"]))
        self.root.after(250, self.root.quit)
        self.root.mainloop()
        self.assertFalse(errors)
        pd.testing.assert_frame_equal(data, original)
