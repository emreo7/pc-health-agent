"""Tests for intent classification module."""

import pytest
from pc_health_agent.qa.intents import (
    classify_intent,
    Intent,
    normalize_text,
    extract_words,
    get_default_window,
)


class TestNormalizeText:
    """Tests for text normalization."""
    
    def test_lowercase(self):
        assert "hello world" in normalize_text("Hello World")
    
    def test_remove_punctuation(self):
        result = normalize_text("What's wrong?!")
        assert "?" not in result
        assert "!" not in result
    
    def test_normalize_whitespace(self):
        result = normalize_text("hello    world")
        assert "    " not in result


class TestExtractWords:
    """Tests for word extraction."""
    
    def test_simple_extraction(self):
        words = extract_words("hello world")
        assert "hello" in words
        assert "world" in words
    
    def test_unique_words(self):
        words = extract_words("the the the")
        assert len(words) == 1


class TestClassifyIntent:
    """Tests for intent classification."""
    
    def test_loud_fan_keywords(self):
        result = classify_intent("Why is my fan so loud?")
        assert result.intent == Intent.LOUD_FAN_NOISE
        assert result.confidence > 0.5
    
    def test_fan_noise_variation(self):
        result = classify_intent("The fan is making noise")
        assert result.intent == Intent.LOUD_FAN_NOISE
    
    def test_fan_spinning(self):
        result = classify_intent("My fan keeps spinning fast")
        assert result.intent == Intent.LOUD_FAN_NOISE
    
    def test_overheating_keywords(self):
        result = classify_intent("My laptop is overheating")
        assert result.intent == Intent.OVERHEATING
    
    def test_hot_temperature(self):
        result = classify_intent("The CPU temperature is too high")
        assert result.intent == Intent.OVERHEATING
    
    def test_running_hot(self):
        result = classify_intent("Why is my computer running so hot?")
        assert result.intent == Intent.OVERHEATING
    
    def test_slow_performance_keywords(self):
        result = classify_intent("My computer is really slow")
        assert result.intent == Intent.SLOW_PERFORMANCE
    
    def test_sluggish_laggy(self):
        result = classify_intent("Everything feels sluggish and laggy")
        assert result.intent == Intent.SLOW_PERFORMANCE
    
    def test_battery_drain_keywords(self):
        result = classify_intent("Battery is draining too fast")
        assert result.intent == Intent.FAST_BATTERY_DRAIN
    
    def test_battery_life(self):
        result = classify_intent("My battery life is getting shorter")
        assert result.intent == Intent.FAST_BATTERY_DRAIN
    
    def test_disk_full_keywords(self):
        result = classify_intent("My disk is almost full")
        assert result.intent == Intent.DISK_SLOW_OR_FULL
    
    def test_storage_space(self):
        result = classify_intent("Running out of storage space")
        assert result.intent == Intent.DISK_SLOW_OR_FULL
    
    def test_disk_slow(self):
        result = classify_intent("The hard drive seems slow")
        assert result.intent == Intent.DISK_SLOW_OR_FULL
    
    def test_general_health(self):
        result = classify_intent("Check my system health")
        assert result.intent == Intent.GENERAL_HEALTH
    
    def test_overall_status(self):
        result = classify_intent("What's the overall health status?")
        assert result.intent == Intent.GENERAL_HEALTH
    
    def test_unknown_intent(self):
        result = classify_intent("random gibberish xyz abc")
        assert result.intent in (Intent.UNKNOWN, Intent.GENERAL_HEALTH)
    
    def test_empty_question(self):
        result = classify_intent("")
        assert result.intent == Intent.UNKNOWN
        assert result.confidence == 0.0
    
    def test_confidence_boost_multiple_matches(self):
        # Multiple matching keywords should boost confidence
        result = classify_intent("fan loud noise spinning")
        assert result.confidence >= 0.8


class TestGetDefaultWindow:
    """Tests for default time windows."""
    
    def test_fan_noise_window(self):
        assert get_default_window(Intent.LOUD_FAN_NOISE) == "30d"
    
    def test_overheating_window(self):
        assert get_default_window(Intent.OVERHEATING) == "7d"
    
    def test_battery_window(self):
        assert get_default_window(Intent.FAST_BATTERY_DRAIN) == "7d"
    
    def test_disk_window(self):
        assert get_default_window(Intent.DISK_SLOW_OR_FULL) == "30d"
    
    def test_general_health_window(self):
        assert get_default_window(Intent.GENERAL_HEALTH) == "24h"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
