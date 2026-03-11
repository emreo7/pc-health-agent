"""
Intent classification for user questions.

Uses keyword matching with synonyms to classify user questions
into diagnostic intents.
"""

import re
from enum import Enum
from dataclasses import dataclass
from typing import Optional


class Intent(Enum):
    """Supported diagnostic intents."""
    LOUD_FAN_NOISE = "loud_fan_noise"
    OVERHEATING = "overheating"
    SLOW_PERFORMANCE = "slow_performance"
    FAST_BATTERY_DRAIN = "fast_battery_drain"
    DISK_SLOW_OR_FULL = "disk_slow_or_full"
    GENERAL_HEALTH = "general_health"
    UNKNOWN = "unknown"


@dataclass
class IntentMatch:
    """Result of intent classification."""
    intent: Intent
    confidence: float  # 0.0 to 1.0
    matched_keywords: list[str]


# Keyword patterns for each intent
# Format: {intent: [(keywords, weight), ...]}
INTENT_PATTERNS = {
    Intent.LOUD_FAN_NOISE: [
        (["fan", "loud", "noisy", "noise"], 1.0),
        (["fan", "spinning"], 0.8),
        (["fan", "fast", "speed"], 0.8),
        (["loud", "laptop", "pc"], 0.6),
        (["noisy", "computer"], 0.6),
        (["whirring", "sound"], 0.8),
        (["fan", "running"], 0.7),
        (["cooling", "noise"], 0.7),
        (["louder", "than", "before"], 0.9),
        (["louder", "than", "usual"], 0.9),
        (["fan", "constantly"], 0.8),
        (["humming", "noise"], 0.6),
    ],
    Intent.OVERHEATING: [
        (["hot", "overheating"], 1.0),
        (["temperature", "high"], 0.9),
        (["thermal", "throttling"], 0.9),
        (["hot", "touch"], 0.8),
        (["heat", "problem"], 0.8),
        (["cpu", "hot"], 0.9),
        (["running", "hot"], 0.9),
        (["burns", "hot"], 0.7),
        (["too", "hot"], 0.8),
        (["warm", "laptop"], 0.6),
        (["heating", "up"], 0.7),
        (["overheats", "shuts"], 0.9),
    ],
    Intent.SLOW_PERFORMANCE: [
        (["slow", "performance"], 1.0),
        (["sluggish", "laggy"], 0.9),
        (["slow", "computer"], 0.9),
        (["taking", "long", "time"], 0.7),
        (["freezing", "hanging"], 0.8),
        (["unresponsive"], 0.8),
        (["slow", "than", "before"], 0.9),
        (["slower", "than", "usual"], 0.9),
        (["lag", "performance"], 0.8),
        (["apps", "slow"], 0.7),
        (["boot", "slow"], 0.7),
        (["slow", "startup"], 0.7),
        (["cpu", "high"], 0.6),
        (["memory", "full"], 0.7),
    ],
    Intent.FAST_BATTERY_DRAIN: [
        (["battery", "drain"], 1.0),
        (["battery", "fast"], 0.9),
        (["battery", "life", "short"], 0.9),
        (["battery", "dying"], 0.9),
        (["battery", "quick"], 0.8),
        (["charge", "last"], 0.7),
        (["battery", "percentage"], 0.6),
        (["battery", "drops"], 0.8),
        (["power", "drain"], 0.7),
        (["battery", "health"], 0.6),
        (["not", "lasting"], 0.6),
        (["battery", "worse"], 0.9),
    ],
    Intent.DISK_SLOW_OR_FULL: [
        (["disk", "slow"], 1.0),
        (["disk", "full"], 1.0),
        (["storage", "full"], 1.0),
        (["disk", "space"], 0.8),
        (["hard", "drive", "slow"], 0.9),
        (["ssd", "slow"], 0.9),
        (["disk", "health"], 0.7),
        (["out", "of", "space"], 0.9),
        (["running", "out", "storage"], 0.9),
        (["drive", "failing"], 0.9),
        (["disk", "errors"], 0.9),
        (["io", "slow"], 0.8),
        (["write", "slow"], 0.7),
        (["read", "slow"], 0.7),
    ],
    Intent.GENERAL_HEALTH: [
        (["health", "status"], 0.9),
        (["overall", "health"], 0.9),
        (["system", "health"], 0.9),
        (["how", "is", "computer"], 0.7),
        (["check", "health"], 0.8),
        (["is", "everything", "ok"], 0.7),
        (["diagnose"], 0.6),
        (["what's", "wrong"], 0.6),
        (["any", "problems"], 0.7),
        (["any", "issues"], 0.7),
    ],
}


def normalize_text(text: str) -> str:
    """
    Normalize text for matching.
    
    Converts to lowercase, removes punctuation, normalizes whitespace.
    """
    # Lowercase
    text = text.lower()
    
    # Remove punctuation except apostrophes in contractions
    text = re.sub(r"[^\w\s']", " ", text)
    
    # Handle contractions
    text = text.replace("'s", " is").replace("n't", " not")
    text = text.replace("'re", " are").replace("'ve", " have")
    text = text.replace("'ll", " will").replace("'d", " would")
    
    # Normalize whitespace
    text = " ".join(text.split())
    
    return text


def extract_words(text: str) -> set[str]:
    """Extract unique words from normalized text."""
    return set(normalize_text(text).split())


def match_pattern(words: set[str], pattern_keywords: list[str]) -> bool:
    """
    Check if all pattern keywords are present in words.
    
    Args:
        words: Set of words from user input
        pattern_keywords: Keywords that must all be present
        
    Returns:
        True if all keywords found
    """
    return all(
        any(kw in word or word in kw for word in words)
        for kw in pattern_keywords
    )


def classify_intent(question: str) -> IntentMatch:
    """
    Classify a user question into a diagnostic intent.
    
    Uses keyword matching with weighted patterns.
    
    Args:
        question: User's question text
        
    Returns:
        IntentMatch with classified intent and confidence
    """
    words = extract_words(question)
    
    if not words:
        return IntentMatch(
            intent=Intent.UNKNOWN,
            confidence=0.0,
            matched_keywords=[],
        )
    
    best_intent = Intent.UNKNOWN
    best_confidence = 0.0
    best_keywords: list[str] = []
    
    for intent, patterns in INTENT_PATTERNS.items():
        for pattern_keywords, weight in patterns:
            if match_pattern(words, pattern_keywords):
                # Found a match
                confidence = weight
                
                # Boost confidence if multiple patterns match
                matched_patterns = sum(
                    1 for kws, _ in patterns
                    if match_pattern(words, kws)
                )
                if matched_patterns > 1:
                    confidence = min(1.0, confidence + 0.1 * (matched_patterns - 1))
                
                if confidence > best_confidence:
                    best_confidence = confidence
                    best_intent = intent
                    best_keywords = [kw for kw in pattern_keywords if any(kw in w or w in kw for w in words)]
    
    # If no specific intent matched, check for general health
    if best_intent == Intent.UNKNOWN and best_confidence < 0.5:
        # Check if asking about health/status in general
        health_words = {"health", "status", "check", "diagnose", "problems", "issues", "wrong"}
        if words & health_words:
            best_intent = Intent.GENERAL_HEALTH
            best_confidence = 0.5
            best_keywords = list(words & health_words)
    
    return IntentMatch(
        intent=best_intent,
        confidence=best_confidence,
        matched_keywords=best_keywords,
    )


def get_intent_description(intent: Intent) -> str:
    """Get a human-readable description of an intent."""
    descriptions = {
        Intent.LOUD_FAN_NOISE: "Fan noise or cooling system behavior",
        Intent.OVERHEATING: "Thermal issues and overheating",
        Intent.SLOW_PERFORMANCE: "System performance and responsiveness",
        Intent.FAST_BATTERY_DRAIN: "Battery life and power consumption",
        Intent.DISK_SLOW_OR_FULL: "Disk performance and storage issues",
        Intent.GENERAL_HEALTH: "Overall system health check",
        Intent.UNKNOWN: "General inquiry",
    }
    return descriptions.get(intent, "Unknown inquiry")


def get_default_window(intent: Intent) -> str:
    """Get the default time window for analyzing an intent."""
    windows = {
        Intent.LOUD_FAN_NOISE: "30d",
        Intent.OVERHEATING: "7d",
        Intent.SLOW_PERFORMANCE: "7d",
        Intent.FAST_BATTERY_DRAIN: "7d",
        Intent.DISK_SLOW_OR_FULL: "30d",
        Intent.GENERAL_HEALTH: "24h",
        Intent.UNKNOWN: "24h",
    }
    return windows.get(intent, "24h")
