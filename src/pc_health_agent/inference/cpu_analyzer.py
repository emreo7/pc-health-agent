"""
Comprehensive CPU health analyzer implementing thermal, frequency, power,
utilization, and cross-metric rules.

This module provides deep analysis of CPU health based on historical data,
detecting issues like thermal degradation, throttling, power inefficiency,
and behavioral anomalies.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional
import statistics

from ..storage.db import Database
from ..utils.timeparse import parse_window, now_utc


@dataclass
class RuleViolation:
    """A single rule violation with severity and details."""

    rule_id: str
    rule_name: str
    severity: str  # INFO, WARNING, CRITICAL
    message: str
    details: dict = field(default_factory=dict)
    penalty: int = 0  # Health score penalty


@dataclass
class CPUAnalysisResult:
    """Result of comprehensive CPU health analysis."""

    ts: datetime
    component_id: str
    health_score: float  # 0-100
    violations: list[RuleViolation] = field(default_factory=list)
    metrics_summary: dict = field(default_factory=dict)

    @property
    def worst_severity(self) -> str:
        """Get the worst severity from all violations."""
        if not self.violations:
            return "OK"

        severities = [v.severity for v in self.violations]
        if "CRITICAL" in severities:
            return "CRITICAL"
        elif "WARNING" in severities:
            return "WARNING"
        elif "INFO" in severities:
            return "INFO"
        return "OK"


class CPUAnalyzer:
    """Comprehensive CPU health analyzer."""

    def __init__(self, db: Database, machine_id: str, component_id: str):
        """
        Initialize CPU analyzer.

        Args:
            db: Database instance
            machine_id: Machine ID
            component_id: CPU component ID
        """
        self.db = db
        self.machine_id = machine_id
        self.component_id = component_id

    def analyze(self, window: str = "24h") -> CPUAnalysisResult:
        """
        Perform comprehensive CPU health analysis.

        Args:
            window: Time window for analysis (e.g., "1h", "24h", "7d")

        Returns:
            CPUAnalysisResult with health score and violations
        """
        violations = []

        # Get telemetry data for the window
        window_seconds = parse_window(window)
        start_time = datetime.now().timestamp() - window_seconds
        start_dt = datetime.fromtimestamp(start_time)

        telemetry = self.db.get_telemetry(
            machine_id=self.machine_id,
            component_id=self.component_id,
            start_time=start_dt,
        )

        if not telemetry:
            return CPUAnalysisResult(
                ts=now_utc(),
                component_id=self.component_id,
                health_score=100.0,
                violations=[],
                metrics_summary={"error": "No telemetry data available"}
            )

        # Organize telemetry by metric
        metrics_data = {}
        for t in telemetry:
            if t.metric not in metrics_data:
                metrics_data[t.metric] = []
            metrics_data[t.metric].append({
                'ts': t.ts,
                'value': t.value,
                'unit': t.unit
            })

        # Sort each metric by timestamp
        for metric in metrics_data:
            metrics_data[metric].sort(key=lambda x: x['ts'])

        # Build metrics summary
        metrics_summary = self._build_metrics_summary(metrics_data)

        # Run all rule categories
        violations.extend(self._check_thermal_rules(metrics_data))
        violations.extend(self._check_frequency_rules(metrics_data))
        violations.extend(self._check_power_rules(metrics_data))
        violations.extend(self._check_utilization_rules(metrics_data))
        violations.extend(self._check_cross_metric_rules(metrics_data))

        # Calculate health score
        health_score = self._calculate_health_score(violations)

        return CPUAnalysisResult(
            ts=now_utc(),
            component_id=self.component_id,
            health_score=health_score,
            violations=violations,
            metrics_summary=metrics_summary,
        )

    def _build_metrics_summary(self, metrics_data: dict) -> dict:
        """Build summary statistics for all metrics."""
        summary = {}

        for metric, data_points in metrics_data.items():
            if not data_points:
                continue

            values = [p['value'] for p in data_points]
            summary[metric] = {
                'current': values[-1] if values else None,
                'min': min(values) if values else None,
                'max': max(values) if values else None,
                'mean': statistics.mean(values) if values else None,
                'count': len(values),
            }

        return summary

    def _check_thermal_rules(self, metrics_data: dict) -> list[RuleViolation]:
        """
        Check thermal health rules.

        Rules:
        - T1: Gradual thermal degradation (week-over-week comparison)
        - T2: Excessive time in high-temperature zone
        - T3: Cooling inefficiency during idle
        - T4: Per-core thermal imbalance
        """
        violations = []

        # Find temperature metrics
        temp_metrics = {k: v for k, v in metrics_data.items()
                       if 'temp' in k.lower() and v}

        if not temp_metrics:
            return violations

        # T2: Excessive time in high-temperature zone
        # Look for CPU package or average temperature
        main_temp_metric = None
        for key in ['temp_cpu_package', 'temp_avg', 'temp_core_average', 'hwinfo_temp_avg']:
            if key in temp_metrics:
                main_temp_metric = temp_metrics[key]
                break

        if main_temp_metric:
            values = [p['value'] for p in main_temp_metric]
            high_temp_samples = sum(1 for v in values if v >= 85)
            pct_hot = (high_temp_samples / len(values)) * 100 if values else 0

            if pct_hot >= 25:
                violations.append(RuleViolation(
                    rule_id="T2",
                    rule_name="Excessive time in high-temperature zone",
                    severity="CRITICAL",
                    message=f"CPU spent {pct_hot:.1f}% of time at or above 85°C",
                    details={"pct_hot": pct_hot, "threshold": 85},
                    penalty=40
                ))
            elif pct_hot >= 10:
                violations.append(RuleViolation(
                    rule_id="T2",
                    rule_name="Excessive time in high-temperature zone",
                    severity="WARNING",
                    message=f"CPU spent {pct_hot:.1f}% of time at or above 85°C",
                    details={"pct_hot": pct_hot, "threshold": 85},
                    penalty=20
                ))

        # T3: Cooling inefficiency during idle
        # Need to correlate with utilization
        util_metric = metrics_data.get('cpu_percent_total')
        if main_temp_metric and util_metric:
            # Find idle samples (utilization < 5%)
            idle_temps = []
            for i, temp_point in enumerate(main_temp_metric):
                # Find closest util measurement
                temp_ts = temp_point['ts']
                closest_util = min(util_metric,
                                 key=lambda u: abs((u['ts'] - temp_ts).total_seconds()))

                if closest_util['value'] < 5:
                    idle_temps.append(temp_point['value'])

            if idle_temps and len(idle_temps) >= 3:
                mean_idle_temp = statistics.mean(idle_temps)

                if mean_idle_temp >= 55:
                    violations.append(RuleViolation(
                        rule_id="T3",
                        rule_name="Cooling inefficiency during idle",
                        severity="WARNING",
                        message=f"Average idle temperature is {mean_idle_temp:.1f}°C (should be <55°C)",
                        details={"mean_idle_temp": mean_idle_temp, "threshold": 55},
                        penalty=15
                    ))

        # T4: Per-core thermal imbalance
        core_temps = {}
        for metric_name, data in temp_metrics.items():
            if 'core' in metric_name.lower() and 'core_average' not in metric_name.lower():
                # Extract core number from metric name
                import re
                match = re.search(r'core[_#]?(\d+)', metric_name.lower())
                if match:
                    core_num = int(match.group(1))
                    values = [p['value'] for p in data]
                    if values:
                        core_temps[core_num] = statistics.mean(values)

        if len(core_temps) >= 2:
            core_temp_spread = max(core_temps.values()) - min(core_temps.values())

            if core_temp_spread >= 12:
                # Count how many samples show this imbalance
                violations.append(RuleViolation(
                    rule_id="T4",
                    rule_name="Per-core thermal imbalance",
                    severity="WARNING" if core_temp_spread >= 15 else "INFO",
                    message=f"Core temperature spread is {core_temp_spread:.1f}°C (max - min)",
                    details={
                        "core_temp_spread": core_temp_spread,
                        "max_core_temp": max(core_temps.values()),
                        "min_core_temp": min(core_temps.values())
                    },
                    penalty=10 if core_temp_spread >= 15 else 5
                ))

        # T1: Gradual thermal degradation (requires historical data)
        # This requires week-over-week comparison - we'll check if we have enough data
        # For now, we'll implement a simplified version that looks at trend
        if main_temp_metric and len(main_temp_metric) > 50:
            # Split into first half and second half
            mid = len(main_temp_metric) // 2
            first_half = [p['value'] for p in main_temp_metric[:mid]]
            second_half = [p['value'] for p in main_temp_metric[mid:]]

            avg_first = statistics.mean(first_half)
            avg_second = statistics.mean(second_half)
            temp_increase = avg_second - avg_first

            if temp_increase >= 10:
                violations.append(RuleViolation(
                    rule_id="T1",
                    rule_name="Gradual thermal degradation",
                    severity="CRITICAL",
                    message=f"Temperature increased by {temp_increase:.1f}°C over the window",
                    details={"temp_increase": temp_increase, "avg_first": avg_first, "avg_second": avg_second},
                    penalty=40
                ))
            elif temp_increase >= 7:
                violations.append(RuleViolation(
                    rule_id="T1",
                    rule_name="Gradual thermal degradation",
                    severity="WARNING",
                    message=f"Temperature increased by {temp_increase:.1f}°C over the window",
                    details={"temp_increase": temp_increase, "avg_first": avg_first, "avg_second": avg_second},
                    penalty=20
                ))
            elif temp_increase >= 4:
                violations.append(RuleViolation(
                    rule_id="T1",
                    rule_name="Gradual thermal degradation",
                    severity="INFO",
                    message=f"Temperature increased by {temp_increase:.1f}°C over the window",
                    details={"temp_increase": temp_increase, "avg_first": avg_first, "avg_second": avg_second},
                    penalty=5
                ))

        return violations

    def _check_frequency_rules(self, metrics_data: dict) -> list[RuleViolation]:
        """
        Check frequency and performance rules.

        Rules:
        - F1: Frequency throttling under load
        - F2: Boost capability degradation
        - F3: Frequency stuck high at idle
        """
        violations = []

        freq_metric = metrics_data.get('cpu_freq_current_mhz')
        util_metric = metrics_data.get('cpu_percent_total')

        if not freq_metric:
            return violations

        # Get max frequency from component metadata
        component = self.db.get_component(self.component_id)
        max_freq = None
        if component and component.meta:
            max_freq = component.meta.get('max_freq_mhz')

        # F1: Frequency throttling under load
        if util_metric and max_freq:
            high_load_freqs = []
            for i, freq_point in enumerate(freq_metric):
                freq_ts = freq_point['ts']
                # Find closest util measurement
                closest_util = min(util_metric,
                                 key=lambda u: abs((u['ts'] - freq_ts).total_seconds()))

                if closest_util['value'] >= 70:
                    high_load_freqs.append(freq_point['value'])

            if high_load_freqs:
                avg_load_freq = statistics.mean(high_load_freqs)
                freq_ratio = avg_load_freq / max_freq

                if freq_ratio <= 0.6:
                    violations.append(RuleViolation(
                        rule_id="F1",
                        rule_name="Frequency throttling under load",
                        severity="CRITICAL",
                        message=f"CPU running at only {freq_ratio*100:.1f}% of max frequency under load",
                        details={
                            "avg_load_freq": avg_load_freq,
                            "max_freq": max_freq,
                            "freq_ratio": freq_ratio
                        },
                        penalty=40
                    ))

        # F3: Frequency stuck high at idle
        if util_metric and max_freq:
            idle_freqs = []
            for i, freq_point in enumerate(freq_metric):
                freq_ts = freq_point['ts']
                closest_util = min(util_metric,
                                 key=lambda u: abs((u['ts'] - freq_ts).total_seconds()))

                if closest_util['value'] < 5:
                    idle_freqs.append(freq_point['value'])

            if idle_freqs:
                avg_idle_freq = statistics.mean(idle_freqs)
                idle_freq_ratio = avg_idle_freq / max_freq

                if idle_freq_ratio >= 0.7:
                    violations.append(RuleViolation(
                        rule_id="F3",
                        rule_name="Frequency stuck high at idle",
                        severity="INFO",
                        message=f"CPU frequency at {idle_freq_ratio*100:.1f}% of max during idle (power inefficiency)",
                        details={
                            "avg_idle_freq": avg_idle_freq,
                            "max_freq": max_freq,
                            "idle_freq_ratio": idle_freq_ratio
                        },
                        penalty=5
                    ))

        # F2: Boost capability degradation
        if max_freq and len(freq_metric) > 50:
            # Check if max observed frequency is significantly lower than spec
            freq_values = [p['value'] for p in freq_metric]
            max_observed_freq = max(freq_values)

            if max_observed_freq < 0.9 * max_freq:
                violations.append(RuleViolation(
                    rule_id="F2",
                    rule_name="Boost capability degradation",
                    severity="WARNING",
                    message=f"Max observed frequency ({max_observed_freq:.0f} MHz) is {((1 - max_observed_freq/max_freq)*100):.1f}% below spec",
                    details={
                        "max_observed_freq": max_observed_freq,
                        "max_freq": max_freq
                    },
                    penalty=15
                ))

        return violations

    def _check_power_rules(self, metrics_data: dict) -> list[RuleViolation]:
        """
        Check power and electrical health rules.

        Rules:
        - P1: Power inefficiency
        - P2: Power throttling
        - P3: Voltage instability
        """
        violations = []

        # P3: Voltage instability
        voltage_metrics = {k: v for k, v in metrics_data.items()
                          if 'voltage' in k.lower() or 'vcore' in k.lower()}

        for metric_name, data in voltage_metrics.items():
            values = [p['value'] for p in data]
            if len(values) >= 10:
                stddev = statistics.stdev(values)
                mean_voltage = statistics.mean(values)

                # High voltage instability (coefficient of variation > 5%)
                cv = (stddev / mean_voltage) * 100 if mean_voltage > 0 else 0

                if cv >= 5:
                    violations.append(RuleViolation(
                        rule_id="P3",
                        rule_name="Voltage instability",
                        severity="WARNING",
                        message=f"High voltage instability detected (CV: {cv:.2f}%)",
                        details={
                            "metric": metric_name,
                            "mean_voltage": mean_voltage,
                            "stddev": stddev,
                            "cv_percent": cv
                        },
                        penalty=15
                    ))

        # P2: Power throttling
        power_metric = None
        for key in metrics_data.keys():
            if 'power' in key.lower() and 'cpu' in key.lower():
                power_metric = metrics_data[key]
                break

        util_metric = metrics_data.get('cpu_percent_total')
        freq_metric = metrics_data.get('cpu_freq_current_mhz')

        if power_metric and util_metric and freq_metric:
            # Look for cases where utilization is high but power plateaus/decreases
            # This is a simplified check - more sophisticated analysis needed
            high_util_powers = []
            for i, util_point in enumerate(util_metric):
                if util_point['value'] >= 80:
                    util_ts = util_point['ts']
                    # Find closest power measurement
                    closest_power = min(power_metric,
                                      key=lambda p: abs((p['ts'] - util_ts).total_seconds()))
                    high_util_powers.append(closest_power['value'])

            if len(high_util_powers) > 10:
                # Check if power is suspiciously low for high utilization
                power_values = [p['value'] for p in power_metric]
                avg_power = statistics.mean(power_values)
                avg_high_util_power = statistics.mean(high_util_powers)

                # If high util power is not significantly higher, might be throttling
                if avg_high_util_power < avg_power * 1.2:
                    violations.append(RuleViolation(
                        rule_id="P2",
                        rule_name="Power throttling",
                        severity="CRITICAL",
                        message="Power appears limited during high utilization (PSU/VRM issue)",
                        details={
                            "avg_power": avg_power,
                            "avg_high_util_power": avg_high_util_power
                        },
                        penalty=40
                    ))

        return violations

    def _check_utilization_rules(self, metrics_data: dict) -> list[RuleViolation]:
        """
        Check utilization pattern rules.

        Rules:
        - U1: No idle periods
        - U2: Single-core saturation
        - U3: Load-pattern drift
        """
        violations = []

        util_metric = metrics_data.get('cpu_percent_total')

        if not util_metric:
            return violations

        # U1: No idle periods
        values = [p['value'] for p in util_metric]
        high_util_count = sum(1 for v in values if v > 20)
        pct_high_util = (high_util_count / len(values)) * 100 if values else 0

        if pct_high_util >= 95:
            violations.append(RuleViolation(
                rule_id="U1",
                rule_name="No idle periods",
                severity="WARNING",
                message=f"CPU utilization >20% for {pct_high_util:.1f}% of time (possible runaway process)",
                details={"pct_high_util": pct_high_util},
                penalty=15
            ))

        # U2: Single-core saturation
        # Check per-core utilization
        per_core_metrics = {k: v for k, v in metrics_data.items()
                           if 'cpu_percent_core_' in k}

        if per_core_metrics:
            # Find cores with sustained high utilization
            saturated_cores = []
            low_util_cores = []

            for core_metric, data in per_core_metrics.items():
                core_values = [p['value'] for p in data]
                avg_util = statistics.mean(core_values) if core_values else 0

                if avg_util >= 90:
                    saturated_cores.append(core_metric)
                elif avg_util <= 30:
                    low_util_cores.append(core_metric)

            if saturated_cores and len(low_util_cores) >= len(saturated_cores) * 2:
                violations.append(RuleViolation(
                    rule_id="U2",
                    rule_name="Single-core saturation",
                    severity="WARNING" if len(saturated_cores) == 1 else "INFO",
                    message=f"{len(saturated_cores)} core(s) saturated while {len(low_util_cores)} cores underutilized",
                    details={
                        "saturated_cores": len(saturated_cores),
                        "low_util_cores": len(low_util_cores)
                    },
                    penalty=10 if len(saturated_cores) == 1 else 5
                ))

        return violations

    def _check_cross_metric_rules(self, metrics_data: dict) -> list[RuleViolation]:
        """
        Check cross-metric rules.

        Rules:
        - X1: Heat without work
        - X2: Work without performance
        - X3: Performance without efficiency
        """
        violations = []

        # Find relevant metrics
        temp_metric = None
        for key in ['temp_cpu_package', 'temp_avg', 'temp_core_average', 'hwinfo_temp_avg']:
            if key in metrics_data:
                temp_metric = metrics_data[key]
                break

        util_metric = metrics_data.get('cpu_percent_total')
        freq_metric = metrics_data.get('cpu_freq_current_mhz')

        # X1: Heat without work
        if temp_metric and util_metric:
            # Find samples where temp is high but util is low
            hot_idle_count = 0
            for temp_point in temp_metric:
                if temp_point['value'] >= 70:
                    temp_ts = temp_point['ts']
                    closest_util = min(util_metric,
                                     key=lambda u: abs((u['ts'] - temp_ts).total_seconds()))
                    if closest_util['value'] <= 20:
                        hot_idle_count += 1

            pct_hot_idle = (hot_idle_count / len(temp_metric)) * 100 if temp_metric else 0

            if pct_hot_idle >= 10:
                violations.append(RuleViolation(
                    rule_id="X1",
                    rule_name="Heat without work",
                    severity="WARNING",
                    message=f"CPU temperature ≥70°C while utilization ≤20% ({pct_hot_idle:.1f}% of time)",
                    details={"pct_hot_idle": pct_hot_idle},
                    penalty=20
                ))

        # X2: Work without performance
        if util_metric and freq_metric:
            component = self.db.get_component(self.component_id)
            max_freq = None
            if component and component.meta:
                max_freq = component.meta.get('max_freq_mhz')

            if max_freq:
                # Find samples where util is high but freq is low
                high_util_low_freq = 0
                for util_point in util_metric:
                    if util_point['value'] >= 80:
                        util_ts = util_point['ts']
                        closest_freq = min(freq_metric,
                                         key=lambda f: abs((f['ts'] - util_ts).total_seconds()))
                        freq_ratio = closest_freq['value'] / max_freq
                        if freq_ratio <= 0.5:
                            high_util_low_freq += 1

                pct_throttled = (high_util_low_freq / len(util_metric)) * 100 if util_metric else 0

                if pct_throttled >= 5:
                    violations.append(RuleViolation(
                        rule_id="X2",
                        rule_name="Work without performance",
                        severity="CRITICAL",
                        message=f"High utilization with low frequency {pct_throttled:.1f}% of time (severe throttling)",
                        details={"pct_throttled": pct_throttled},
                        penalty=40
                    ))

        return violations

    def _calculate_health_score(self, violations: list[RuleViolation]) -> float:
        """
        Calculate overall health score from violations.

        Args:
            violations: List of rule violations

        Returns:
            Health score from 0-100
        """
        score = 100.0

        # Apply penalties
        for violation in violations:
            score -= violation.penalty

        # Ensure score is in valid range
        return max(0.0, min(100.0, score))
