"""
Inference system for PC Health Agent.

Provides rule-based and ML-based health inference.
"""

from .rules import (
    RuleResult,
    evaluate_all_rules,
    evaluate_cpu_rules,
    evaluate_memory_rules,
    evaluate_battery_rules,
    evaluate_disk_rules,
    evaluate_smart_rules,
    evaluate_gpu_rules,
)
from .anomaly import AnomalyDetector, AnomalyResult
from .health import HealthResult, compute_health, compute_all_health
from .explain import explain_health_result, explain_all_health, format_component_table

__all__ = [
    "RuleResult",
    "evaluate_all_rules",
    "evaluate_cpu_rules",
    "evaluate_memory_rules",
    "evaluate_battery_rules",
    "evaluate_disk_rules",
    "evaluate_smart_rules",
    "evaluate_gpu_rules",
    "AnomalyDetector",
    "AnomalyResult",
    "HealthResult",
    "compute_health",
    "compute_all_health",
    "explain_health_result",
    "explain_all_health",
    "format_component_table",
]
