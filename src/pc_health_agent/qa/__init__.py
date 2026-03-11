"""
Q&A system for PC Health Agent.

Provides intent classification, diagnostic playbooks, and response generation.
"""

from .intents import Intent, IntentMatch, classify_intent, get_default_window
from .playbooks import run_playbook, PlaybookResult
from .respond import generate_response

__all__ = [
    "Intent",
    "IntentMatch",
    "classify_intent",
    "get_default_window",
    "run_playbook",
    "PlaybookResult",
    "generate_response",
]
