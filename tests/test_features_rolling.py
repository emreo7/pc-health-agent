"""Tests for rolling statistics module."""

import pytest
import numpy as np
from pc_health_agent.features.rolling import (
    compute_mean,
    compute_std,
    compute_min,
    compute_max,
    compute_percentile,
    compute_slope,
    compute_delta,
    compute_rate,
    compute_median,
    compute_z_score,
)


class TestComputeMean:
    """Tests for compute_mean function."""
    
    def test_simple_mean(self):
        values = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        assert compute_mean(values) == 3.0
    
    def test_single_value(self):
        values = np.array([42.0])
        assert compute_mean(values) == 42.0
    
    def test_empty_returns_zero(self):
        values = np.array([])
        assert compute_mean(values) == 0.0
    
    def test_negative_values(self):
        values = np.array([-5.0, 0.0, 5.0])
        assert compute_mean(values) == 0.0


class TestComputeStd:
    """Tests for compute_std function."""
    
    def test_simple_std(self):
        values = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        expected = np.std(values)
        assert abs(compute_std(values) - expected) < 0.0001
    
    def test_constant_values(self):
        values = np.array([5.0, 5.0, 5.0, 5.0])
        assert compute_std(values) == 0.0
    
    def test_empty_returns_zero(self):
        values = np.array([])
        assert compute_std(values) == 0.0


class TestComputeMinMax:
    """Tests for compute_min and compute_max functions."""
    
    def test_min(self):
        values = np.array([3.0, 1.0, 4.0, 1.0, 5.0])
        assert compute_min(values) == 1.0
    
    def test_max(self):
        values = np.array([3.0, 1.0, 4.0, 1.0, 5.0])
        assert compute_max(values) == 5.0
    
    def test_min_empty(self):
        values = np.array([])
        assert compute_min(values) == 0.0
    
    def test_max_empty(self):
        values = np.array([])
        assert compute_max(values) == 0.0


class TestComputePercentile:
    """Tests for compute_percentile function."""
    
    def test_p50_is_median(self):
        values = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        assert compute_percentile(values, 50) == 3.0
    
    def test_p0_is_min(self):
        values = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        assert compute_percentile(values, 0) == 1.0
    
    def test_p100_is_max(self):
        values = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        assert compute_percentile(values, 100) == 5.0
    
    def test_p90(self):
        values = np.array(list(range(1, 101)))  # 1-100
        p90 = compute_percentile(values, 90)
        assert 89 <= p90 <= 91  # Allow for interpolation differences


class TestComputeSlope:
    """Tests for compute_slope function."""
    
    def test_increasing_slope(self):
        # y = x, slope should be ~1
        values = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        timestamps = np.array([0.0, 1.0, 2.0, 3.0, 4.0])
        slope = compute_slope(values, timestamps)
        assert abs(slope - 1.0) < 0.0001
    
    def test_decreasing_slope(self):
        # y = -x, slope should be ~-1
        values = np.array([5.0, 4.0, 3.0, 2.0, 1.0])
        timestamps = np.array([0.0, 1.0, 2.0, 3.0, 4.0])
        slope = compute_slope(values, timestamps)
        assert abs(slope - (-1.0)) < 0.0001
    
    def test_flat_slope(self):
        # constant values, slope should be 0
        values = np.array([5.0, 5.0, 5.0, 5.0])
        timestamps = np.array([0.0, 1.0, 2.0, 3.0])
        slope = compute_slope(values, timestamps)
        assert abs(slope) < 0.0001
    
    def test_insufficient_data(self):
        values = np.array([1.0])
        timestamps = np.array([0.0])
        slope = compute_slope(values, timestamps)
        assert slope == 0.0


class TestComputeDelta:
    """Tests for compute_delta function (cumulative metrics)."""
    
    def test_simple_delta(self):
        # Cumulative counter: 100 -> 150
        values = np.array([100.0, 120.0, 150.0])
        delta = compute_delta(values)
        assert delta == 50.0  # 150 - 100
    
    def test_single_value(self):
        values = np.array([100.0])
        delta = compute_delta(values)
        assert delta == 0.0
    
    def test_empty(self):
        values = np.array([])
        delta = compute_delta(values)
        assert delta == 0.0


class TestComputeRate:
    """Tests for compute_rate function."""
    
    def test_simple_rate(self):
        # 100 bytes over 10 seconds = 10 bytes/sec
        values = np.array([0.0, 50.0, 100.0])
        timestamps = np.array([0.0, 5.0, 10.0])
        rate = compute_rate(values, timestamps)
        assert abs(rate - 10.0) < 0.0001
    
    def test_zero_time_span(self):
        values = np.array([100.0, 200.0])
        timestamps = np.array([0.0, 0.0])
        rate = compute_rate(values, timestamps)
        assert rate == 0.0  # Avoid division by zero


class TestComputeMedian:
    """Tests for compute_median function."""
    
    def test_odd_count(self):
        values = np.array([1.0, 3.0, 5.0, 7.0, 9.0])
        assert compute_median(values) == 5.0
    
    def test_even_count(self):
        values = np.array([1.0, 2.0, 3.0, 4.0])
        assert compute_median(values) == 2.5
    
    def test_unsorted(self):
        values = np.array([9.0, 1.0, 5.0, 3.0, 7.0])
        assert compute_median(values) == 5.0


class TestComputeZScore:
    """Tests for compute_z_score function."""
    
    def test_mean_value(self):
        # Value at mean should have z-score of 0
        values = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        z = compute_z_score(3.0, values)
        assert abs(z) < 0.0001
    
    def test_above_mean(self):
        values = np.array([0.0, 0.0, 0.0, 0.0])  # mean=0, std=0
        # With zero std, should return 0 to avoid inf
        z = compute_z_score(10.0, values)
        assert z == 0.0
    
    def test_normal_zscore(self):
        # Standard normal: mean=0, std=1
        values = np.array([-1.0, 0.0, 1.0])
        z = compute_z_score(2.0, values)
        # z = (2 - 0) / std where std is ~0.816
        assert z > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
