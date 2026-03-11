"""
OS information utilities for PC Health Agent.
"""

import platform
from dataclasses import dataclass
from typing import Optional


@dataclass
class OSInfo:
    """Operating system information."""
    
    system: str  # Windows, Linux, Darwin
    version: str
    release: str
    machine: str  # Architecture
    node: str  # Hostname
    
    @property
    def hostname(self) -> str:
        """Alias for node (hostname)."""
        return self.node
    
    @property
    def os_type(self) -> str:
        """Alias for system (OS type)."""
        return self.system
    
    @property
    def os_version(self) -> str:
        """Formatted OS version string."""
        return self.release
    
    @property
    def arch(self) -> str:
        """Alias for machine (architecture)."""
        return self.machine
    
    @property
    def is_windows(self) -> bool:
        return self.system == "Windows"
    
    @property
    def is_linux(self) -> bool:
        return self.system == "Linux"
    
    @property
    def is_macos(self) -> bool:
        return self.system == "Darwin"
    
    @property
    def display_name(self) -> str:
        """Human-readable OS name."""
        if self.is_windows:
            return f"Windows {self.release}"
        elif self.is_macos:
            return f"macOS {self.release}"
        elif self.is_linux:
            return f"Linux {self.release}"
        else:
            return f"{self.system} {self.release}"


def get_os_info() -> OSInfo:
    """Get current OS information."""
    return OSInfo(
        system=platform.system(),
        version=platform.version(),
        release=platform.release(),
        machine=platform.machine(),
        node=platform.node(),
    )


def get_common_disk_devices() -> list[str]:
    """
    Get a list of common disk device paths to probe for SMART data.
    
    Returns a platform-appropriate list of device paths to try.
    """
    info = get_os_info()
    
    if info.is_linux:
        # Common Linux device paths
        return [
            "/dev/sda",
            "/dev/sdb",
            "/dev/nvme0n1",
            "/dev/nvme1n1",
            "/dev/vda",  # Virtual disk
        ]
    elif info.is_macos:
        # Common macOS device paths
        return [
            "/dev/disk0",
            "/dev/disk1",
        ]
    elif info.is_windows:
        # Windows uses device indexes via smartctl
        # smartctl will scan for devices
        return []
    else:
        return []


def get_root_filesystem_path() -> str:
    """Get the root filesystem path for disk usage checks."""
    info = get_os_info()
    
    if info.is_windows:
        return "C:\\"
    else:
        return "/"
