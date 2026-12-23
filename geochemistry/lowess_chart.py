"""
LOWESS chart window - geochemistry/lowess_chart.py
Same window layout as ChartController (chart on the left, axis control panel on the right).
Draws the data points, the LOWESS curve and (optionally) its confidence band.
"""

import tkinter as tk

import pandas as pd
from matplotlib.figure import Figure
from interactive.axis_length_control import embed_chart

from ui.chart_controller import apply_scientific_journal_style

CURVE_COLOR = '#A4262C'
BAND_COLOR = '#D9868A'
POINT_EDGE = '#B5B5B5'


def show_lowess_chart(main_window, points: pd.DataFrame, result: pd.DataFrame, params: dict):
    """
    points   DataFrame with columns [x_column, y_column] (valid points used in the fit)
    result   output of lowess_bootstrap()
    """
    x_col, y_col = params['x_column'], params['y_column']
    root = main_window.root

    win = tk.Toplevel(root)
    win.title(f"[Scientific] LOWESS - {x_col} vs {y_col}")
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    w, h = min(1350, int(sw * 0.9)), min(750, int(sh * 0.85))
    win.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")
    win.minsize(min(800, w), min(500, h))
    win.configure(bg='white')
    win.lift()
    win.attributes('-topmost', True)
    win.after(100, lambda: win.attributes('-topmost', False))
    if hasattr(main_window, 'chart_controller'):
        main_window.chart_controller.chart_windows.append(win)

    # ---- figure (Figure instead of pyplot, so closed windows release memory)
    fig = Figure(figsize=(8, 6))
    ax = fig.add_subplot(111)
    apply_scientific_journal_style(fig, ax)
    draw_lowess(ax, points, result, params)

    label = getattr(main_window.chart_controller, '_get_axis_label', lambda c: c)
    ax.set_xlabel(label(x_col), fontsize=12, fontweight='bold')
    ax.set_ylabel(label(y_col), fontsize=12, fontweight='bold')
    ax.set_title(f"{x_col} vs {y_col} (LOWESS)", fontweight='bold', fontsize=14, pad=20)
    fig.tight_layout()

    embed_chart(win, ax, points, x_col, y_col, "LOWESS Curve", _summary_text(points, params))
    return win


def draw_lowess(ax, points, result, params):
    x_col, y_col = params['x_column'], params['y_column']

    ax.scatter(points[x_col], points[y_col], s=28, facecolors='none',
               edgecolors=POINT_EDGE, linewidths=0.8, zorder=1, label='Data')

    if params.get('n_boot', 0) > 0:
        if params.get('band_type') == '2sigma':
            lo = result['y_fit'] - 2 * result['boot_sd']
            hi = result['y_fit'] + 2 * result['boot_sd']
            band_label = 'LOWESS ±2σ'
        else:
            lo, hi = result['ci_low'], result['ci_high']
            band_label = f"{params.get('ci_level', 95)}% CI"
        ax.fill_between(result['x'], lo, hi, color=BAND_COLOR, alpha=0.35,
                        linewidth=0, zorder=2, label=band_label)

    ax.plot(result['x'], result['y_fit'], color=CURVE_COLOR, lw=2.5, zorder=3,
            label=f"LOWESS (frac={params['frac']:.2f})")

    ax.legend(loc='best', frameon=True, fontsize=9)


def _summary_text(points, params):
    parts = [f"n = {len(points)}", f"frac = {params['frac']:.2f}",
             "robust" if params['it'] > 0 else "non-robust"]
    if params.get('n_boot', 0) > 0:
        band = '±2σ' if params['band_type'] == '2sigma' else f"{params['ci_level']}% CI"
        method = 'quick' if params.get('fast') else 'precise'
        parts.append(f"bootstrap = {params['n_boot']} ({band}, {method})")
    if params.get('_elapsed') is not None:
        parts.append(f"time = {params['_elapsed']:.1f} s")
    return "  |  ".join(parts)
