"""
Rules engine for deterministic health inference.

Implements threshold-based rules that output state, confidence,
reasons, and suggested actions.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class RuleResult:
    """Result from evaluating rules for a component."""
    
    state: str = "OK"  # OK, INFO, WARNING, CRITICAL
    confidence: str = "MEDIUM"  # LOW, MEDIUM, HIGH
    reasons: list[str] = field(default_factory=list)
    suggested_actions: list[str] = field(default_factory=list)
    
    def merge(self, other: "RuleResult") -> "RuleResult":
        """Merge another result, keeping the worst state."""
        state_order = ["OK", "INFO", "WARNING", "CRITICAL"]
        
        my_idx = state_order.index(self.state) if self.state in state_order else 0
        other_idx = state_order.index(other.state) if other.state in state_order else 0
        
        if other_idx > my_idx:
            new_state = other.state
            new_confidence = other.confidence
        else:
            new_state = self.state
            new_confidence = self.confidence
        
        return RuleResult(
            state=new_state,
            confidence=new_confidence,
            reasons=self.reasons + other.reasons,
            suggested_actions=self.suggested_actions + other.suggested_actions,
        )


def evaluate_disk_rules(features: dict[str, float]) -> RuleResult:
    """
    Evaluate disk-related rules.
    
    Args:
        features: Dictionary of feature name -> value
        
    Returns:
        RuleResult with state and reasons
    """
    result = RuleResult()
    
    # Disk usage rules
    disk_percent = None
    for key, value in features.items():
        if "disk_percent" in key and "mean" in key:
            disk_percent = value
            break
    
    if disk_percent is not None:
        if disk_percent >= 99:
            result = RuleResult(
                state="CRITICAL",
                confidence="HIGH",
                reasons=["Disk usage is critically high (>99%)"],
                suggested_actions=[
                    "Immediately free up disk space",
                    "Delete temporary files and caches",
                    "Move large files to external storage",
                ],
            )
        elif disk_percent >= 95:
            result = result.merge(RuleResult(
                state="WARNING",
                confidence="HIGH",
                reasons=[f"Disk usage is high ({disk_percent:.1f}%)"],
                suggested_actions=[
                    "Consider freeing up disk space",
                    "Review large files and old downloads",
                    "Empty trash and clear caches",
                ],
            ))
        elif disk_percent >= 85:
            result = result.merge(RuleResult(
                state="INFO",
                confidence="MEDIUM",
                reasons=[f"Disk usage is moderately high ({disk_percent:.1f}%)"],
                suggested_actions=[
                    "Monitor disk usage trends",
                ],
            ))
    
    return result


def evaluate_cpu_rules(features: dict[str, float]) -> RuleResult:
    """
    Evaluate CPU-related rules.
    
    Args:
        features: Dictionary of feature name -> value
        
    Returns:
        RuleResult with state and reasons
    """
    result = RuleResult()
    
    # CPU high load sustained
    cpu_mean_1h = None
    for key, value in features.items():
        if "cpu_percent_total" in key and "mean" in key and "1h" in key:
            cpu_mean_1h = value
            break
    
    if cpu_mean_1h is not None:
        if cpu_mean_1h >= 95:
            result = result.merge(RuleResult(
                state="CRITICAL",
                confidence="HIGH",
                reasons=[f"CPU usage is critically high (sustained {cpu_mean_1h:.1f}% over 1h)"],
                suggested_actions=[
                    "Check for runaway processes",
                    "Review startup applications",
                    "Consider closing resource-intensive applications",
                ],
            ))
        elif cpu_mean_1h >= 90:
            result = result.merge(RuleResult(
                state="WARNING",
                confidence="MEDIUM",
                reasons=[f"CPU usage is high (sustained {cpu_mean_1h:.1f}% over 1h)"],
                suggested_actions=[
                    "Check task manager for high-CPU processes",
                    "Consider if any background tasks are running",
                ],
            ))
        elif cpu_mean_1h >= 75:
            result = result.merge(RuleResult(
                state="INFO",
                confidence="LOW",
                reasons=[f"CPU usage is elevated ({cpu_mean_1h:.1f}% average over 1h)"],
                suggested_actions=[],
            ))
    
    return result


def evaluate_memory_rules(features: dict[str, float]) -> RuleResult:
    """
    Evaluate memory-related rules.
    
    Args:
        features: Dictionary of feature name -> value
        
    Returns:
        RuleResult with state and reasons
    """
    result = RuleResult()
    
    # Memory usage
    mem_percent = None
    for key, value in features.items():
        if "mem_percent" in key and "mean" in key:
            mem_percent = value
            break
    
    if mem_percent is not None:
        if mem_percent >= 95:
            result = result.merge(RuleResult(
                state="CRITICAL",
                confidence="HIGH",
                reasons=[f"Memory usage is critically high ({mem_percent:.1f}%)"],
                suggested_actions=[
                    "Close unused applications",
                    "Check for memory leaks in running applications",
                    "Consider restarting the system",
                ],
            ))
        elif mem_percent >= 85:
            result = result.merge(RuleResult(
                state="WARNING",
                confidence="MEDIUM",
                reasons=[f"Memory usage is high ({mem_percent:.1f}%)"],
                suggested_actions=[
                    "Review running applications",
                    "Close browser tabs if many are open",
                ],
            ))
    
    # Swap usage
    swap_percent = None
    for key, value in features.items():
        if "swap_percent" in key and "mean" in key:
            swap_percent = value
            break
    
    if swap_percent is not None and swap_percent >= 50:
        result = result.merge(RuleResult(
            state="WARNING",
            confidence="MEDIUM",
            reasons=[f"High swap usage ({swap_percent:.1f}%) may indicate memory pressure"],
            suggested_actions=[
                "Consider closing memory-intensive applications",
                "May need more RAM for current workload",
            ],
        ))
    
    return result


def evaluate_battery_rules(
    features: dict[str, float],
    telemetry_history: Optional[list] = None
) -> RuleResult:
    """
    Evaluate battery-related rules.
    
    Args:
        features: Dictionary of feature name -> value
        telemetry_history: Optional list of recent telemetry for drain analysis
        
    Returns:
        RuleResult with state and reasons
    """
    result = RuleResult()
    
    # Battery percentage
    battery_percent = None
    for key, value in features.items():
        if "battery_percent" in key and "mean" in key:
            battery_percent = value
            break
    
    if battery_percent is not None:
        if battery_percent <= 10:
            result = result.merge(RuleResult(
                state="CRITICAL",
                confidence="HIGH",
                reasons=[f"Battery is critically low ({battery_percent:.1f}%)"],
                suggested_actions=[
                    "Connect to power immediately",
                    "Save your work",
                ],
            ))
        elif battery_percent <= 20:
            result = result.merge(RuleResult(
                state="WARNING",
                confidence="HIGH",
                reasons=[f"Battery is low ({battery_percent:.1f}%)"],
                suggested_actions=[
                    "Consider connecting to power soon",
                ],
            ))
    
    # Check for rapid drain (slope)
    drain_slope = None
    for key, value in features.items():
        if "battery_percent" in key and "slope" in key:
            drain_slope = value
            break
    
    if drain_slope is not None and drain_slope < -2:  # Losing more than 2% per sample
        result = result.merge(RuleResult(
            state="WARNING",
            confidence="MEDIUM",
            reasons=["Battery is draining faster than normal"],
            suggested_actions=[
                "Check for power-hungry applications",
                "Reduce screen brightness",
                "Close unnecessary applications",
            ],
        ))
    
    return result


def evaluate_smart_rules(features: dict[str, float]) -> RuleResult:
    """
    Evaluate disk SMART-related rules.
    
    Args:
        features: Dictionary of feature name -> value (from SMART metrics)
        
    Returns:
        RuleResult with state and reasons
    """
    result = RuleResult()
    
    # Reallocated sectors
    reallocated = features.get("reallocated_sector_ct", 0)
    if reallocated > 100:
        result = result.merge(RuleResult(
            state="CRITICAL",
            confidence="HIGH",
            reasons=[f"High number of reallocated sectors ({int(reallocated)})"],
            suggested_actions=[
                "Back up important data immediately",
                "Consider replacing the disk",
                "Run disk diagnostics",
            ],
        ))
    elif reallocated > 0:
        result = result.merge(RuleResult(
            state="WARNING",
            confidence="HIGH",
            reasons=[f"Disk has {int(reallocated)} reallocated sectors"],
            suggested_actions=[
                "Monitor SMART values regularly",
                "Ensure backups are current",
            ],
        ))
    
    # Pending sectors
    pending = features.get("current_pending_sector", 0)
    if pending > 10:
        result = result.merge(RuleResult(
            state="CRITICAL",
            confidence="HIGH",
            reasons=[f"Disk has {int(pending)} pending sectors - potential failure"],
            suggested_actions=[
                "Back up data immediately",
                "Plan disk replacement",
            ],
        ))
    elif pending > 0:
        result = result.merge(RuleResult(
            state="WARNING",
            confidence="HIGH",
            reasons=[f"Disk has {int(pending)} pending sector(s)"],
            suggested_actions=[
                "Monitor for increasing trend",
                "Verify backup integrity",
            ],
        ))
    
    # NVMe percentage used
    pct_used = features.get("percentage_used", 0)
    if pct_used >= 95:
        result = result.merge(RuleResult(
            state="CRITICAL",
            confidence="HIGH",
            reasons=[f"SSD endurance nearly exhausted ({pct_used:.0f}% used)"],
            suggested_actions=[
                "Plan SSD replacement soon",
                "Reduce write-intensive operations if possible",
            ],
        ))
    elif pct_used >= 80:
        result = result.merge(RuleResult(
            state="WARNING",
            confidence="MEDIUM",
            reasons=[f"SSD endurance at {pct_used:.0f}%"],
            suggested_actions=[
                "Monitor SSD health",
                "Consider future replacement planning",
            ],
        ))
    
    return result


def evaluate_gpu_rules(features: dict[str, float]) -> RuleResult:
    """
    Evaluate GPU-related rules.
    
    Args:
        features: Dictionary of feature name -> value
        
    Returns:
        RuleResult with state and reasons
    """
    result = RuleResult()
    
    # GPU temperature
    gpu_temp = None
    for key, value in features.items():
        if "gpu_temp" in key and "max" in key:
            gpu_temp = value
            break
    
    if gpu_temp is not None:
        if gpu_temp >= 95:
            result = result.merge(RuleResult(
                state="CRITICAL",
                confidence="HIGH",
                reasons=[f"GPU temperature is critically high ({gpu_temp:.0f}°C)"],
                suggested_actions=[
                    "Reduce GPU workload immediately",
                    "Check GPU cooling and ventilation",
                    "Clean dust from heatsinks and fans",
                ],
            ))
        elif gpu_temp >= 85:
            result = result.merge(RuleResult(
                state="WARNING",
                confidence="MEDIUM",
                reasons=[f"GPU temperature is high ({gpu_temp:.0f}°C)"],
                suggested_actions=[
                    "Ensure adequate airflow around the system",
                    "Consider adjusting fan curves",
                ],
            ))
    
    # GPU memory utilization
    gpu_mem = None
    for key, value in features.items():
        if "gpu_mem_util" in key and "mean" in key:
            gpu_mem = value
            break
    
    if gpu_mem is not None and gpu_mem >= 95:
        result = result.merge(RuleResult(
            state="WARNING",
            confidence="MEDIUM",
            reasons=[f"GPU memory utilization is very high ({gpu_mem:.0f}%)"],
            suggested_actions=[
                "Close GPU-intensive applications if not needed",
                "Reduce graphics settings in games/applications",
            ],
        ))
    
    return result


def evaluate_all_rules(
    component_type: str,
    features: dict[str, float],
) -> RuleResult:
    """
    Evaluate all applicable rules for a component type.
    
    Args:
        component_type: Type of component (cpu, memory, disk, etc.)
        features: Dictionary of feature name -> value
        
    Returns:
        Combined RuleResult
    """
    result = RuleResult()
    
    if component_type == "cpu":
        result = result.merge(evaluate_cpu_rules(features))
    elif component_type == "memory":
        result = result.merge(evaluate_memory_rules(features))
    elif component_type == "disk":
        result = result.merge(evaluate_disk_rules(features))
        result = result.merge(evaluate_smart_rules(features))
    elif component_type == "battery":
        result = result.merge(evaluate_battery_rules(features))
    elif component_type == "gpu":
        result = result.merge(evaluate_gpu_rules(features))
    
    return result
