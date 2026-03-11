"""
Logging configuration for PC Health Agent.
"""

import logging
import sys
from pathlib import Path
from typing import Optional


_logger: Optional[logging.Logger] = None


def setup_logging(
    debug: bool = False,
    log_file: Optional[Path] = None,
    name: str = "pc_health"
) -> logging.Logger:
    """
    Set up logging configuration.
    
    Args:
        debug: Enable debug level logging
        log_file: Optional path to log file
        name: Logger name
        
    Returns:
        Configured logger instance
    """
    global _logger
    
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG if debug else logging.INFO)
    
    # Clear existing handlers
    logger.handlers.clear()
    
    # Console handler
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(logging.DEBUG if debug else logging.WARNING)
    console_format = logging.Formatter(
        "%(levelname)s: %(message)s" if not debug 
        else "%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)
    
    # File handler if specified
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(logging.DEBUG)
        file_format = logging.Formatter(
            "%(asctime)s %(levelname)s [%(name)s] %(message)s"
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)
    
    _logger = logger
    return logger


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """
    Get a logger instance.
    
    If name is provided, returns a child logger with that name.
    If name is None, returns the root application logger.
    
    Args:
        name: Optional logger name (usually __name__)
        
    Returns:
        Logger instance
    """
    global _logger
    if _logger is None:
        _logger = setup_logging()
    
    if name:
        return logging.getLogger(name)
    return _logger
