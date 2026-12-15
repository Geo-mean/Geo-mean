"""Single-variable histogram statistics and rendering for the Plot menu."""
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
import math

import numpy as np
import pandas as pd
from matplotlib.ticker import MaxNLocator, PercentFormatter

from ui.chart_controller import apply_scientific_journal_style


MAX_BINS = 1000
METHODS = ("Automatic", "Bin Width", "Bin Count")
STATISTICS = ("Count", "Percentage", "Density")


class NoSamplesError(ValueError):
    """The selected column or closed interval contains no usable samples."""


def finite_values(series):
    values = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float, na_value=np.nan)
    return values[np.isfinite(values)]


def _number(text, label):
    try:
        value = float(text)
    except (ValueError, TypeError):
        raise ValueError(f"Enter a number for {label}.") from None
    if not math.isfinite(value):
        raise ValueError(f"{label} must be finite.")
    return value


def _edges(values, method, parameter, left, right):
    first = float(values.min()) if left is None else left
    high = float(values.max()) if right is None else right
    if first == high and method != "Bin Width":
        # Expand a constant sample only on sides without a user-specified limit.
        if left is not None:
            high += 1
        elif right is not None:
            first -= 1
        else:
            first, high = first - 0.5, high + 0.5
        if method == "Automatic":
            return np.array([first, high])
    if method == "Bin Count":
        count = _number(parameter, method)
        if not count.is_integer() or not 1 <= count <= MAX_BINS:
            raise ValueError(f"Bin Count must be an integer from 1 to {MAX_BINS}.")
        start_decimal = Decimal(str(first))
        span = Decimal(str(high)) - start_decimal
        count = int(count)
        return np.array([float(start_decimal + span * i / count) for i in range(count + 1)])
    if method == "Automatic":
        target = min(60, max(5, math.ceil(math.sqrt(len(values)))))
        step = (high - first) / target
        if not math.isfinite(step) or step <= 0:
            raise ValueError("The data range is outside the supported numeric range.")
        scale = 10.0 ** math.floor(math.log10(step))
        width = next((s * scale for s in (1, 2, 2.5, 5, 10) if s * scale >= step), step)
    elif method == "Bin Width":
        width = _number(parameter, method)
        if width <= 0:
            raise ValueError("Bin Width must be positive.")
    else:
        raise ValueError("Select a binning method.")

    # Decimal steps keep values like 0.3 on the intended side of a 0.1 boundary.
    step = Decimal(str(width))
    origin = Decimal(str(first))
    if left is None:
        origin = (origin / step).to_integral_value(rounding=ROUND_FLOOR) * step
    n = ((Decimal(str(high)) - origin) / step).to_integral_value(rounding=ROUND_CEILING)
    if n == 0 and right is not None:
        origin -= step
    if n > MAX_BINS:
        raise ValueError(f"More than {MAX_BINS} bins. Increase the width or start value.")
    edges = np.array([float(origin + i * step) for i in range(max(1, int(n)) + 1)])
    if right is not None:
        # Keep the last bin within the requested range, even for a partial step.
        edges[-1] = right
    return edges


def histogram_table(values, method="Automatic", parameter="", start="", end=""):
    """Filter finite samples inclusively before computing bins and normalization."""
    left = _number(start, "Start Value") if start.strip() else None
    right = _number(end, "End Value") if end.strip() else None
    if left is not None and right is not None and left >= right:
        raise ValueError("Start Value must be less than End Value.")
    if not len(values):
        raise NoSamplesError("No finite values in this column. Choose another variable.")
    if left is not None:
        values = values[values >= left]
    if right is not None:
        values = values[values <= right]
    if not len(values):
        raise NoSamplesError("No samples in this range. Adjust the limits.")
    edges = _edges(values, method, parameter, left, right)
    widths = np.diff(edges)
    if not np.all(np.isfinite(widths) & (widths > 0)):
        raise ValueError("Cannot represent these bins. Try a wider bin width.")
    counts, _ = np.histogram(values, bins=edges)
    if counts.sum() != len(values):
        raise ValueError("The bin edges do not cover all samples. Check the range.")
    fraction = counts / len(values)
    return pd.DataFrame({
        "Lower": edges[:-1], "Upper": edges[1:], "Count": counts,
        "Percentage": fraction * 100, "Density": fraction / widths,
    })


def draw_histogram(ax, table, variable, statistic):
    ax.clear()
    apply_scientific_journal_style(ax.figure, ax)
    ax.grid(False, axis="x", which="both")
    ax.grid(False, axis="y", which="minor")
    ax.bar(table["Lower"], table[statistic], width=table["Upper"] - table["Lower"],
           align="edge", color="#42749b", edgecolor="#193d5b", linewidth=0.65)
    ax.margins(x=0.015, y=0.08)
    ax.set_ylim(bottom=0)
    if statistic == "Count":
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    elif statistic == "Percentage":
        ax.yaxis.set_major_formatter(PercentFormatter(xmax=100))
    ax.set_title(f"{variable}  (n = {table['Count'].sum():,})", pad=16)
    ax.set_xlabel(variable, fontweight="bold")
    ax.set_ylabel("Percentage (%)" if statistic == "Percentage" else statistic,
                  fontweight="bold")
