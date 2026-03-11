"""Feature engineering modules for PC Health Agent."""

from .rolling import (
    compute_mean,
    compute_std,
    compute_min,
    compute_max,
    compute_percentile,
    compute_slope,
    compute_delta,
    compute_rate,
    compute_variance,
    compute_median,
    compute_z_score,
    compute_time_above_threshold,
    compute_all_stats,
)
from .builders import (
    build_features_for_component,
    build_features_batch,
    get_feature_vector,
    get_expected_feature_names,
    COMPONENT_METRICS,
)

__all__ = [
    "compute_mean",
    "compute_std",
    "compute_min",
    "compute_max",
    "compute_percentile",
    "compute_slope",
    "compute_delta",
    "compute_rate",
    "compute_variance",
    "compute_median",
    "compute_z_score",
    "compute_time_above_threshold",
    "compute_all_stats",
    "build_features_for_component",
    "build_features_batch",
    "get_feature_vector",
    "get_expected_feature_names",
    "COMPONENT_METRICS",
]
