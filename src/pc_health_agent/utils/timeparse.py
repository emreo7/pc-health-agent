"""
Time window parsing utilities for PC Health Agent.

Parses strings like "30d", "7d", "24h", "60m" into timedelta seconds
and provides helpers for computing UTC time ranges.
"""

import re
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple


# Pattern to match time window strings
_TIME_PATTERN = re.compile(r'^(\d+)(d|h|m|s)$', re.IGNORECASE)

# Multipliers for converting to seconds
_UNIT_SECONDS = {
    'd': 86400,   # days
    'h': 3600,    # hours
    'm': 60,      # minutes
    's': 1,       # seconds
}


def parse_window(window: str) -> int:
    """
    Parse a time window string into seconds.
    
    Args:
        window: String like "30d", "24h", "60m", "120s"
        
    Returns:
        Number of seconds
        
    Raises:
        ValueError: If the string format is invalid
        
    Examples:
        >>> parse_window("30d")
        2592000
        >>> parse_window("24h")
        86400
        >>> parse_window("60m")
        3600
    """
    window = window.strip().lower()
    
    match = _TIME_PATTERN.match(window)
    if not match:
        raise ValueError(
            f"Invalid time window format: '{window}'. "
            "Expected format like '30d', '24h', '60m', or '120s'"
        )
    
    value = int(match.group(1))
    unit = match.group(2).lower()
    
    return value * _UNIT_SECONDS[unit]


def parse_window_to_timedelta(window: str) -> timedelta:
    """
    Parse a time window string into a timedelta.
    
    Args:
        window: String like "30d", "24h", "60m"
        
    Returns:
        timedelta object
    """
    seconds = parse_window(window)
    return timedelta(seconds=seconds)


def get_time_range(
    window: str,
    end_time: Optional[datetime] = None
) -> Tuple[datetime, datetime]:
    """
    Get a UTC time range for a window ending at the specified time.
    
    Args:
        window: Time window string like "30d"
        end_time: End of the range (defaults to now UTC)
        
    Returns:
        Tuple of (start_time, end_time) in UTC
    """
    if end_time is None:
        end_time = datetime.now(timezone.utc)
    elif end_time.tzinfo is None:
        # Assume UTC if no timezone
        end_time = end_time.replace(tzinfo=timezone.utc)
    
    delta = parse_window_to_timedelta(window)
    start_time = end_time - delta
    
    return (start_time, end_time)


def now_utc() -> datetime:
    """Get current UTC datetime."""
    return datetime.now(timezone.utc)


def format_iso(dt: datetime) -> str:
    """Format datetime as ISO8601 UTC string."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s: str) -> datetime:
    """Parse ISO8601 UTC string to datetime."""
    # Handle various ISO formats
    s = s.strip()
    
    # Remove trailing Z and replace with +00:00 for fromisoformat
    if s.endswith('Z'):
        s = s[:-1] + '+00:00'
    
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        # Try simpler format without timezone
        for fmt in [
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
        ]:
            try:
                dt = datetime.strptime(s, fmt)
                return dt.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
        raise ValueError(f"Cannot parse datetime: {s}")


def format_duration(seconds: float) -> str:
    """Format a duration in seconds as a human-readable string."""
    if seconds < 0:
        return "unknown"
    
    if seconds < 60:
        return f"{seconds:.0f}s"
    elif seconds < 3600:
        minutes = seconds / 60
        return f"{minutes:.1f}m"
    elif seconds < 86400:
        hours = seconds / 3600
        return f"{hours:.1f}h"
    else:
        days = seconds / 86400
        return f"{days:.1f}d"


def format_relative_time(dt: datetime) -> str:
    """Format a datetime as a relative time string (e.g., '2 hours ago')."""
    now = now_utc()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    
    diff = now - dt
    seconds = diff.total_seconds()
    
    if seconds < 0:
        return "in the future"
    elif seconds < 60:
        return "just now"
    elif seconds < 3600:
        minutes = int(seconds / 60)
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    elif seconds < 86400:
        hours = int(seconds / 3600)
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    else:
        days = int(seconds / 86400)
        return f"{days} day{'s' if days != 1 else ''} ago"
