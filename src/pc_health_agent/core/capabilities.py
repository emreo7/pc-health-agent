"""
Capability detection for PC Health Agent.

Detects available sensors, tools, and OS features to enable
graceful degradation when features are unavailable.
"""

import json
import platform
import shutil
import subprocess
from dataclasses import dataclass, field, asdict
from typing import Optional

import psutil


@dataclass
class Capabilities:
    """Detected system capabilities."""

    os: str = ""
    os_version: str = ""
    arch: str = ""
    has_battery: bool = False
    has_smartctl: bool = False
    has_nvidia_smi: bool = False
    has_hwinfo: bool = False
    has_cpu_temps: bool = False
    has_cpu_freq: bool = False
    has_disk_io: bool = False
    notes: list[str] = field(default_factory=list)
    
    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps(asdict(self))
    
    @classmethod
    def from_json(cls, json_str: str) -> "Capabilities":
        """Deserialize from JSON string."""
        data = json.loads(json_str)
        return cls(**{k: v for k, v in data.items() if hasattr(cls, k)})


def detect_capabilities() -> Capabilities:
    """
    Detect system capabilities.
    
    Returns:
        Capabilities object with detected features
    """
    caps = Capabilities()
    notes = []
    
    # OS information
    caps.os = platform.system()
    caps.os_version = platform.version()
    caps.arch = platform.machine()
    
    # Battery detection
    try:
        battery = psutil.sensors_battery()
        caps.has_battery = battery is not None
        if not caps.has_battery:
            notes.append("No battery detected (desktop system or unsupported)")
    except Exception as e:
        caps.has_battery = False
        notes.append(f"Battery detection failed: {e}")
    
    # CPU temperature detection
    try:
        if hasattr(psutil, "sensors_temperatures"):
            temps = psutil.sensors_temperatures()
            caps.has_cpu_temps = bool(temps)
            if not temps:
                notes.append("CPU temperature sensors not available")
        else:
            caps.has_cpu_temps = False
            notes.append("Temperature sensors not supported on this OS")
    except Exception as e:
        caps.has_cpu_temps = False
        notes.append(f"Temperature detection failed: {e}")
    
    # CPU frequency detection
    try:
        freq = psutil.cpu_freq()
        caps.has_cpu_freq = freq is not None
        if not caps.has_cpu_freq:
            notes.append("CPU frequency info not available")
    except Exception as e:
        caps.has_cpu_freq = False
        notes.append(f"CPU frequency detection failed: {e}")
    
    # Disk IO detection
    try:
        io_counters = psutil.disk_io_counters()
        caps.has_disk_io = io_counters is not None
        if not caps.has_disk_io:
            notes.append("Disk IO counters not available")
    except Exception as e:
        caps.has_disk_io = False
        notes.append(f"Disk IO detection failed: {e}")
    
    # smartctl detection
    caps.has_smartctl = _check_smartctl()
    if not caps.has_smartctl:
        notes.append("smartctl not found - SMART health data unavailable")
    
    # nvidia-smi detection
    caps.has_nvidia_smi = _check_nvidia_smi()
    if not caps.has_nvidia_smi:
        notes.append("nvidia-smi not found - NVIDIA GPU metrics unavailable")

    # HWiNFO detection
    caps.has_hwinfo = _check_hwinfo()
    if not caps.has_hwinfo:
        notes.append("HWiNFO shared memory not found - enhanced sensor data unavailable")

    # HWiNFO provides CPU temps on Windows where psutil cannot
    if caps.has_hwinfo:
        caps.has_cpu_temps = True

    caps.notes = notes
    return caps


def _check_smartctl() -> bool:
    """Check if smartctl is available."""
    smartctl_path = shutil.which("smartctl")

    # If not in PATH, check common Windows installation location
    if not smartctl_path:
        import os
        common_paths = [
            r"C:\Program Files\smartmontools\bin\smartctl.exe",
            r"C:\Program Files (x86)\smartmontools\bin\smartctl.exe",
        ]
        for path in common_paths:
            if os.path.exists(path):
                smartctl_path = path
                break

    if not smartctl_path:
        return False

    try:
        # Try to run smartctl version check
        result = subprocess.run(
            [smartctl_path, "--version"],
            capture_output=True,
            timeout=5
        )
        return result.returncode == 0
    except (subprocess.SubprocessError, OSError):
        return False


def _check_nvidia_smi() -> bool:
    """Check if nvidia-smi is available."""
    nvidia_smi_path = shutil.which("nvidia-smi")
    if not nvidia_smi_path:
        return False

    try:
        result = subprocess.run(
            ["nvidia-smi", "--version"],
            capture_output=True,
            timeout=5
        )
        # nvidia-smi --version may not exist on all versions, try basic query
        if result.returncode != 0:
            result = subprocess.run(
                ["nvidia-smi", "-L"],
                capture_output=True,
                timeout=5
            )
        return result.returncode == 0
    except (subprocess.SubprocessError, OSError):
        return False


def _check_hwinfo() -> bool:
    """Check if HWiNFO shared memory is available."""
    import os

    if platform.system() != "Windows":
        return False

    # Skip if running under MINGW/Git Bash (causes segfaults with ctypes.windll)
    if 'MSYSTEM' in os.environ:
        return False

    try:
        import ctypes

        # HWiNFO shared memory name
        HWINFO_SENSORS_SM2_NAME = "Global\\HWiNFO_SENS_SM2"

        # Try to open the shared memory using ctypes
        kernel32 = ctypes.windll.kernel32

        # OpenFileMapping
        handle = kernel32.OpenFileMappingW(
            0x0004,  # FILE_MAP_READ
            False,
            HWINFO_SENSORS_SM2_NAME
        )

        if handle:
            kernel32.CloseHandle(handle)
            return True

        return False
    except Exception:
        return False


def get_machine_id() -> str:
    """
    Generate a stable machine identifier.
    
    Uses hostname + OS + architecture as a simple identifier.
    """
    import hashlib
    
    parts = [
        platform.node(),  # hostname
        platform.system(),
        platform.machine(),
    ]
    
    combined = "-".join(parts)
    # Create a short hash
    hash_obj = hashlib.sha256(combined.encode())
    return hash_obj.hexdigest()[:16]
