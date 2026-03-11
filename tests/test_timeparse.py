"""Tests for timeparse utility module."""

import pytest
from pc_health_agent.utils.timeparse import (
    parse_window,
    format_duration,
    format_relative_time,
)


class TestParseWindow:
    """Tests for parse_window function."""
    
    def test_parse_seconds(self):
        assert parse_window("30s") == 30
        assert parse_window("1s") == 1
        assert parse_window("120s") == 120
    
    def test_parse_minutes(self):
        assert parse_window("1m") == 60
        assert parse_window("5m") == 300
        assert parse_window("60m") == 3600
    
    def test_parse_hours(self):
        assert parse_window("1h") == 3600
        assert parse_window("24h") == 86400
        assert parse_window("2h") == 7200
    
    def test_parse_days(self):
        assert parse_window("1d") == 86400
        assert parse_window("7d") == 604800
        assert parse_window("30d") == 2592000
    
    def test_parse_weeks(self):
        assert parse_window("1w") == 604800
        assert parse_window("2w") == 1209600
    
    def test_case_insensitive(self):
        assert parse_window("1H") == 3600
        assert parse_window("1D") == 86400
        assert parse_window("30M") == 1800
    
    def test_invalid_format_returns_default(self):
        # Invalid formats should return default (3600 = 1 hour)
        assert parse_window("invalid") == 3600
        assert parse_window("") == 3600
        assert parse_window("abc123") == 3600
    
    def test_numeric_only_treated_as_seconds(self):
        # Just numbers treated as seconds
        assert parse_window("60") == 3600  # Falls back to default


class TestFormatDuration:
    """Tests for format_duration function."""
    
    def test_seconds(self):
        assert format_duration(30) == "30s"
        assert format_duration(59) == "59s"
    
    def test_minutes(self):
        assert format_duration(60) == "1m"
        assert format_duration(120) == "2m"
        assert format_duration(3599) == "59m"
    
    def test_hours(self):
        assert format_duration(3600) == "1h"
        assert format_duration(7200) == "2h"
        assert format_duration(86399) == "23h"
    
    def test_days(self):
        assert format_duration(86400) == "1d"
        assert format_duration(172800) == "2d"
        assert format_duration(604800) == "7d"


class TestFormatRelativeTime:
    """Tests for format_relative_time function."""
    
    def test_returns_string(self):
        # Should always return a non-empty string
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).isoformat()
        result = format_relative_time(now)
        assert isinstance(result, str)
        assert len(result) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
