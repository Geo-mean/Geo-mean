import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

from geochemistry.bootstrap_median_window_analyzer import (
    BootstrapMedianWindowAnalyzer, parse_percentile, run_bootstrap_median_window_analysis,
)


def sample_data():
    return pd.DataFrame({"Age": np.arange(21), "ThU": np.arange(21) ** 2})


def parameters():
    return dict(age_column="Age", target_column="ThU", window_size=10,
                step_size=5, min_age=0, max_age=30, min_samples=5)


class PercentileTests(unittest.TestCase):
    def test_single_percentage(self):
        for text, value in (("0", 0), ("100", 100), ("90%", 90), (" 2.5％ ", 2.5)):
            self.assertEqual(parse_percentile(text), value)
        for text in ("", "10,50,90", "-1", "101", "inf", "nan", "50%%", None):
            with self.assertRaises(ValueError):
                parse_percentile(text)

    def test_estimates_and_errors(self):
        data = sample_data()
        original = data.copy()
        params = dict(parameters(), n_bootstrap=100)
        for q in (0, 2.5, 50, 90, 97.5, 100):
            result = run_bootstrap_median_window_analysis(data, dict(params, percentile=q))
            suffix = "median" if q == 50 else f"P{q}"
            self.assertEqual(result.columns.tolist(), [
                "Age", f"ThU_{suffix}", f"Age-ThU_{suffix}", "std_error",
                "sample_count", "window_low", "window_high",
            ])
            self.assertEqual(result.sample_count.tolist(), [11, 11, 11, 6, 1])
            for _, row in result.iterrows():
                values = data.ThU[data.Age.between(row.window_low, row.window_high)].to_numpy()
                if len(values) < params["min_samples"]:
                    self.assertTrue(np.isnan(row[f"ThU_{suffix}"]))
                    self.assertTrue(np.isnan(row.std_error))
                    continue
                rng = np.random.RandomState(42)
                samples = [rng.choice(values, len(values)) for _ in range(params["n_bootstrap"])]
                estimates = [np.percentile(sample, q) for sample in samples]
                self.assertAlmostEqual(row[f"ThU_{suffix}"], np.mean(estimates))
                self.assertAlmostEqual(row.std_error, 2 * np.std(estimates))
        pd.testing.assert_frame_equal(data, original)

    def test_legacy_default_and_batching(self):
        self.assertEqual(BootstrapMedianWindowAnalyzer().n_bootstrap, 10000)
        params = dict(parameters(), n_bootstrap=50)
        implicit = run_bootstrap_median_window_analysis(sample_data(), params)
        explicit = run_bootstrap_median_window_analysis(sample_data(), dict(params, percentile=50))
        pd.testing.assert_frame_equal(implicit, explicit, check_exact=True)
        values = np.arange(301, dtype=float)
        rng = np.random.RandomState(42)
        original = [np.median(values[rng.randint(0, len(values), size=len(values))])
                    for _ in range(1000)]
        actual = BootstrapMedianWindowAnalyzer(1000)._bootstrap_percentiles(values)
        np.testing.assert_array_equal(actual, original)


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


class PercentileWindowTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def test_dialog_and_moving_average(self):
        from ui.moving_window_dialog import SimpleMovingWindowDialog

        for regular in (True, False):
            dialog = SimpleMovingWindowDialog(self.root, ["Age", "ThU"], show_method_options=regular)
            dialog.dialog.withdraw()
            for key, value in parameters().items():
                getattr(dialog, key + "_var").set(str(value))
            if regular:
                self.assertFalse(hasattr(dialog, "percentile_var"))
                self.assertNotIn("percentile", dialog.get_parameters())
            else:
                self.assertEqual(dialog.get_parameters()["percentile"], 50)
                dialog.percentile_var.set("50,90")
                self.assertFalse(dialog.validate_parameters()[0])
                dialog.percentile_var.set("97.5")
                self.assertTrue(dialog.validate_parameters()[0])
                self.assertEqual(dialog.get_parameters()["percentile"], 97.5)
            dialog.on_cancel()

    def test_chart_and_export(self):
        from matplotlib.backends.backend_tkagg import NavigationToolbar2Tk
        import matplotlib.pyplot as plt
        from ui.main_window_i18n import ModernExcelAnalyzerGUI

        app = ModernExcelAnalyzerGUI(self.root)
        app.moving_window_integration = SimpleNamespace()
        menu = self.root.nametowidget(self.root["menu"])
        analysis = self.root.nametowidget(menu.entrycget("Analysis", "menu"))
        self.assertIsNotNone(analysis.index("Bootstrap Percentile Window"))
        params = dict(parameters(), percentile=97.5, n_bootstrap=100)
        frame = run_bootstrap_median_window_analysis(sample_data(), params)
        with patch("tkinter.messagebox.showerror") as error, patch("tkinter.messagebox.showinfo"):
            app._handle_bootstrap_median_results(frame, params)
            error.assert_not_called()
            window = app.chart_controller.chart_windows[-1]
            window.withdraw()
            toolbar = next(w for w in descendants(window) if isinstance(w, NavigationToolbar2Tk))
            ax = toolbar.canvas.figure.axes[0]
            self.addCleanup(plt.close, toolbar.canvas.figure)
            self.assertIn("P97.5", ax.get_title())
            self.assertIn("P97.5", ax.get_ylabel())
            np.testing.assert_allclose(ax.lines[0].get_ydata(), frame["ThU_P97.5"])
            for i, segment in enumerate(ax.collections[0].get_segments()[:-1]):
                expected = frame["ThU_P97.5"][i] + np.array([-1, 1]) * frame.std_error[i]
                np.testing.assert_allclose(segment[:, 1], expected)
            toolbar.canvas.axis_controller._view_data()
            error.assert_not_called()
            export = next(w for w in descendants(window)
                          if isinstance(w, tk.Button) and w["text"] == "Export")
            with tempfile.TemporaryDirectory() as folder:
                for ext in ("csv", "xlsx"):
                    path = Path(folder) / ("results." + ext)
                    with patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)):
                        export.invoke()
                    error.assert_not_called()
                    saved = pd.read_csv(path) if ext == "csv" else pd.read_excel(path)
                    pd.testing.assert_frame_equal(frame, saved, check_dtype=False)
            self.root.update_idletasks()
