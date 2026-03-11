"""
Human-readable explanations for health results.

Generates clear, actionable text from health assessments.
"""

from .health import HealthResult


def explain_health_result(result: HealthResult) -> str:
    """
    Generate a human-readable explanation for a health result.
    
    Args:
        result: HealthResult to explain
        
    Returns:
        Formatted explanation string
    """
    lines = []
    
    # Component header
    component_name = result.component_id.split("_")[-1]
    lines.append(f"## {result.component_type.upper()} ({component_name})")
    
    # State indicator
    state_icons = {
        "OK": "✓",
        "INFO": "ℹ",
        "WARNING": "⚠",
        "CRITICAL": "✗",
    }
    icon = state_icons.get(result.state, "?")
    lines.append(f"Status: {icon} {result.state}")
    
    # Health score if available
    if result.health_score is not None:
        lines.append(f"Health Score: {result.health_score:.0f}/100")
    
    # Confidence
    lines.append(f"Confidence: {result.confidence}")
    
    # Reasons
    if result.reasons:
        lines.append("\nFindings:")
        for reason in result.reasons:
            lines.append(f"  • {reason}")
    
    # Suggested actions
    if result.suggested_actions:
        lines.append("\nRecommended Actions:")
        for action in result.suggested_actions:
            lines.append(f"  → {action}")
    
    return "\n".join(lines)


def explain_all_health(results: list[HealthResult]) -> str:
    """
    Generate a summary explanation for all health results.
    
    Args:
        results: List of HealthResult objects
        
    Returns:
        Formatted summary string
    """
    if not results:
        return "No health data available."
    
    lines = []
    lines.append("# System Health Summary")
    lines.append("")
    
    # Overall status
    worst_state = "OK"
    state_order = ["OK", "INFO", "WARNING", "CRITICAL"]
    for result in results:
        if state_order.index(result.state) > state_order.index(worst_state):
            worst_state = result.state
    
    state_messages = {
        "OK": "All components are operating normally.",
        "INFO": "Some components have informational notices.",
        "WARNING": "Some components require attention.",
        "CRITICAL": "Critical issues detected that require immediate attention!",
    }
    lines.append(f"Overall: {worst_state}")
    lines.append(state_messages.get(worst_state, ""))
    lines.append("")
    
    # Group by state
    critical = [r for r in results if r.state == "CRITICAL"]
    warning = [r for r in results if r.state == "WARNING"]
    info = [r for r in results if r.state == "INFO"]
    ok = [r for r in results if r.state == "OK"]
    
    # Show critical issues first
    if critical:
        lines.append("## Critical Issues")
        for result in critical:
            lines.append(explain_health_result(result))
            lines.append("")
    
    # Then warnings
    if warning:
        lines.append("## Warnings")
        for result in warning:
            lines.append(explain_health_result(result))
            lines.append("")
    
    # Info items
    if info:
        lines.append("## Notices")
        for result in info:
            lines.append(explain_health_result(result))
            lines.append("")
    
    # Summary of OK items
    if ok:
        lines.append("## Healthy Components")
        for result in ok:
            component_name = result.component_id.split("_")[-1]
            score = f" ({result.health_score:.0f}/100)" if result.health_score else ""
            lines.append(f"  ✓ {result.component_type}: {component_name}{score}")
    
    return "\n".join(lines)


def format_component_table(results: list[HealthResult]) -> list[dict]:
    """
    Format health results as table data.
    
    Args:
        results: List of HealthResult objects
        
    Returns:
        List of dicts suitable for rich Table
    """
    table_data = []
    
    for result in results:
        component_name = result.component_id.split("_")[-1]
        
        state_colors = {
            "OK": "green",
            "INFO": "blue",
            "WARNING": "yellow",
            "CRITICAL": "red",
        }
        
        row = {
            "Component": f"{result.component_type} ({component_name})",
            "State": result.state,
            "Score": f"{result.health_score:.0f}" if result.health_score else "N/A",
            "Confidence": result.confidence,
            "Issues": len(result.reasons),
            "color": state_colors.get(result.state, "white"),
        }
        table_data.append(row)
    
    return table_data
