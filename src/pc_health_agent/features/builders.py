"""
Feature builders for different component types.

Builds feature vectors from raw telemetry data for use in
anomaly detection and rule-based inference.
"""

from datetime import datetime, timedelta
from typing import Optional

from ..storage.db import Database, TelemetryRow
from ..utils.timeparse import parse_window, now_utc
from . import rolling


# Metrics to track for each component type
COMPONENT_METRICS = {
    "cpu": [
        "cpu_percent_total",
        "cpu_freq_current_mhz",
    ],
    "memory": [
        "mem_percent",
        "swap_percent",
    ],
    "battery": [
        "battery_percent",
        "battery_secs_left",
    ],
    "disk": [
        "disk_percent",
        "read_bytes",
        "write_bytes",
    ],
    "gpu": [
        "gpu_temp_c",
        "gpu_util_percent",
        "gpu_mem_util_percent",
    ],
}

# Statistics to compute for each metric
STATS_TO_COMPUTE = ["mean", "std", "min", "max", "p90", "slope"]

# Cumulative metrics that need delta computation
CUMULATIVE_METRICS = ["read_bytes", "write_bytes", "read_count", "write_count"]


def build_features_for_component(
    db: Database,
    machine_id: str,
    component_id: str,
    component_type: str,
    window: str,
    end_time: Optional[datetime] = None,
) -> dict[str, float]:
    """
    Build feature dictionary for a component over a time window.
    
    Args:
        db: Database instance
        machine_id: Machine ID
        component_id: Component ID
        component_type: Type of component (cpu, memory, etc.)
        window: Time window string (e.g., "1h", "24h")
        end_time: End of the window (defaults to now)
        
    Returns:
        Dictionary mapping feature names to values
    """
    if end_time is None:
        end_time = now_utc()
    
    window_seconds = parse_window(window)
    start_time = end_time - timedelta(seconds=window_seconds)
    
    features = {}
    metrics = COMPONENT_METRICS.get(component_type, [])
    
    for metric in metrics:
        # Get telemetry for this metric
        telemetry = db.get_telemetry(
            machine_id=machine_id,
            component_id=component_id,
            metric=metric,
            start_time=start_time,
            end_time=end_time,
        )
        
        if not telemetry:
            continue
        
        # Sort by timestamp ascending
        telemetry.sort(key=lambda t: t.ts)
        values = [t.value for t in telemetry]
        
        # Handle cumulative metrics differently
        if metric in CUMULATIVE_METRICS:
            # Compute delta for cumulative counters
            delta = rolling.compute_delta(values, is_cumulative=True)
            if delta is not None:
                features[f"{metric}_delta_{window}"] = delta
                
                # Also compute rate per second
                rate = rolling.compute_rate(values, window_seconds)
                if rate is not None:
                    features[f"{metric}_rate_{window}"] = rate
        else:
            # Compute standard statistics
            stats = rolling.compute_all_stats(values)
            for stat_name, stat_value in stats.items():
                if stat_value is not None and stat_name in STATS_TO_COMPUTE:
                    features[f"{metric}_{stat_name}_{window}"] = stat_value
    
    return features


def build_features_batch(
    db: Database,
    machine_id: str,
    windows: list[str],
    end_time: Optional[datetime] = None,
) -> list[tuple[datetime, str, str, str, float, str]]:
    """
    Build features for all components and store in database format.
    
    Args:
        db: Database instance
        machine_id: Machine ID
        windows: List of time windows to compute
        end_time: End of the window (defaults to now)
        
    Returns:
        List of tuples ready for database insertion:
        (ts, machine_id, component_id, feature, value, window)
    """
    if end_time is None:
        end_time = now_utc()
    
    results = []
    components = db.get_components(machine_id)
    
    for component in components:
        for window in windows:
            features = build_features_for_component(
                db=db,
                machine_id=machine_id,
                component_id=component.component_id,
                component_type=component.type,
                window=window,
                end_time=end_time,
            )
            
            for feature_name, value in features.items():
                results.append((
                    end_time,
                    machine_id,
                    component.component_id,
                    feature_name,
                    value,
                    window,
                ))
    
    return results


def get_feature_vector(
    db: Database,
    machine_id: str,
    component_id: str,
    component_type: str,
    window: str = "1h",
) -> list[float]:
    """
    Get a feature vector suitable for ML models.
    
    Returns a fixed-length vector for the given component type.
    Missing values are filled with 0.
    
    Args:
        db: Database instance
        machine_id: Machine ID
        component_id: Component ID
        component_type: Type of component
        window: Time window for features
        
    Returns:
        List of feature values in a consistent order
    """
    features = build_features_for_component(
        db=db,
        machine_id=machine_id,
        component_id=component_id,
        component_type=component_type,
        window=window,
    )
    
    # Get expected feature names for this component type
    expected_features = get_expected_feature_names(component_type, window)
    
    # Build vector with 0 for missing features
    vector = []
    for feature_name in expected_features:
        vector.append(features.get(feature_name, 0.0))
    
    return vector


def get_expected_feature_names(component_type: str, window: str) -> list[str]:
    """
    Get the expected feature names for a component type.
    
    Returns a consistent ordering of feature names for ML models.
    """
    feature_names = []
    metrics = COMPONENT_METRICS.get(component_type, [])
    
    for metric in metrics:
        if metric in CUMULATIVE_METRICS:
            feature_names.append(f"{metric}_delta_{window}")
            feature_names.append(f"{metric}_rate_{window}")
        else:
            for stat in STATS_TO_COMPUTE:
                feature_names.append(f"{metric}_{stat}_{window}")
    
    return feature_names
