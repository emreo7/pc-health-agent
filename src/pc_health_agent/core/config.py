"""
Configuration management for PC Health Agent.

Handles OS-appropriate app directories, config file loading/saving,
and runtime settings.
"""

import json
import os
import platform
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional


def get_app_dir() -> Path:
    """
    Get the OS-appropriate application data directory.
    
    Respects PC_HEALTH_HOME environment variable override.
    
    Returns:
        Path to the application data directory
    """
    # Check for environment override
    if env_home := os.environ.get("PC_HEALTH_HOME"):
        return Path(env_home)
    
    system = platform.system()
    
    if system == "Windows":
        # %APPDATA%/pc-health-agent/
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "pc-health-agent"
        # Fallback to user home
        return Path.home() / "AppData" / "Roaming" / "pc-health-agent"
    
    elif system == "Darwin":
        # ~/Library/Application Support/pc-health-agent/
        return Path.home() / "Library" / "Application Support" / "pc-health-agent"
    
    else:
        # Linux and other Unix-like: ~/.config/pc-health-agent/
        xdg_config = os.environ.get("XDG_CONFIG_HOME")
        if xdg_config:
            return Path(xdg_config) / "pc-health-agent"
        return Path.home() / ".config" / "pc-health-agent"


@dataclass
class Config:
    """Runtime configuration for the agent."""
    
    # Sampling interval in seconds
    sample_interval: int = 30
    
    # Minimum samples before training anomaly models
    min_train_samples: int = 200
    
    # Feature windows to compute
    feature_windows: list[str] = field(default_factory=lambda: ["5m", "1h", "24h", "7d"])
    
    # Alert persistence threshold (consecutive bad states before alerting)
    alert_persistence: int = 3
    
    # Default time window for queries
    default_query_window: str = "30d"
    
    # Enable debug logging
    debug: bool = False
    
    @classmethod
    def load(cls, app_dir: Optional[Path] = None) -> "Config":
        """Load config from file, or return defaults if not found."""
        if app_dir is None:
            app_dir = get_app_dir()
        
        config_path = app_dir / "config.json"
        
        if config_path.exists():
            try:
                with open(config_path, "r") as f:
                    data = json.load(f)
                return cls(**{k: v for k, v in data.items() if hasattr(cls, k)})
            except (json.JSONDecodeError, TypeError):
                # Return defaults on error
                pass
        
        return cls()
    
    def save(self, app_dir: Optional[Path] = None) -> None:
        """Save config to file."""
        if app_dir is None:
            app_dir = get_app_dir()
        
        app_dir.mkdir(parents=True, exist_ok=True)
        config_path = app_dir / "config.json"
        
        with open(config_path, "w") as f:
            json.dump(asdict(self), f, indent=2)


def get_db_path(app_dir: Optional[Path] = None) -> Path:
    """Get path to the SQLite database."""
    if app_dir is None:
        app_dir = get_app_dir()
    return app_dir / "pc_health.db"


def get_models_dir(app_dir: Optional[Path] = None) -> Path:
    """Get path to the models directory."""
    if app_dir is None:
        app_dir = get_app_dir()
    return app_dir / "models"


def get_logs_dir(app_dir: Optional[Path] = None) -> Path:
    """Get path to the logs directory."""
    if app_dir is None:
        app_dir = get_app_dir()
    return app_dir / "logs"


def ensure_app_dirs(app_dir: Optional[Path] = None) -> Path:
    """
    Ensure all application directories exist.
    
    Returns:
        Path to the main app directory
    """
    if app_dir is None:
        app_dir = get_app_dir()
    
    dirs = [
        app_dir,
        get_models_dir(app_dir),
        get_logs_dir(app_dir),
    ]
    
    for path in dirs:
        path.mkdir(parents=True, exist_ok=True)
    
    return app_dir


def load_config(app_dir: Optional[Path] = None) -> Config:
    """
    Load configuration from file.
    
    Convenience function that wraps Config.load().
    
    Returns:
        Config instance
    """
    return Config.load(app_dir)
