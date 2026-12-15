import io
import tkinter as tk
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from ui.histogram_chart import NoSamplesError, finite_values, histogram_table


class HistogramTests(unittest.TestCase):
    def test_finite_values(self):
        values = finite_values(pd.Series(["0.2", "BDL", None, np.inf, -np.inf, 0]))
        np.testing.assert_equal(values, [0.2, 0])

    def test_automatic(self):
        for values in (np.array([6e-11, 6.800000000000001e-11]),
                       np.linspace(5, 3670, 564), np.linspace(-4, 3, 100),
                       np.array([2.4]), np.zeros(5)):
            table = histogram_table(values)
            self.assertEqual(table.Count.sum(), len(values))
            self.assertAlmostEqual(table.Percentage.sum(), 100)
            self.assertAlmostEqual((table.Density * (table.Upper - table.Lower)).sum(), 1)

    def test_width_and_count(self):
        data = np.array([0, .1, .2, .3, .4])
        table = histogram_table(data, "Bin Width", "0.1", "0")
        self.assertEqual(table.Count.tolist(), [1, 1, 1, 2])
        table = histogram_table(data, "Bin Count", "4", "0")
        self.assertEqual(table.Count.tolist(), [1, 1, 1, 2])
        table = histogram_table(data, "Bin Count", "5", "-0.1")
        self.assertEqual(len(table), 5)
        self.assertEqual(table.Lower.iloc[0], -.1)
        self.assertEqual(table.Count.sum(), 5)

    def test_closed_range_and_normalization(self):
        data = np.array([5, 10, 11, 11, 15, 21, 24, 25, 30])
        for method, parameter in (("Automatic", ""), ("Bin Count", "3"), ("Bin Width", "10")):
            table = histogram_table(data, method, parameter, "11", "24")
            self.assertEqual(table.Lower.iloc[0], 11)
            self.assertEqual(table.Upper.iloc[-1], 24)
            self.assertEqual(table.Count.sum(), 5)
            self.assertAlmostEqual(table.Percentage.sum(), 100)
            self.assertAlmostEqual((table.Density * (table.Upper - table.Lower)).sum(), 1)
        self.assertEqual(table.Count.tolist(), [3, 2])
        np.testing.assert_allclose(table.Density, [3 / 50, 2 / 15])
        np.testing.assert_equal(data, [5, 10, 11, 11, 15, 21, 24, 25, 30])

    def test_one_sided_bounds(self):
        data = np.array([5, 11, 21, 25])
        for method, parameter in (("Automatic", ""), ("Bin Count", "3"), ("Bin Width", "5")):
            for start, end, n in (("11", "", 3), ("", "11", 2), ("", "5", 1), ("25", "", 1)):
                table = histogram_table(data, method, parameter, start, end)
                self.assertEqual(table.Count.sum(), n)
                if start:
                    self.assertEqual(table.Lower.iloc[0], float(start))
                if end:
                    self.assertEqual(table.Upper.iloc[-1], float(end))
        with self.assertRaises(NoSamplesError):
            histogram_table(data, start="12", end="20")

    def test_invalid_settings(self):
        with self.assertRaises(ValueError):
            histogram_table(np.array([]))
        for args in (("Bin Width", "0"), ("Bin Width", "1e-15"),
                     ("Bin Count", "1.5"), ("Bin Count", "inf"),
                     ("Automatic", "", "6", "6"), ("Automatic", "", "9", "7"),
                     ("Automatic", "", "", "nan"), ("Bin Width", "-", "")):
            with self.assertRaises(ValueError):
                histogram_table(np.array([5, 10]), *args)


class PlotMenuTests(unittest.TestCase):
    def setUp(self):
        from ui.main_window_i18n import ModernExcelAnalyzerGUI

        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args[1])
        self.app = ModernExcelAnalyzerGUI(self.root)
        self.menu = self.root.nametowidget(self.root["menu"])
        self.assertEqual([self.menu.entrycget(i, "label") for i in range(1, 5)],
                         ["File", "Edit", "Plot", "Process"])
        self.plot = self.root.nametowidget(self.menu.entrycget(3, "menu"))

    def tearDown(self):
        self.assertFalse(self.errors)

    def open_plot(self, frame):
        with patch.object(self.app.global_data_manager, "get_current_data", return_value=frame):
            self.plot.invoke("Histogram")
        win = self.app.chart_controller.chart_windows[-1]
        win.withdraw()
        return win

    def refresh(self):
        self.root.after(360, self.root.quit)
        self.root.mainloop()
        self.assertFalse(self.errors)

    def test_independent_variable(self):
        data = pd.DataFrame({"Site": ["A"] * 1000, "Age": np.arange(1000.),
                             "T/P": np.r_[np.ones(800), np.full(200, np.nan)]})
        original = data.copy()
        self.app.x_col_var.set("Age")
        self.app.y_col_var.set("T/P")
        win = self.open_plot(data)
        self.assertEqual(win.table.Count.sum(), 1000)
        win.selector.current(1)
        win.selector.event_generate("<<ComboboxSelected>>")
        self.assertEqual(win.table.Count.sum(), 800)
        self.assertEqual(self.app.x_col_var.get(), "Age")
        self.assertEqual(self.app.y_col_var.get(), "T/P")
        pd.testing.assert_frame_equal(data, original)

    def test_live_panel_and_range(self):
        win = self.open_plot(pd.DataFrame({"Age": [0., 100., 200., 400.]}))
        win.method_box.current(1)
        win.method_box.event_generate("<<ComboboxSelected>>")
        win.parameter.set("100")
        win.start.set("0")
        win.stat_box.current(1)
        win.stat_box.event_generate("<<ComboboxSelected>>")
        self.refresh()
        self.assertEqual([bar.get_height() for bar in win.ax.patches], [25] * 4)
        win.start.set("11")
        self.refresh()
        self.assertEqual(win.table.Count.sum(), 3)
        win.end.set("10")
        self.refresh()
        self.assertIsNone(win.table)
        self.assertTrue(win.save.instate(["disabled"]))
        win.end.set("")
        win.start.set("0")
        win.method_box.current(2)
        win.method_box.event_generate("<<ComboboxSelected>>")
        win.parameter.set("2")
        win.stat_box.current(2)
        win.stat_box.event_generate("<<ComboboxSelected>>")
        self.refresh()
        self.assertEqual(len(win.ax.patches), 2)
        self.assertEqual(win.ax.get_ylabel(), "Density")
        self.assertTrue(win.ax.axison)
        win.limits[0].set("10")
        win.apply.invoke()
        self.assertEqual(win.ax.get_xlim()[0], 10)
        win.toggle.invoke()
        win.toggle.invoke()
        win.view.invoke()
        image = io.BytesIO()
        win.canvas.figure.savefig(image, format="png")
        self.assertTrue(image.getvalue().startswith(b"\x89PNG"))
        win._reset()
        self.assertEqual(win.ax.get_ylabel(), "Count")

    def test_range_summary_and_reset(self):
        win = self.open_plot(pd.DataFrame({"Age": [5, 11, 20, 21, 25, np.inf, np.nan]}))
        win.start.set("11")
        win.end.set("21")
        self.refresh()
        self.assertIn("Included: 3", win.summary.cget("text"))
        self.assertIn("Out of range: 2", win.summary.cget("text"))
        self.assertIn("Invalid: 2", win.summary.cget("text"))
        self.assertIn("n = 3", win.ax.get_title())
        win.limits[0].set("15")
        win.apply.invoke()
        self.assertEqual(win.table.Count.sum(), 3)
        win.start.set("30")
        win.end.set("40")
        self.refresh()
        self.assertIn("Included: 0", win.summary.cget("text"))
        self.assertIn("Out of range: 5", win.summary.cget("text"))
        self.assertTrue(win.view.instate(["disabled"]))
        win._reset()
        self.assertEqual((win.start.get(), win.end.get()), ("", ""))
        self.assertEqual(win.table.Count.sum(), 5)

    def test_missing_data_and_scatter(self):
        with patch.object(self.app.global_data_manager, "get_current_data", return_value=None), \
                patch.object(self.app, "show_warning_message") as warn:
            self.plot.invoke("Histogram")
            warn.assert_called_once()
        self.app.data = pd.DataFrame({"Age": [1, 2], "Y": [3, 4]})
        self.app.x_col_var.set("Age")
        self.app.y_col_var.set("Y")
        with patch.object(self.app.data_manager, "validate_data_for_operation", return_value=(True, "")), \
                patch.object(self.app.chart_controller, "generate_chart", return_value=(True, "")) as generate:
            self.plot.invoke("Scatter Plot")
            self.assertEqual(generate.call_args.args[1:], ("Age", "Y", "Scatter Plot"))
