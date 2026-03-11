"""
Alert engine for generating and managing alerts.

Alerts are generated when health states persist at WARNING/CRITICAL
for multiple consecutive inference points (to avoid flapping).
"""

import logging
from typing import Any, Optional

from ..storage.db import Database
from ..storage.schema import STATES, SEVERITIES

logger = logging.getLogger(__name__)

# Number of consecutive inference points at WARNING/CRITICAL before alerting
PERSISTENCE_THRESHOLD = 3

# Cooldown period (seconds) between alerts for same component
ALERT_COOLDOWN_SECONDS = 300  # 5 minutes


def should_generate_alert(
    db: Database,
    machine_id: str,
    health_result: Any,
) -> bool:
    """
    Determine if an alert should be generated for a health result.
    
    Criteria:
    1. State is WARNING or CRITICAL
    2. Same state has persisted for PERSISTENCE_THRESHOLD consecutive points
    3. No recent alert exists for this component (within cooldown)
    
    Args:
        db: Database instance
        machine_id: Machine identifier
        health_result: HealthResult from inference
        
    Returns:
        True if alert should be generated
    """
    # Only alert on WARNING or CRITICAL
    if health_result.state not in ("WARNING", "CRITICAL"):
        return False
        
    # Check persistence - get recent inference states
    recent_states = db.get_recent_states(
        machine_id=machine_id,
        component_id=health_result.component_id,
        count=PERSISTENCE_THRESHOLD,
    )
    
    if len(recent_states) < PERSISTENCE_THRESHOLD:
        # Not enough history yet
        return False
        
    # Check if all recent states match current state
    all_same_state = all(s == health_result.state for s in recent_states)
    if not all_same_state:
        return False
        
    # Build title to match existing alerts for duplicate detection
    component_type = (
        health_result.component_id.split("_")[0]
        if "_" in health_result.component_id else "component"
    )
    title = f"{component_type.upper()} {health_result.state}: {health_result.component_id}"
    
    # Check for recent alerts (avoid duplicates)
    has_recent = db.has_recent_alert(
        machine_id=machine_id,
        component_id=health_result.component_id,
        title=title,
        within_seconds=ALERT_COOLDOWN_SECONDS,
    )
    
    if has_recent:
        logger.debug(f"Skipping alert for {health_result.component_id}: "
                    f"recent alert exists")
        return False
        
    return True


def create_alert(
    health_result: Any,
    ts: str,
    machine_id: str,
) -> Optional[dict]:
    """
    Create an alert dict from a health result.
    
    Args:
        health_result: HealthResult from inference
        ts: Timestamp for the alert
        machine_id: Machine identifier
        
    Returns:
        Alert dict or None if invalid
    """
    if health_result.state not in ("WARNING", "CRITICAL"):
        return None
        
    # Map health state to alert severity
    severity = health_result.state  # WARNING -> WARNING, CRITICAL -> CRITICAL
    
    # Build title from component and state
    component_type = health_result.component_id.split("_")[0] if "_" in health_result.component_id else "component"
    title = f"{component_type.upper()} {health_result.state}: {health_result.component_id}"
    
    # Build details
    details = {
        "reasons": health_result.reasons,
        "suggested_actions": health_result.suggested_actions,
        "confidence": health_result.confidence,
    }
    
    if health_result.health_score is not None:
        details["health_score"] = health_result.health_score
        
    if health_result.anomaly_score is not None:
        details["anomaly_score"] = health_result.anomaly_score
        
    return {
        "ts": ts,
        "machine_id": machine_id,
        "component_id": health_result.component_id,
        "severity": severity,
        "title": title,
        "details": details,
    }


def get_alert_summary(alerts: list[dict]) -> dict:
    """
    Generate a summary of alerts.
    
    Args:
        alerts: List of alert dicts
        
    Returns:
        Summary dict with counts by severity
    """
    summary = {
        "total": len(alerts),
        "by_severity": {
            "CRITICAL": 0,
            "WARNING": 0,
            "INFO": 0,
        },
        "by_component_type": {},
        "unacknowledged": 0,
    }
    
    for alert in alerts:
        severity = alert.get("severity", "INFO")
        if severity in summary["by_severity"]:
            summary["by_severity"][severity] += 1
            
        # Extract component type from component_id
        component_id = alert.get("component_id", "")
        comp_type = component_id.split("_")[0] if "_" in component_id else "unknown"
        summary["by_component_type"][comp_type] = \
            summary["by_component_type"].get(comp_type, 0) + 1
            
        if not alert.get("acknowledged", False):
            summary["unacknowledged"] += 1
            
    return summary


def format_alert_for_display(alert: dict) -> str:
    """
    Format an alert for text display.
    
    Args:
        alert: Alert dict
        
    Returns:
        Formatted string
    """
    lines = []
    
    severity = alert.get("severity", "INFO")
    icon = {
        "CRITICAL": "🔴",
        "WARNING": "🟡",
        "INFO": "🔵",
    }.get(severity, "⚪")
    
    title = alert.get("title", "Alert")
    ts = alert.get("ts", "")
    
    lines.append(f"{icon} [{severity}] {title}")
    lines.append(f"   Time: {ts}")
    lines.append(f"   Component: {alert.get('component_id', 'unknown')}")
    
    details = alert.get("details", {})
    if isinstance(details, dict):
        reasons = details.get("reasons", [])
        if reasons:
            lines.append("   Reasons:")
            for reason in reasons[:5]:  # Limit displayed reasons
                lines.append(f"     - {reason}")
                
        actions = details.get("suggested_actions", [])
        if actions:
            lines.append("   Suggested actions:")
            for action in actions[:3]:  # Limit displayed actions
                lines.append(f"     → {action}")
                
    acked = "Yes" if alert.get("acknowledged", False) else "No"
    lines.append(f"   Acknowledged: {acked}")
    
    return "\n".join(lines)
