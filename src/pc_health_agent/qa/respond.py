"""
Response generation for Q&A system.

Formats playbook results into natural language responses.
"""

from .intents import Intent, get_intent_description
from .playbooks import PlaybookResult


def generate_response(
    question: str,
    intent: Intent,
    analysis: PlaybookResult,
    window: str,
) -> str:
    """
    Generate a natural language response from playbook analysis.
    
    Args:
        question: Original user question
        intent: Classified intent
        analysis: Results from running the playbook
        window: Time window that was analyzed
        
    Returns:
        Formatted response string
    """
    lines = []
    
    # Summary section
    lines.append("=" * 50)
    lines.append("SUMMARY")
    lines.append("=" * 50)
    lines.append(analysis.summary)
    lines.append("")
    
    if not analysis.data_available:
        lines.append("⚠️  Limited data available for analysis.")
        lines.append("   Run 'pc-health start' to collect more telemetry.")
        lines.append("")
    
    # Observations section
    if analysis.observations:
        lines.append("-" * 50)
        lines.append("OBSERVATIONS (from last " + window + ")")
        lines.append("-" * 50)
        
        for obs in analysis.observations:
            icon = _get_severity_icon(obs.severity)
            line = f"{icon} {obs.description}"
            if obs.value:
                line += f": {obs.value}"
            if obs.trend:
                trend_icon = "📈" if obs.trend == "increasing" else "📉" if obs.trend == "decreasing" else "➡️"
                line += f" ({trend_icon} {obs.trend})"
            lines.append(line)
        lines.append("")
    
    # Possible causes section
    if analysis.possible_causes:
        lines.append("-" * 50)
        lines.append("LIKELY CAUSES (ranked by confidence)")
        lines.append("-" * 50)
        
        # Sort by confidence
        sorted_causes = sorted(
            analysis.possible_causes,
            key=lambda c: {"high": 0, "medium": 1, "low": 2}.get(c.confidence, 3)
        )
        
        for i, cause in enumerate(sorted_causes, 1):
            conf_icon = "🔴" if cause.confidence == "high" else "🟡" if cause.confidence == "medium" else "⚪"
            lines.append(f"{i}. [{cause.confidence.upper()}] {cause.description}")
            lines.append(f"   └─ {cause.reasoning}")
        lines.append("")
    
    # Recommended actions section
    if analysis.recommended_actions:
        lines.append("-" * 50)
        lines.append("RECOMMENDED ACTIONS")
        lines.append("-" * 50)
        
        # Sort by priority
        sorted_actions = sorted(analysis.recommended_actions, key=lambda a: a.priority)
        
        for action in sorted_actions:
            safe_note = "" if action.safe else " ⚠️ (advanced)"
            lines.append(f"  {action.priority}. {action.description}{safe_note}")
        lines.append("")
    
    # Monitoring suggestions
    if analysis.monitoring_suggestions:
        lines.append("-" * 50)
        lines.append("WHAT TO MONITOR NEXT")
        lines.append("-" * 50)
        
        for suggestion in analysis.monitoring_suggestions:
            lines.append(f"  • {suggestion}")
        lines.append("")
    
    # Footer
    lines.append("=" * 50)
    lines.append(f"Analysis based on: {get_intent_description(intent)}")
    lines.append(f"Time window analyzed: {window}")
    lines.append("=" * 50)
    
    return "\n".join(lines)


def _get_severity_icon(severity: str) -> str:
    """Get icon for severity level."""
    icons = {
        "critical": "🔴",
        "warning": "🟡",
        "info": "🔵",
    }
    return icons.get(severity, "⚪")


def format_short_response(analysis: PlaybookResult) -> str:
    """
    Generate a brief one-paragraph response.
    
    Useful for quick summaries or chat-style interfaces.
    """
    parts = [analysis.summary]
    
    if analysis.possible_causes:
        top_cause = max(
            analysis.possible_causes,
            key=lambda c: {"high": 3, "medium": 2, "low": 1}.get(c.confidence, 0)
        )
        parts.append(f"Most likely cause: {top_cause.description}.")
    
    if analysis.recommended_actions:
        top_action = min(analysis.recommended_actions, key=lambda a: a.priority)
        parts.append(f"Recommended: {top_action.description}.")
    
    return " ".join(parts)


def format_json_response(
    question: str,
    intent: Intent,
    analysis: PlaybookResult,
    window: str,
) -> dict:
    """
    Format response as JSON-serializable dictionary.
    
    Useful for API responses or machine consumption.
    """
    return {
        "question": question,
        "intent": intent.value,
        "window": window,
        "data_available": analysis.data_available,
        "summary": analysis.summary,
        "observations": [
            {
                "description": o.description,
                "value": o.value,
                "trend": o.trend,
                "severity": o.severity,
            }
            for o in analysis.observations
        ],
        "possible_causes": [
            {
                "description": c.description,
                "confidence": c.confidence,
                "reasoning": c.reasoning,
            }
            for c in analysis.possible_causes
        ],
        "recommended_actions": [
            {
                "description": a.description,
                "priority": a.priority,
                "safe": a.safe,
            }
            for a in analysis.recommended_actions
        ],
        "monitoring_suggestions": analysis.monitoring_suggestions,
    }
