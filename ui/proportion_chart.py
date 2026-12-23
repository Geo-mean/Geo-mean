"""Per-bin proportions and pointwise confidence intervals for numeric conditions."""
import operator

import numpy as np
import pandas as pd
from matplotlib.font_manager import get_font_names
from matplotlib.text import Annotation
from matplotlib.ticker import PercentFormatter
from statsmodels.stats.proportion import proportion_confint

from ui.chart_controller import apply_scientific_journal_style
from ui.histogram_chart import histogram_table, _number

COMPARISONS = {"≥": operator.ge, ">": operator.gt, "≤": operator.le,
               "<": operator.lt, "=": operator.eq}
OPERATORS = (*COMPARISONS, "Between")
METHODS = ("Wilson", "Bootstrap")
SEED = 42


def _integer(value, label, minimum, maximum=None):
    number = _number(value, label)
    if not number.is_integer() or number < minimum or (maximum and number > maximum):
        bounds = f"from {minimum} to {maximum}" if maximum else f"of at least {minimum}"
        raise ValueError(f"{label} must be an integer {bounds}.")
    return int(number)


def _intervals(k, n, method, iterations):
    if method == "Wilson":
        low, high = proportion_confint(k, n, alpha=.05, method="wilson")
        # Suppress round-off at exact endpoints.
        return np.where(k == 0, 0., low), np.where(k == n, 1., high)

    # Resampling n binary indicators with replacement gives exactly Binomial(n, k/n).
    # Work one bin at a time without materializing an iterations-by-samples array.
    limits = np.empty((2, len(n)))
    for i, (hits, size) in enumerate(zip(k, n)):
        # Equal counts yield identical intervals, even when other bins are filtered.
        rng = np.random.default_rng([SEED, int(size), int(hits)])
        draws = rng.binomial(size, hits / size, size=iterations)
        limits[:, i] = np.percentile(draws, [2.5, 97.5]) / size
    return limits


def proportion_table(x, y, comparison, threshold, *, upper="", width="", start="",
                     end="", minimum=1, method="Wilson", iterations=10000, return_mask=False):
    """Return all bins and optionally the positional mask of the samples counted as matches."""
    if method not in METHODS:
        raise ValueError("Select Wilson or Bootstrap.")
    if method == "Bootstrap":
        iterations = _integer(iterations, "Iterations", 100, 100000)
    minimum = _integer(minimum, "Minimum n", 1)
    cutoff = _number(threshold, "Threshold")
    x_values, y_values = (pd.to_numeric(s, errors="coerce").to_numpy(dtype=float, na_value=np.nan)
                          for s in (x, y))
    valid_x = np.isfinite(x_values)
    valid = valid_x & np.isfinite(y_values)
    if not valid_x.any():
        raise ValueError("Select an X column with numeric values.")

    if comparison == "Between":
        ceiling = _number(upper, "Upper threshold")
        if ceiling < cutoff:
            raise ValueError("Upper threshold must be at least the lower threshold.")
        meets = (y_values >= cutoff) & (y_values <= ceiling)
        condition = f"{cutoff!r} ≤ {y.name} ≤ {ceiling!r}"
    elif comparison in COMPARISONS:
        meets = COMPARISONS[comparison](y_values, cutoff)
        condition = f"{y.name} {comparison} {cutoff!r}"
    else:
        raise ValueError("Select a condition.")

    # Anchor bins on X before dropping missing Y, so changing Y preserves boundaries.
    bins = histogram_table(x_values[valid_x], "Bin Width" if width.strip() else "Automatic",
                           width, start, end)
    edges = np.r_[bins.Lower.to_numpy(), bins.Upper.iloc[-1]]
    # Both outer edges are included. Minimum n affects visibility only.
    in_range = valid & (x_values >= edges[0]) & (x_values <= edges[-1])
    matched = in_range & meets
    n = np.histogram(x_values[in_range], bins=edges)[0]
    k = np.histogram(x_values[matched], bins=edges)[0]
    present = n > 0
    if not present.any():
        raise ValueError("No valid X/Y pairs in range. Check columns and limits.")
    percent, low, high = np.full((3, len(n)), np.nan)
    percent[present] = 100 * k[present] / n[present]
    lo, hi = _intervals(k[present], n[present], method, iterations)
    low[present], high[present] = 100 * lo, 100 * hi
    status = np.where(~present, "No data", np.where(n < minimum, "Below minimum", "Shown"))
    result = pd.DataFrame({
        "Lower": edges[:-1], "Upper": edges[1:], "Valid": n, "Matched": k,
        "Percent": percent, "CI Low (%)": low, "CI High (%)": high,
        "Status": status, "Invalid Y": bins.Count.to_numpy() - n,
        "Method": f"{method} 95% CI", "X variable": str(x.name), "Condition": condition,
        "Minimum n": minimum,
    })
    if method == "Bootstrap":
        result["Iterations"] = iterations
        result["Seed"] = SEED
        boundary = present & ((k == 0) | (k == n))
        result["CI note"] = np.where(boundary, "Zero width: all or none matched", "")
    return (result, matched) if return_mask else result


class _SampleLabel(Annotation):
    """Keep the fraction together when a resize leaves little space above a bin."""

    def __init__(self, xy, width, matched, valid, percent, font):
        self.bin_width = width
        self.fraction = f"{matched}/{valid}"
        value = f"{percent:.1f}".removesuffix(".0")
        self.share = f"（{value}%）" if font else f" ({value}%)"
        super().__init__(self.fraction + self.share, xy, xytext=(0, 5),
                         textcoords="offset points", ha="center", fontsize=9, family=font,
                         clip_on=False)

    def draw(self, renderer):
        # Measure at the current zoom and output DPI, including saved figures.
        label = self.fraction + self.share
        font = self.get_fontproperties().copy()
        font.set_size(9)
        needed = renderer.get_text_width_height_descent(label, font, False)[0]
        available = self.axes.bbox.width * self.bin_width / abs(self.axes.viewLim.width)
        available -= renderer.points_to_pixels(3)
        if needed > available:
            label = self.fraction + "\n" + self.share.strip()
            needed = max(renderer.get_text_width_height_descent(line, font, False)[0]
                         for line in label.splitlines())
        self.set_fontsize(max(7, min(9, 9 * available / needed)))
        self.set_text(label)
        super().draw(renderer)


def draw_proportions(ax, table, *, errors=True, counts=False, labels=False, grid=False,
                     fixed_scale=False):
    ax.clear()
    ax.set_axis_on()
    apply_scientific_journal_style(ax.figure, ax)
    ax.grid(False, which="both")
    ax.grid(grid, axis="y")
    rows = table[table.Status == "Shown"]
    width = (rows.Upper - rows.Lower).to_numpy()
    center = rows.Lower.to_numpy() + width / 2
    heights = rows.Percent.to_numpy()
    ax.bar(center, heights, width=width * .94, color="#5485ab",
           edgecolor="#244865", linewidth=.65)
    top = heights
    if errors:
        top = rows["CI High (%)"].to_numpy()
        bottom = rows["CI Low (%)"].to_numpy()
        ax.errorbar(center, heights, yerr=[heights - bottom, top - heights],
                    fmt="none", ecolor="#132b40", capsize=3, elinewidth=1.25)
    # A zero has a visible baseline marker. Empty and excluded bins stay blank.
    zeros = heights == 0
    if zeros.any():
        ax.plot(center[zeros], heights[zeros], "o", ms=4, color="#244865",
                clip_on=False, zorder=4)
    if counts:
        font = "Microsoft YaHei" if "Microsoft YaHei" in get_font_names() else None
        for x, y, w, k, n, pct in zip(center, top, width, rows.Matched, rows.Valid, heights):
            ax.add_artist(_SampleLabel((x, y), w, k, n, pct, font))
    elif labels:
        for x, y, pct in zip(center, top, heights):
            ax.annotate(f"{pct:.1f}%", (x, y), xytext=(0, 5), textcoords="offset points",
                        ha="center", fontsize=9)
    if rows.empty:
        ax.text(.5, .5, "No bins meet the minimum sample size.", transform=ax.transAxes,
                ha="center", color="#475569")
    ax.set_xlim(table.Lower.iloc[0], table.Upper.iloc[-1])
    label_lines = 2 if counts else int(labels)
    padding = .08 + .08 * label_lines
    ymax = max(1, np.max(top, initial=0)) * (1 + padding) if top.any() else 100
    ax.set_ylim(0, 100 if fixed_scale else ymax)
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=100))
    if not fixed_scale and ymax > 100:
        ax.set_yticks(np.arange(0, 101, 20))
    ax.set_xlabel(table["X variable"].iloc[0], fontweight="bold")
    ax.set_ylabel("Proportion (%)", fontweight="bold")
    title = table.Condition.iloc[0]
    if errors:
        title += "   |   " + table.Method.iloc[0]
    extra = 12 * label_lines if fixed_scale else 0
    ax.set_title(title, pad=14 + extra, parse_math=False)
