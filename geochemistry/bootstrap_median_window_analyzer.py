"""Bootstrap percentile windows. Keep the original median API and P50 column names."""

import pandas as pd
import numpy as np
from typing import Dict, Optional, Callable


def parse_percentile(value):
    """Accept a single percentage, optionally followed by a percent sign."""
    if isinstance(value, str):
        value = value.strip()
        if value.endswith(("%", "％")):
            value = value[:-1].strip()
    message = "Enter one percentile from 0 to 100, e.g. 50, 90 or 97.5."
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(message) from None
    if not 0 <= number <= 100:
        raise ValueError(message)
    return number if number else 0.0


def percentile_label(percentile):
    return "P" + np.format_float_positional(float(percentile), trim="-")


def percentile_column(target_column, percentile):
    suffix = "median" if percentile == 50 else percentile_label(percentile)
    return f"{target_column}_{suffix}"


class BootstrapMedianWindowAnalyzer:
    """Estimate one percentile using the legacy median window and error conventions."""

    def __init__(self, n_bootstrap: int = 10000, percentile: float = 50):
        if n_bootstrap < 1:
            raise ValueError("At least one bootstrap resample is required.")
        self.n_bootstrap = n_bootstrap
        self.percentile = parse_percentile(percentile)
        self.label = percentile_label(self.percentile)

    def analyze(self,
                data: pd.DataFrame,
                age_column: str,
                target_column: str,
                window_size: float,
                step_size: float,
                min_age: float,
                max_age: float,
                min_samples: int = 5,
                progress_callback: Optional[Callable] = None) -> Optional[pd.DataFrame]:
        """
        Execute Bootstrap percentile moving window analysis

        Parameters:
            data: Input data
            age_column: Age column name
            target_column: Target column name
            window_size: Window size
            step_size: Step size
            min_age: Minimum age
            max_age: Maximum age
            min_samples: Minimum sample size
            progress_callback: Progress callback function

        Returns:
            Result DataFrame, same format as moving window analysis
        """
        try:
            print(f"[BOOTSTRAP-{self.label}] Starting analysis...")
            print(
                f"[BOOTSTRAP-{self.label}] Parameters: window={window_size}, step={step_size}, range={min_age}-{max_age}")
            print(f"[BOOTSTRAP-{self.label}] Min samples={min_samples}, Bootstrap iterations={self.n_bootstrap}")

            # 1. Data validation and cleaning
            clean_data, age_data, target_data, valid_mask = self._prepare_data(
                data, age_column, target_column
            )

            if progress_callback:
                progress_callback(f"[{self.label}] Valid data: {valid_mask.sum()} rows")

            # 2. Generate moving windows
            windows = self._generate_windows(min_age, max_age, window_size, step_size)

            if progress_callback:
                progress_callback(f"[{self.label}] Generated {len(windows)} windows")

            print(f"[BOOTSTRAP-{self.label}] Generated {len(windows)} windows")

            # 3. Execute bootstrap percentile analysis for each window
            results_df = self._analyze_windows(
                age_data, target_data, valid_mask,
                windows, age_column, target_column,
                min_samples, progress_callback
            )

            if results_df.empty:
                print("[WARNING] No windows generated")
                return None

            valid_count = results_df[percentile_column(target_column, self.percentile)].notna().sum()
            print(f"[SUCCESS] Bootstrap percentile analysis complete: {len(results_df)} windows, {valid_count} valid")

            if progress_callback:
                progress_callback(f"[{self.label}] Analysis complete: {valid_count}/{len(results_df)} valid windows")

            return results_df

        except Exception as e:
            print(f"[ERROR] Bootstrap percentile analysis failed: {e}")
            import traceback
            traceback.print_exc()
            raise

    def _prepare_data(self, data: pd.DataFrame, age_column: str, target_column: str):
        """Prepare and validate data"""
        # Check if columns exist
        if age_column not in data.columns:
            raise ValueError(f"Age column '{age_column}' does not exist")
        if target_column not in data.columns:
            raise ValueError(f"Target column '{target_column}' does not exist")

        # Convert to numeric type
        age_data = pd.to_numeric(data[age_column], errors='coerce')
        target_data = pd.to_numeric(data[target_column], errors='coerce')

        # Check valid data
        valid_mask = age_data.notna() & target_data.notna()
        valid_count = valid_mask.sum()

        if valid_count < 10:
            raise ValueError(f"Too few valid data points: {valid_count} < 10")

        print(f"[INFO] Valid data pairs: {valid_count}")
        print(f"[INFO] Age range: {age_data[valid_mask].min():.1f} - {age_data[valid_mask].max():.1f}")
        print(f"[INFO] Target value range: {target_data[valid_mask].min():.6f} - {target_data[valid_mask].max():.6f}")

        return data, age_data, target_data, valid_mask

    def _generate_windows(self, min_age: float, max_age: float,
                          window_size: float, step_size: float):
        """
        Generate moving window list

        Returns:
            [(center1, lower1, upper1), (center2, lower2, upper2), ...]
        """
        windows = []
        current_center = min_age + window_size / 2

        while current_center + window_size / 2 <= max_age:
            window_low = current_center - window_size / 2
            window_high = current_center + window_size / 2
            windows.append((current_center, window_low, window_high))
            current_center += step_size

        return windows

    def _analyze_windows(self, age_data, target_data, valid_mask,
                         windows, age_column, target_column,
                         min_samples, progress_callback):
        """Execute Bootstrap percentile analysis for each window"""
        results = []
        value_col = percentile_column(target_column, self.percentile)
        pair_col = f"{age_column}-{value_col}"

        for i, (center, low, high) in enumerate(windows):
            window_mask = (age_data >= low) & (age_data <= high) & valid_mask
            window_values = target_data[window_mask].to_numpy()
            estimate = error = np.nan
            pair = f"{center}-NaN"

            if len(window_values) >= min_samples:
                estimates = self._bootstrap_percentiles(window_values)
                estimate = np.mean(estimates)
                # Legacy std_error stores the error bar half-width (2σ), not 1σ.
                error = 2 * np.std(estimates, ddof=0)
                pair = f"{center}-{estimate:.6f}"

            results.append({
                age_column: center,
                value_col: estimate,
                pair_col: pair,
                'std_error': error,
                'sample_count': len(window_values),
                'window_low': low,
                'window_high': high
            })
            if progress_callback and (i + 1) % 10 == 0:
                progress_callback(
                    f"[{self.label}] Processing window {i + 1}/{len(windows)} "
                    f"(center: {center:.0f}Ma, samples: {len(window_values)})"
                )

        return pd.DataFrame(results)

    def _bootstrap_percentiles(self, values: np.ndarray) -> np.ndarray:
        """Reuse the historical per-window random sequence without changing global RNG state."""
        rng = np.random.RandomState(42)
        n = len(values)
        # Limit temporary array sizes even for large windows.
        batch_size = max(1, 250_000 // n)
        estimates = []
        for offset in range(0, self.n_bootstrap, batch_size):
            rows = min(batch_size, self.n_bootstrap - offset)
            samples = values[rng.randint(0, n, size=(rows, n))]
            if self.percentile == 50:
                batch = np.median(samples, axis=1)
            else:
                batch = np.percentile(samples.astype(float, copy=False), self.percentile,
                                      axis=1, method="linear")
            estimates.append(batch)
        return np.concatenate(estimates)


# ===== Convenience Functions =====

def run_bootstrap_median_window_analysis(
        data: pd.DataFrame,
        params: Dict,
        progress_callback: Optional[Callable] = None
) -> Optional[pd.DataFrame]:
    """
    Run Bootstrap percentile moving window analysis (convenience function)

    Parameters:
        data: Input data
        params: Analysis parameters dictionary, must contain:
            - age_column: Age column name
            - target_column: Target column name
            - window_size: Window size
            - step_size: Step size
            - min_age: Minimum age
            - max_age: Maximum age
            - min_samples: Minimum sample size (optional, default 5)
            - n_bootstrap: Bootstrap iterations (optional, default 10000)
            - percentile: One percentile in [0, 100] (default 50)
        progress_callback: Progress callback function

    Returns:
        Result DataFrame
    """
    # Extract parameters
    age_column = params['age_column']
    target_column = params['target_column']
    window_size = params['window_size']
    step_size = params['step_size']
    min_age = params['min_age']
    max_age = params['max_age']
    min_samples = params.get('min_samples', 5)
    n_bootstrap = params.get('n_bootstrap', 10000)

    # Create analyzer
    analyzer = BootstrapMedianWindowAnalyzer(
        n_bootstrap=n_bootstrap, percentile=params.get("percentile", 50)
    )

    # Execute analysis
    return analyzer.analyze(
        data=data,
        age_column=age_column,
        target_column=target_column,
        window_size=window_size,
        step_size=step_size,
        min_age=min_age,
        max_age=max_age,
        min_samples=min_samples,
        progress_callback=progress_callback
    )


# ===== Test Code =====

if __name__ == "__main__":
    print("=== Bootstrap Percentile Window Analyzer Test ===\n")

    # Generate test data
    np.random.seed(42)
    test_data = pd.DataFrame({
        'AGE': np.random.uniform(0, 1000, 200),
        'ThU': np.random.lognormal(0, 0.5, 200)
    })

    print(f"Test data: {len(test_data)} rows")

    # Test parameters
    test_params = {
        'age_column': 'AGE',
        'target_column': 'ThU',
        'window_size': 100,
        'step_size': 50,
        'min_age': 100,
        'max_age': 900,
        'min_samples': 5,
        'n_bootstrap': 1000  # Fewer iterations for testing
    }

    # Execute analysis
    result_df = run_bootstrap_median_window_analysis(test_data, test_params)

    if result_df is not None:
        print("\nResult DataFrame:")
        print(result_df.head(10))
        print(f"\nResult shape: {result_df.shape}")
        print(f"Column names: {list(result_df.columns)}")
        print(f"\nValid windows: {result_df['ThU_median'].notna().sum()}/{len(result_df)}")

    print("\n✅ Test complete")