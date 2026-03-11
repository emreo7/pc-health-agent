"""
Diagnostic playbooks for different intents.

Each playbook analyzes telemetry data to diagnose specific issues
and generate actionable recommendations.
"""

from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime, timezone
import statistics

from ..storage.db import Database
from ..core.capabilities import Capabilities
from ..utils.timeparse import parse_window
from ..inference.health import compute_all_health
from ..inference.rules import evaluate_all_rules
from .intents import Intent


@dataclass
class Observation:
    """A data-backed observation."""
    description: str
    value: Optional[str] = None
    trend: Optional[str] = None  # "increasing", "decreasing", "stable"
    severity: str = "info"  # "info", "warning", "critical"


@dataclass
class PossibleCause:
    """A possible cause for the issue."""
    description: str
    confidence: str  # "high", "medium", "low"
    reasoning: str


@dataclass
class RecommendedAction:
    """A recommended action to resolve the issue."""
    description: str
    priority: int  # 1 = highest
    safe: bool = True  # Safe for non-technical users


@dataclass
class PlaybookResult:
    """Result of running a diagnostic playbook."""
    summary: str
    observations: list[Observation] = field(default_factory=list)
    possible_causes: list[PossibleCause] = field(default_factory=list)
    recommended_actions: list[RecommendedAction] = field(default_factory=list)
    data_available: bool = True
    monitoring_suggestions: list[str] = field(default_factory=list)


def get_metric_stats(
    db: Database,
    machine_id: str,
    component_id: str,
    metric_name: str,
    after: datetime,
    before: Optional[datetime] = None,
) -> dict:
    """Get statistics for a metric over a time period."""
    telemetry = db.get_telemetry(
        machine_id=machine_id,
        start_time=after,
        end_time=before,
        component_id=component_id,
        metric=metric_name,
    )
    
    if not telemetry:
        return {}
    
    values = [t.value for t in telemetry]
    
    stats = {
        "count": len(values),
        "mean": statistics.mean(values),
        "min": min(values),
        "max": max(values),
    }
    
    if len(values) >= 2:
        stats["stdev"] = statistics.stdev(values)
        stats["median"] = statistics.median(values)
        
        # Calculate trend (compare first half to second half)
        mid = len(values) // 2
        first_half = statistics.mean(values[:mid]) if mid > 0 else values[0]
        second_half = statistics.mean(values[mid:]) if mid > 0 else values[-1]
        
        diff_pct = ((second_half - first_half) / first_half * 100) if first_half != 0 else 0
        
        if diff_pct > 10:
            stats["trend"] = "increasing"
        elif diff_pct < -10:
            stats["trend"] = "decreasing"
        else:
            stats["trend"] = "stable"
    
    # Percentiles
    sorted_values = sorted(values)
    if len(sorted_values) >= 10:
        p90_idx = int(len(sorted_values) * 0.9)
        stats["p90"] = sorted_values[p90_idx]
    
    return stats


def run_loud_fan_playbook(
    db: Database,
    conn,
    machine_id: str,
    caps: Capabilities,
    window: str,
) -> PlaybookResult:
    """
    Analyze loud fan noise issues.
    
    Examines CPU/GPU temperatures and utilization to determine
    if the fan noise is due to thermal load or cooling issues.
    """
    result = PlaybookResult(summary="Analyzing fan noise patterns...")
    
    window_seconds = parse_window(window)
    after = datetime.fromtimestamp(
        datetime.now(timezone.utc).timestamp() - window_seconds,
        timezone.utc
    )
    
    # Get components
    components = db.get_components(machine_id)
    cpu_comp = next((c for c in components if c.type == "cpu"), None)
    gpu_comp = next((c for c in components if c.type == "gpu"), None)
    
    cpu_stats = {}
    gpu_stats = {}
    
    # Analyze CPU
    if cpu_comp:
        cpu_stats = get_metric_stats(db, machine_id, cpu_comp.component_id, "cpu_percent_total", after)
        
        if cpu_stats:
            result.observations.append(Observation(
                description="CPU utilization",
                value=f"avg {cpu_stats['mean']:.1f}%, max {cpu_stats['max']:.1f}%",
                trend=cpu_stats.get("trend"),
                severity="warning" if cpu_stats["mean"] > 70 else "info",
            ))
            
            # Check for temperature data
            temp_stats = get_metric_stats(db, machine_id, cpu_comp.component_id, "cpu_temp_package_c", after)
            if not temp_stats:
                temp_stats = get_metric_stats(db, machine_id, cpu_comp.component_id, "cpu_temp_core_0_c", after)
            
            if temp_stats:
                result.observations.append(Observation(
                    description="CPU temperature",
                    value=f"avg {temp_stats['mean']:.1f}°C, max {temp_stats['max']:.1f}°C",
                    trend=temp_stats.get("trend"),
                    severity="critical" if temp_stats["max"] > 90 else "warning" if temp_stats["max"] > 80 else "info",
                ))
    
    # Analyze GPU
    if gpu_comp:
        gpu_temp = get_metric_stats(db, machine_id, gpu_comp.component_id, "gpu_temp_c", after)
        gpu_util = get_metric_stats(db, machine_id, gpu_comp.component_id, "gpu_util_percent", after)
        
        if gpu_temp:
            result.observations.append(Observation(
                description="GPU temperature",
                value=f"avg {gpu_temp['mean']:.1f}°C, max {gpu_temp['max']:.1f}°C",
                trend=gpu_temp.get("trend"),
                severity="critical" if gpu_temp["max"] > 90 else "warning" if gpu_temp["max"] > 80 else "info",
            ))
            gpu_stats = gpu_temp
        
        if gpu_util:
            result.observations.append(Observation(
                description="GPU utilization",
                value=f"avg {gpu_util['mean']:.1f}%",
                trend=gpu_util.get("trend"),
            ))
    
    # Determine causes
    if not result.observations:
        result.data_available = False
        result.summary = "Insufficient telemetry data to analyze fan noise."
        result.possible_causes.append(PossibleCause(
            description="Unable to determine cause - no temperature or utilization data",
            confidence="low",
            reasoning="Temperature sensors may not be accessible. Consider installing lm-sensors (Linux) or checking BIOS settings.",
        ))
    else:
        # High thermal load
        high_cpu = cpu_stats and cpu_stats.get("mean", 0) > 60
        high_gpu = gpu_stats and gpu_stats.get("mean", 0) > 70
        high_temp = any(
            o.severity in ("warning", "critical") and "temperature" in o.description.lower()
            for o in result.observations
        )
        
        if high_cpu or high_gpu:
            result.possible_causes.append(PossibleCause(
                description="High workload causing thermal load",
                confidence="high" if (high_cpu and high_gpu) else "medium",
                reasoning=f"{'CPU' if high_cpu else ''}{' and ' if high_cpu and high_gpu else ''}{'GPU' if high_gpu else ''} utilization is elevated, requiring more cooling.",
            ))
        
        if high_temp and not (high_cpu or high_gpu):
            result.possible_causes.append(PossibleCause(
                description="Possible cooling system degradation",
                confidence="medium",
                reasoning="Temperatures are elevated despite moderate workload. This may indicate dust buildup, blocked vents, or aging thermal paste.",
            ))
        
        if not high_temp and not high_cpu and not high_gpu:
            result.possible_causes.append(PossibleCause(
                description="Background processes or fan curve configuration",
                confidence="medium",
                reasoning="Temperatures and utilization appear normal. Fan noise may be due to aggressive fan curves or background tasks.",
            ))
        
        # Build summary
        if high_temp:
            result.summary = "Fan noise appears related to elevated temperatures."
        elif high_cpu or high_gpu:
            result.summary = "Fan noise is likely due to sustained high workload."
        else:
            result.summary = "System metrics appear normal; fan noise may be configuration or hardware related."
    
    # Recommendations
    result.recommended_actions = [
        RecommendedAction(
            description="Check for dust buildup in vents and clean if necessary",
            priority=1,
            safe=True,
        ),
        RecommendedAction(
            description="Review running applications in Task Manager/Activity Monitor for high CPU usage",
            priority=2,
            safe=True,
        ),
        RecommendedAction(
            description="Ensure laptop is on a hard, flat surface for proper airflow",
            priority=3,
            safe=True,
        ),
        RecommendedAction(
            description="Check for pending system updates that may be running in background",
            priority=4,
            safe=True,
        ),
    ]
    
    if high_temp:
        result.recommended_actions.append(RecommendedAction(
            description="Consider reapplying thermal paste if temperatures remain high after cleaning (advanced)",
            priority=5,
            safe=False,
        ))
    
    result.monitoring_suggestions = [
        "Monitor CPU/GPU temperatures during typical usage",
        "Note if fan noise correlates with specific applications",
        "Track if noise occurs at specific times (e.g., scheduled tasks)",
    ]
    
    return result


def run_overheating_playbook(
    db: Database,
    conn,
    machine_id: str,
    caps: Capabilities,
    window: str,
) -> PlaybookResult:
    """Analyze overheating issues."""
    result = PlaybookResult(summary="Analyzing thermal patterns...")
    
    window_seconds = parse_window(window)
    after = datetime.fromtimestamp(
        datetime.now(timezone.utc).timestamp() - window_seconds,
        timezone.utc
    )
    
    components = db.get_components(machine_id)
    cpu_comp = next((c for c in components if c.type == "cpu"), None)
    gpu_comp = next((c for c in components if c.type == "gpu"), None)
    
    max_temp = 0
    
    if cpu_comp:
        # Try various temperature metrics
        for metric in ["cpu_temp_package_c", "cpu_temp_core_0_c", "cpu_temp_coretemp_0_c"]:
            stats = get_metric_stats(db, machine_id, cpu_comp.component_id, metric, after)
            if stats:
                max_temp = max(max_temp, stats.get("max", 0))
                result.observations.append(Observation(
                    description="CPU temperature",
                    value=f"avg {stats['mean']:.1f}°C, max {stats['max']:.1f}°C",
                    trend=stats.get("trend"),
                    severity="critical" if stats["max"] > 95 else "warning" if stats["max"] > 85 else "info",
                ))
                break
        
        # CPU utilization context
        cpu_util = get_metric_stats(db, machine_id, cpu_comp.component_id, "cpu_percent_total", after)
        if cpu_util:
            result.observations.append(Observation(
                description="CPU utilization during period",
                value=f"avg {cpu_util['mean']:.1f}%, max {cpu_util['max']:.1f}%",
            ))
    
    if gpu_comp:
        gpu_temp = get_metric_stats(db, machine_id, gpu_comp.component_id, "gpu_temp_c", after)
        if gpu_temp:
            max_temp = max(max_temp, gpu_temp.get("max", 0))
            result.observations.append(Observation(
                description="GPU temperature",
                value=f"avg {gpu_temp['mean']:.1f}°C, max {gpu_temp['max']:.1f}°C",
                trend=gpu_temp.get("trend"),
                severity="critical" if gpu_temp["max"] > 95 else "warning" if gpu_temp["max"] > 85 else "info",
            ))
    
    if not result.observations:
        result.data_available = False
        result.summary = "No temperature data available. Temperature sensors may not be accessible."
        result.possible_causes.append(PossibleCause(
            description="Cannot determine thermal status",
            confidence="low",
            reasoning="Install lm-sensors (Linux), HWiNFO (Windows), or check if sensors are supported.",
        ))
    else:
        if max_temp > 95:
            result.summary = f"CRITICAL: Maximum temperature reached {max_temp:.0f}°C. Thermal throttling likely occurring."
            result.possible_causes.append(PossibleCause(
                description="Severe thermal constraint",
                confidence="high",
                reasoning="Temperatures exceeding 95°C cause thermal throttling and potential hardware damage.",
            ))
        elif max_temp > 85:
            result.summary = f"WARNING: Elevated temperatures detected (max {max_temp:.0f}°C)."
            result.possible_causes.append(PossibleCause(
                description="Marginal cooling capacity",
                confidence="medium",
                reasoning="System is running warm but within limits. May indicate dust buildup or high ambient temperature.",
            ))
        else:
            result.summary = f"Temperatures appear normal (max {max_temp:.0f}°C)."
    
    result.recommended_actions = [
        RecommendedAction(description="Clean dust from vents and fans", priority=1),
        RecommendedAction(description="Ensure proper ventilation around the device", priority=2),
        RecommendedAction(description="Use a cooling pad for laptops", priority=3),
        RecommendedAction(description="Check if high-demand applications are running", priority=4),
    ]
    
    if max_temp > 90:
        result.recommended_actions.insert(0, RecommendedAction(
            description="Reduce workload immediately to prevent thermal damage",
            priority=0,
        ))
    
    result.monitoring_suggestions = [
        "Monitor temperatures during demanding tasks",
        "Compare idle vs load temperatures",
        "Note ambient room temperature",
    ]
    
    return result


def run_slow_performance_playbook(
    db: Database,
    conn,
    machine_id: str,
    caps: Capabilities,
    window: str,
) -> PlaybookResult:
    """Analyze slow performance issues."""
    result = PlaybookResult(summary="Analyzing performance patterns...")
    
    window_seconds = parse_window(window)
    after = datetime.fromtimestamp(
        datetime.now(timezone.utc).timestamp() - window_seconds,
        timezone.utc
    )
    
    components = db.get_components(machine_id)
    cpu_comp = next((c for c in components if c.type == "cpu"), None)
    mem_comp = next((c for c in components if c.type == "memory"), None)
    disk_comps = [c for c in components if c.type in ("disk_io", "disk_smart")]
    
    issues_found = []
    
    # CPU analysis
    if cpu_comp:
        cpu_stats = get_metric_stats(db, machine_id, cpu_comp.component_id, "cpu_percent_total", after)
        if cpu_stats:
            result.observations.append(Observation(
                description="CPU utilization",
                value=f"avg {cpu_stats['mean']:.1f}%, max {cpu_stats['max']:.1f}%",
                trend=cpu_stats.get("trend"),
                severity="warning" if cpu_stats["mean"] > 80 else "info",
            ))
            if cpu_stats["mean"] > 80:
                issues_found.append("high CPU usage")
    
    # Memory analysis
    if mem_comp:
        mem_stats = get_metric_stats(db, machine_id, mem_comp.component_id, "mem_percent", after)
        if mem_stats:
            result.observations.append(Observation(
                description="Memory utilization",
                value=f"avg {mem_stats['mean']:.1f}%, max {mem_stats['max']:.1f}%",
                severity="critical" if mem_stats["mean"] > 90 else "warning" if mem_stats["mean"] > 80 else "info",
            ))
            if mem_stats["mean"] > 85:
                issues_found.append("high memory usage")
        
        swap_stats = get_metric_stats(db, machine_id, mem_comp.component_id, "swap_percent", after)
        if swap_stats and swap_stats["mean"] > 20:
            result.observations.append(Observation(
                description="Swap usage",
                value=f"avg {swap_stats['mean']:.1f}%",
                severity="warning",
            ))
            issues_found.append("swap usage")
    
    # Disk analysis
    for disk_comp in disk_comps:
        disk_pct = get_metric_stats(db, machine_id, disk_comp.component_id, "disk_percent", after)
        if disk_pct and disk_pct.get("mean", 0) > 90:
            result.observations.append(Observation(
                description=f"Disk usage ({disk_comp.name})",
                value=f"{disk_pct['mean']:.1f}%",
                severity="critical" if disk_pct["mean"] > 95 else "warning",
            ))
            issues_found.append("disk nearly full")
            break
    
    # Determine causes
    if issues_found:
        result.summary = f"Performance issues likely related to: {', '.join(issues_found)}."
        
        if "high memory usage" in issues_found or "swap usage" in issues_found:
            result.possible_causes.append(PossibleCause(
                description="Memory pressure causing system slowdown",
                confidence="high",
                reasoning="When RAM is full, the system uses slower disk-based swap, significantly impacting performance.",
            ))
        
        if "high CPU usage" in issues_found:
            result.possible_causes.append(PossibleCause(
                description="CPU bottleneck from running processes",
                confidence="high",
                reasoning="Sustained high CPU usage leaves little capacity for other tasks.",
            ))
        
        if "disk nearly full" in issues_found:
            result.possible_causes.append(PossibleCause(
                description="Low disk space affecting system operations",
                confidence="medium",
                reasoning="Systems need free disk space for swap, temp files, and caching.",
            ))
    else:
        result.summary = "No obvious resource bottlenecks detected in the analysis window."
        result.possible_causes.append(PossibleCause(
            description="Intermittent issues or software-specific problems",
            confidence="low",
            reasoning="Performance may be affected by specific applications, drivers, or system configurations.",
        ))
    
    result.recommended_actions = [
        RecommendedAction(description="Check Task Manager/Activity Monitor for resource-heavy processes", priority=1),
        RecommendedAction(description="Close unused applications and browser tabs", priority=2),
        RecommendedAction(description="Restart the computer to clear memory leaks", priority=3),
        RecommendedAction(description="Check for and install system updates", priority=4),
        RecommendedAction(description="Run disk cleanup to free space", priority=5),
    ]
    
    if "high memory usage" in issues_found:
        result.recommended_actions.insert(0, RecommendedAction(
            description="Identify and close memory-intensive applications",
            priority=0,
        ))
    
    result.monitoring_suggestions = [
        "Note which applications are open when slowdowns occur",
        "Monitor memory usage over time for trends",
        "Check if slowdowns correlate with specific tasks",
    ]
    
    return result


def run_battery_drain_playbook(
    db: Database,
    conn,
    machine_id: str,
    caps: Capabilities,
    window: str,
) -> PlaybookResult:
    """Analyze battery drain issues."""
    result = PlaybookResult(summary="Analyzing battery patterns...")
    
    if not caps.has_battery:
        result.data_available = False
        result.summary = "No battery detected on this system."
        return result
    
    window_seconds = parse_window(window)
    after = datetime.fromtimestamp(
        datetime.now(timezone.utc).timestamp() - window_seconds,
        timezone.utc
    )
    
    components = db.get_components(machine_id)
    battery_comp = next((c for c in components if c.type == "battery"), None)
    cpu_comp = next((c for c in components if c.type == "cpu"), None)
    
    if not battery_comp:
        result.data_available = False
        result.summary = "Battery component not found. Run 'pc-health init' to detect."
        return result
    
    # Battery percentage stats
    battery_stats = get_metric_stats(db, machine_id, battery_comp.component_id, "battery_percent", after)
    
    if not battery_stats:
        result.data_available = False
        result.summary = "No battery telemetry available for the requested period."
        return result
    
    result.observations.append(Observation(
        description="Battery level range",
        value=f"{battery_stats['min']:.0f}% - {battery_stats['max']:.0f}%",
        trend=battery_stats.get("trend"),
    ))
    
    # Check drain rate when on battery
    telemetry = db.get_telemetry(
        machine_id=machine_id,
        start_time=after,
        component_id=battery_comp.component_id,
        metric="battery_percent",
    )
    
    if len(telemetry) >= 2:
        # Find periods of discharge (not plugged in)
        discharge_rates = []
        for i in range(1, len(telemetry)):
            prev = telemetry[i-1]
            curr = telemetry[i]
            
            diff = curr.value - prev.value
            if diff < 0:  # Discharging
                # Calculate rate per hour
                prev_ts = prev.ts if isinstance(prev.ts, datetime) else datetime.fromisoformat(str(prev.ts).replace('Z', '+00:00'))
                curr_ts = curr.ts if isinstance(curr.ts, datetime) else datetime.fromisoformat(str(curr.ts).replace('Z', '+00:00'))
                time_diff = (curr_ts - prev_ts).total_seconds()
                if time_diff > 0:
                    rate_per_hour = (diff / time_diff) * 3600
                    discharge_rates.append(rate_per_hour)
        
        if discharge_rates:
            avg_rate = statistics.mean(discharge_rates)
            result.observations.append(Observation(
                description="Average discharge rate",
                value=f"{abs(avg_rate):.1f}% per hour",
                severity="warning" if abs(avg_rate) > 20 else "info",
            ))
            
            if abs(avg_rate) > 30:
                result.possible_causes.append(PossibleCause(
                    description="High power consumption",
                    confidence="high",
                    reasoning="Discharge rate exceeds 30%/hour, indicating heavy workload or power-hungry processes.",
                ))
            elif abs(avg_rate) > 15:
                result.possible_causes.append(PossibleCause(
                    description="Moderate to high power draw",
                    confidence="medium",
                    reasoning="Discharge rate is elevated. May be affected by screen brightness, background apps, or workload.",
                ))
    
    # Check CPU usage correlation
    if cpu_comp:
        cpu_stats = get_metric_stats(db, machine_id, cpu_comp.component_id, "cpu_percent_total", after)
        if cpu_stats and cpu_stats["mean"] > 30:
            result.observations.append(Observation(
                description="CPU usage during period",
                value=f"avg {cpu_stats['mean']:.1f}%",
            ))
            result.possible_causes.append(PossibleCause(
                description="CPU activity contributing to drain",
                confidence="medium",
                reasoning=f"Average CPU at {cpu_stats['mean']:.0f}% increases power consumption.",
            ))
    
    if not result.possible_causes:
        result.possible_causes.append(PossibleCause(
            description="Battery health may be degraded",
            confidence="low",
            reasoning="If discharge rate seems normal but runtime is short, battery capacity may have diminished.",
        ))
    
    result.summary = f"Battery analysis: {battery_stats['min']:.0f}%-{battery_stats['max']:.0f}% range observed."
    
    result.recommended_actions = [
        RecommendedAction(description="Reduce screen brightness", priority=1),
        RecommendedAction(description="Check for background applications using power", priority=2),
        RecommendedAction(description="Enable battery saver/power saving mode", priority=3),
        RecommendedAction(description="Close unused browser tabs and applications", priority=4),
        RecommendedAction(description="Check battery health in system settings", priority=5),
    ]
    
    result.monitoring_suggestions = [
        "Track battery percentage over typical usage patterns",
        "Note which applications are running during heavy drain",
        "Compare discharge rates at different brightness levels",
    ]
    
    return result


def run_disk_playbook(
    db: Database,
    conn,
    machine_id: str,
    caps: Capabilities,
    window: str,
) -> PlaybookResult:
    """Analyze disk issues."""
    result = PlaybookResult(summary="Analyzing disk health and performance...")
    
    window_seconds = parse_window(window)
    after = datetime.fromtimestamp(
        datetime.now(timezone.utc).timestamp() - window_seconds,
        timezone.utc
    )
    
    components = db.get_components(machine_id)
    disk_io_comps = [c for c in components if c.type == "disk_io"]
    disk_smart_comps = [c for c in components if c.type == "disk_smart"]
    
    # Check disk space
    for comp in disk_io_comps:
        disk_pct = get_metric_stats(db, machine_id, comp.component_id, "disk_percent", after)
        if disk_pct:
            severity = "critical" if disk_pct["mean"] > 95 else "warning" if disk_pct["mean"] > 85 else "info"
            result.observations.append(Observation(
                description=f"Disk usage ({comp.name})",
                value=f"{disk_pct['mean']:.1f}%",
                severity=severity,
            ))
            
            if disk_pct["mean"] > 90:
                result.possible_causes.append(PossibleCause(
                    description=f"Disk {comp.name} is nearly full",
                    confidence="high",
                    reasoning="Low disk space can cause performance issues and prevent system operations.",
                ))
    
    # Check SMART data
    for comp in disk_smart_comps:
        # Reallocated sectors
        realloc = get_metric_stats(db, machine_id, comp.component_id, "reallocated_sector_ct", after)
        if realloc and realloc.get("max", 0) > 0:
            severity = "critical" if realloc["max"] > 100 else "warning"
            result.observations.append(Observation(
                description=f"Reallocated sectors ({comp.name})",
                value=f"{realloc['max']:.0f}",
                severity=severity,
            ))
            result.possible_causes.append(PossibleCause(
                description="Disk showing signs of wear",
                confidence="high" if realloc["max"] > 100 else "medium",
                reasoning="Reallocated sectors indicate bad sectors that have been remapped. Consider backup.",
            ))
        
        # NVMe percentage used
        pct_used = get_metric_stats(db, machine_id, comp.component_id, "percentage_used", after)
        if pct_used:
            severity = "critical" if pct_used["mean"] > 90 else "warning" if pct_used["mean"] > 70 else "info"
            result.observations.append(Observation(
                description=f"SSD wear level ({comp.name})",
                value=f"{pct_used['mean']:.0f}%",
                severity=severity,
            ))
            
            if pct_used["mean"] > 80:
                result.possible_causes.append(PossibleCause(
                    description="SSD approaching end of rated lifespan",
                    confidence="high",
                    reasoning=f"SSD wear indicator at {pct_used['mean']:.0f}%. Plan for replacement.",
                ))
    
    if not result.observations:
        result.data_available = False
        result.summary = "Limited disk telemetry available."
        result.possible_causes.append(PossibleCause(
            description="Unable to fully assess disk health",
            confidence="low",
            reasoning="SMART data may require elevated permissions. Try running with sudo/admin.",
        ))
    else:
        critical_count = sum(1 for o in result.observations if o.severity == "critical")
        warning_count = sum(1 for o in result.observations if o.severity == "warning")
        
        if critical_count > 0:
            result.summary = f"CRITICAL: {critical_count} disk issue(s) require immediate attention."
        elif warning_count > 0:
            result.summary = f"WARNING: {warning_count} disk issue(s) detected."
        else:
            result.summary = "Disk health appears normal."
    
    result.recommended_actions = [
        RecommendedAction(description="Back up important data regularly", priority=1),
        RecommendedAction(description="Run disk cleanup to free space", priority=2),
        RecommendedAction(description="Uninstall unused applications", priority=3),
        RecommendedAction(description="Move large files to external storage", priority=4),
    ]
    
    if any(o.severity == "critical" for o in result.observations):
        result.recommended_actions.insert(0, RecommendedAction(
            description="URGENT: Back up data immediately if SMART errors detected",
            priority=0,
        ))
    
    result.monitoring_suggestions = [
        "Monitor SMART values for degradation trends",
        "Track disk space usage over time",
        "Note any unusual disk activity or sounds",
    ]
    
    return result


def run_general_health_playbook(
    db: Database,
    conn,
    machine_id: str,
    caps: Capabilities,
    window: str,
) -> PlaybookResult:
    """Run general health check across all components."""
    result = PlaybookResult(summary="Running comprehensive health check...")
    
    # Get health results for all components
    health_results = compute_all_health(db, conn, machine_id, caps)
    
    if not health_results:
        result.data_available = False
        result.summary = "No health data available. Run 'pc-health sample' to collect data."
        return result
    
    # Summarize by state
    critical = [h for h in health_results if h.state == "CRITICAL"]
    warning = [h for h in health_results if h.state == "WARNING"]
    info = [h for h in health_results if h.state == "INFO"]
    ok = [h for h in health_results if h.state == "OK"]
    
    for h in critical:
        result.observations.append(Observation(
            description=f"{h.component_name}",
            value=h.state,
            severity="critical",
        ))
        for reason in h.reasons[:2]:  # Top 2 reasons
            result.possible_causes.append(PossibleCause(
                description=f"{h.component_name}: {reason}",
                confidence="high",
                reasoning="Detected by health monitoring rules.",
            ))
    
    for h in warning:
        result.observations.append(Observation(
            description=f"{h.component_name}",
            value=h.state,
            severity="warning",
        ))
        for reason in h.reasons[:1]:
            result.possible_causes.append(PossibleCause(
                description=f"{h.component_name}: {reason}",
                confidence="medium",
                reasoning="Detected by health monitoring rules.",
            ))
    
    for h in info:
        result.observations.append(Observation(
            description=f"{h.component_name}",
            value=h.state,
            severity="info",
        ))
    
    # Build summary
    total = len(health_results)
    if critical:
        result.summary = f"CRITICAL: {len(critical)} of {total} components need immediate attention."
    elif warning:
        result.summary = f"WARNING: {len(warning)} of {total} components have issues. {len(ok)} OK."
    else:
        result.summary = f"System healthy: {len(ok)} of {total} components OK."
    
    # Collect all suggested actions
    all_actions = set()
    for h in health_results:
        all_actions.update(h.suggested_actions)
    
    for i, action in enumerate(list(all_actions)[:5]):
        result.recommended_actions.append(RecommendedAction(
            description=action,
            priority=i + 1,
        ))
    
    result.monitoring_suggestions = [
        "Continue regular monitoring with 'pc-health start'",
        "Review alerts periodically with 'pc-health alerts'",
        "Train anomaly models after collecting 200+ samples",
    ]
    
    return result


def run_playbook(
    intent: Intent,
    db: Database,
    conn,
    machine_id: str,
    caps: Capabilities,
    window: str,
) -> PlaybookResult:
    """
    Run the appropriate playbook for an intent.
    
    Args:
        intent: The classified intent
        db: Database instance
        conn: Database connection
        machine_id: Machine identifier
        caps: Hardware capabilities
        window: Time window for analysis
        
    Returns:
        PlaybookResult with analysis
    """
    playbooks = {
        Intent.LOUD_FAN_NOISE: run_loud_fan_playbook,
        Intent.OVERHEATING: run_overheating_playbook,
        Intent.SLOW_PERFORMANCE: run_slow_performance_playbook,
        Intent.FAST_BATTERY_DRAIN: run_battery_drain_playbook,
        Intent.DISK_SLOW_OR_FULL: run_disk_playbook,
        Intent.GENERAL_HEALTH: run_general_health_playbook,
        Intent.UNKNOWN: run_general_health_playbook,
    }
    
    playbook_fn = playbooks.get(intent, run_general_health_playbook)
    return playbook_fn(db, conn, machine_id, caps, window)
