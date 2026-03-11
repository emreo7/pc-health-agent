"""
Health aggregation combining rules and anomaly detection.

Produces a unified health state per component with explanations.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from ..storage.db import Database
from ..features.builders import build_features_for_component
from ..utils.timeparse import now_utc
from .rules import RuleResult, evaluate_all_rules
from .anomaly import AnomalyDetector, AnomalyResult


@dataclass
class HealthResult:
    """Combined health result for a component."""
    
    ts: datetime
    component_id: str
    component_type: str
    state: str = "OK"  # OK, INFO, WARNING, CRITICAL
    health_score: Optional[float] = None  # 0-100
    anomaly_score: Optional[float] = None  # 0-1
    confidence: str = "LOW"  # LOW, MEDIUM, HIGH
    reasons: list[str] = field(default_factory=list)
    suggested_actions: list[str] = field(default_factory=list)
    
    def to_db_tuple(self) -> tuple:
        """Convert to tuple for database insertion."""
        import json
        return (
            self.ts,
            self.component_id,
            self.state,
            self.health_score,
            self.anomaly_score,
            self.confidence,
            json.dumps(self.reasons),
        )


def compute_health_score(
    rule_result: RuleResult,
    anomaly_result: Optional[AnomalyResult] = None,
    component_type: str = "",
) -> Optional[float]:
    """
    Compute a health score from 0-100.
    
    Only meaningful for battery and disk components.
    
    Args:
        rule_result: Result from rule evaluation
        anomaly_result: Result from anomaly detection
        component_type: Type of component
        
    Returns:
        Health score 0-100, or None if not applicable
    """
    # Only compute health score for battery and disk
    if component_type not in ("battery", "disk"):
        return None
    
    score = 100.0
    
    # Penalties from rules
    state_penalties = {
        "OK": 0,
        "INFO": 5,
        "WARNING": 20,
        "CRITICAL": 50,
    }
    score -= state_penalties.get(rule_result.state, 0)
    
    # Penalty from anomaly score
    if anomaly_result and anomaly_result.anomaly_score is not None:
        # Anomaly score 0-1 maps to 0-20 penalty
        score -= anomaly_result.anomaly_score * 20
    
    # Additional penalty for number of issues
    score -= len(rule_result.reasons) * 2
    
    return max(0.0, min(100.0, score))


def determine_confidence(
    rule_result: RuleResult,
    anomaly_result: Optional[AnomalyResult] = None,
    has_smart_data: bool = False,
    sample_count: int = 0,
) -> str:
    """
    Determine confidence level for the health assessment.
    
    Args:
        rule_result: Result from rule evaluation
        anomaly_result: Result from anomaly detection
        has_smart_data: Whether SMART data is available
        sample_count: Number of samples in the time window
        
    Returns:
        Confidence level: LOW, MEDIUM, or HIGH
    """
    # HIGH confidence if:
    # - Rule-based from SMART data
    # - Many samples (>100)
    # - Rule result has HIGH confidence
    if has_smart_data and rule_result.state in ("WARNING", "CRITICAL"):
        return "HIGH"
    
    if rule_result.confidence == "HIGH" and sample_count > 50:
        return "HIGH"
    
    # MEDIUM confidence if:
    # - Anomaly detection available
    # - Decent sample count
    if anomaly_result and anomaly_result.anomaly_score is not None:
        if sample_count > 20:
            return "MEDIUM"
    
    if sample_count > 30 and rule_result.confidence in ("MEDIUM", "HIGH"):
        return "MEDIUM"
    
    # LOW confidence for sparse data
    return "LOW"


def compute_health(
    db: Database,
    machine_id: str,
    component_id: str,
    component_type: str,
    anomaly_detector: Optional[AnomalyDetector] = None,
    window: str = "1h",
) -> HealthResult:
    """
    Compute health for a single component.
    
    Args:
        db: Database instance
        machine_id: Machine ID
        component_id: Component ID
        component_type: Component type
        anomaly_detector: Optional anomaly detector
        window: Time window for features
        
    Returns:
        HealthResult with combined assessment
    """
    ts = now_utc()
    
    # Build features
    features = build_features_for_component(
        db=db,
        machine_id=machine_id,
        component_id=component_id,
        component_type=component_type,
        window=window,
    )
    
    # Evaluate rules
    rule_result = evaluate_all_rules(component_type, features)
    
    # Run anomaly detection if available
    anomaly_result = None
    if anomaly_detector:
        anomaly_result = anomaly_detector.detect_from_db(
            db=db,
            machine_id=machine_id,
            component_id=component_id,
            component_type=component_type,
            window=window,
        )
    
    # Merge anomaly findings into reasons
    if anomaly_result and anomaly_result.is_anomaly:
        anomaly_reasons = ["Unusual behavior pattern detected"]
        if anomaly_result.top_features:
            top = anomaly_result.top_features[0]
            anomaly_reasons.append(f"Key deviation: {top[0]}")
        
        # If anomaly is detected but rules say OK, elevate to INFO
        if rule_result.state == "OK":
            rule_result = RuleResult(
                state="INFO",
                confidence="MEDIUM",
                reasons=anomaly_reasons,
                suggested_actions=["Monitor for recurring patterns"],
            )
        else:
            rule_result.reasons.extend(anomaly_reasons)
    
    # Check for SMART data presence
    has_smart = any(k.startswith(("reallocated", "current_pending", "percentage_used")) 
                    for k in features.keys())
    
    # Get sample count for confidence
    from ..utils.timeparse import get_time_range
    start, end = get_time_range(window)
    sample_count = db.get_telemetry_count(machine_id, start, end)
    
    # Determine confidence
    confidence = determine_confidence(
        rule_result=rule_result,
        anomaly_result=anomaly_result,
        has_smart_data=has_smart,
        sample_count=sample_count,
    )
    
    # Compute health score
    health_score = compute_health_score(
        rule_result=rule_result,
        anomaly_result=anomaly_result,
        component_type=component_type,
    )
    
    return HealthResult(
        ts=ts,
        component_id=component_id,
        component_type=component_type,
        state=rule_result.state,
        health_score=health_score,
        anomaly_score=anomaly_result.anomaly_score if anomaly_result else None,
        confidence=confidence,
        reasons=rule_result.reasons,
        suggested_actions=rule_result.suggested_actions,
    )


def compute_all_health(
    db: Database,
    machine_id: str,
    anomaly_detector: Optional[AnomalyDetector] = None,
    window: str = "1h",
) -> list[HealthResult]:
    """
    Compute health for all components on a machine.
    
    Args:
        db: Database instance
        machine_id: Machine ID
        anomaly_detector: Optional anomaly detector
        window: Time window for features
        
    Returns:
        List of HealthResult for each component
    """
    results = []
    components = db.get_components(machine_id)
    
    for component in components:
        try:
            result = compute_health(
                db=db,
                machine_id=machine_id,
                component_id=component.component_id,
                component_type=component.type,
                anomaly_detector=anomaly_detector,
                window=window,
            )
            results.append(result)
        except Exception:
            # Create a minimal result on error
            results.append(HealthResult(
                ts=now_utc(),
                component_id=component.component_id,
                component_type=component.type,
                state="OK",
                confidence="LOW",
                reasons=["Insufficient data for analysis"],
            ))
    
    return results
