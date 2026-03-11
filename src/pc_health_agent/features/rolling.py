"""
Rolling window statistical computations for feature engineering.

Uses numpy for efficient, deterministic calculations.
"""

from typing import Optional, Sequence
import numpy as np


def compute_mean(values: Sequence[float]) -> Optional[float]:
    """
    Compute the mean of a sequence of values.
    
    Args:
        values: Sequence of numeric values
        
    Returns:
        Mean value, or None if sequence is empty
    """
    if not values:
        return None
    arr = np.array(values, dtype=np.float64)
    return float(np.mean(arr))


def compute_std(values: Sequence[float]) -> Optional[float]:
    """
    Compute the standard deviation of a sequence of values.
    
    Args:
        values: Sequence of numeric values
        
    Returns:
        Standard deviation, or None if sequence is empty
    """
    if not values:
        return None
    arr = np.array(values, dtype=np.float64)
    return float(np.std(arr))


def compute_min(values: Sequence[float]) -> Optional[float]:
    """
    Compute the minimum of a sequence of values.
    
    Args:
        values: Sequence of numeric values
        
    Returns:
        Minimum value, or None if sequence is empty
    """
    if not values:
        return None
    arr = np.array(values, dtype=np.float64)
    return float(np.min(arr))


def compute_max(values: Sequence[float]) -> Optional[float]:
    """
    Compute the maximum of a sequence of values.
    
    Args:
        values: Sequence of numeric values
        
    Returns:
        Maximum value, or None if sequence is empty
    """
    if not values:
        return None
    arr = np.array(values, dtype=np.float64)
    return float(np.max(arr))


def compute_percentile(values: Sequence[float], percentile: float) -> Optional[float]:
    """
    Compute a percentile of a sequence of values.
    
    Args:
        values: Sequence of numeric values
        percentile: Percentile to compute (0-100)
        
    Returns:
        Percentile value, or None if sequence is empty
    """
    if not values:
        return None
    arr = np.array(values, dtype=np.float64)
    return float(np.percentile(arr, percentile))


def compute_slope(values: Sequence[float]) -> Optional[float]:
    """
    Compute the linear trend slope of a sequence of values.
    
    Uses simple linear regression with x = 0, 1, 2, ...
    
    Args:
        values: Sequence of numeric values in time order
        
    Returns:
        Slope (change per sample), or None if insufficient data
    """
    if len(values) < 2:
        return None
    
    arr = np.array(values, dtype=np.float64)
    n = len(arr)
    x = np.arange(n, dtype=np.float64)
    
    # Linear regression: y = mx + b
    # m = (n * sum(xy) - sum(x) * sum(y)) / (n * sum(x^2) - sum(x)^2)
    sum_x = np.sum(x)
    sum_y = np.sum(arr)
    sum_xy = np.sum(x * arr)
    sum_x2 = np.sum(x * x)
    
    denominator = n * sum_x2 - sum_x * sum_x
    if denominator == 0:
        return 0.0
    
    slope = (n * sum_xy - sum_x * sum_y) / denominator
    return float(slope)


def compute_delta(
    values: Sequence[float],
    is_cumulative: bool = False
) -> Optional[float]:
    """
    Compute the change from first to last value.
    
    Args:
        values: Sequence of numeric values in time order
        is_cumulative: If True, compute last - first (for counters)
                      If False, compute sum of differences
        
    Returns:
        Delta value, or None if insufficient data
    """
    if len(values) < 2:
        return None
    
    arr = np.array(values, dtype=np.float64)
    
    if is_cumulative:
        # For cumulative counters, just do last - first
        return float(arr[-1] - arr[0])
    else:
        # Sum of differences
        return float(np.sum(np.diff(arr)))


def compute_rate(
    values: Sequence[float],
    time_span_seconds: float
) -> Optional[float]:
    """
    Compute the rate of change per second.
    
    Args:
        values: Sequence of numeric values in time order
        time_span_seconds: Total time span covered by the values
        
    Returns:
        Rate per second, or None if insufficient data
    """
    if len(values) < 2 or time_span_seconds <= 0:
        return None
    
    delta = compute_delta(values, is_cumulative=True)
    if delta is None:
        return None
    
    return delta / time_span_seconds


def compute_variance(values: Sequence[float]) -> Optional[float]:
    """
    Compute the variance of a sequence of values.
    
    Args:
        values: Sequence of numeric values
        
    Returns:
        Variance, or None if sequence is empty
    """
    if not values:
        return None
    arr = np.array(values, dtype=np.float64)
    return float(np.var(arr))


def compute_median(values: Sequence[float]) -> Optional[float]:
    """
    Compute the median of a sequence of values.
    
    Args:
        values: Sequence of numeric values
        
    Returns:
        Median value, or None if sequence is empty
    """
    if not values:
        return None
    arr = np.array(values, dtype=np.float64)
    return float(np.median(arr))


def compute_z_score(value: float, mean: float, std: float) -> float:
    """
    Compute the z-score of a value given mean and standard deviation.
    
    Args:
        value: The value to compute z-score for
        mean: Population mean
        std: Population standard deviation
        
    Returns:
        Z-score (0 if std is 0)
    """
    if std == 0:
        return 0.0
    return (value - mean) / std


def compute_time_above_threshold(
    values: Sequence[float],
    threshold: float,
    sample_interval_seconds: float
) -> float:
    """
    Estimate time spent above a threshold.
    
    Args:
        values: Sequence of numeric values
        threshold: Threshold to compare against
        sample_interval_seconds: Time between samples
        
    Returns:
        Estimated time in seconds above threshold
    """
    if not values:
        return 0.0
    
    arr = np.array(values, dtype=np.float64)
    count_above = np.sum(arr > threshold)
    return float(count_above * sample_interval_seconds)


def compute_all_stats(values: Sequence[float]) -> dict[str, Optional[float]]:
    """
    Compute all standard statistics for a sequence of values.
    
    Args:
        values: Sequence of numeric values
        
    Returns:
        Dictionary with all computed statistics
    """
    return {
        "mean": compute_mean(values),
        "std": compute_std(values),
        "min": compute_min(values),
        "max": compute_max(values),
        "median": compute_median(values),
        "p90": compute_percentile(values, 90),
        "p95": compute_percentile(values, 95),
        "slope": compute_slope(values),
    }
