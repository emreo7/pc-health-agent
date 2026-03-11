"""
Disk SMART collector using smartctl.

Collects SMART health attributes for disk drives when smartctl is available.
This is a best-effort collector that gracefully degrades if smartctl is not
installed or lacks permissions.
"""

import json
import os
import re
import shutil
import subprocess
from typing import Optional

from ..core.capabilities import Capabilities
from ..utils.osinfo import get_os_info, get_common_disk_devices
from .base import Collector, ComponentInfo, TelemetryPoint


def _get_smartctl_path() -> Optional[str]:
    """Get the path to smartctl executable."""
    # First try to find it in PATH
    smartctl_path = shutil.which("smartctl")

    # If not in PATH, check common Windows installation locations
    if not smartctl_path:
        common_paths = [
            r"C:\Program Files\smartmontools\bin\smartctl.exe",
            r"C:\Program Files (x86)\smartmontools\bin\smartctl.exe",
        ]
        for path in common_paths:
            if os.path.exists(path):
                return path

    return smartctl_path


class DiskSmartCollector(Collector):
    """Collector for disk SMART metrics via smartctl."""
    
    @property
    def name(self) -> str:
        return "disk_smartctl"
    
    @property
    def component_type(self) -> str:
        return "disk"
    
    def is_supported(self, caps: Capabilities) -> bool:
        return caps.has_smartctl
    
    def inventory(self, machine_id: str, caps: Capabilities) -> list[ComponentInfo]:
        """Inventory SMART-capable disks on this system."""
        if not caps.has_smartctl:
            return []
        
        components = []
        devices = self._discover_devices()
        
        for device in devices:
            # Try to get device info
            info = self._get_device_info(device)
            if info:
                device_name = device.replace("/dev/", "").replace("\\", "_")
                components.append(ComponentInfo(
                    component_id=f"{machine_id}_smart_{device_name}",
                    type="disk",
                    name=f"smart_{device_name}",
                    meta={
                        "device": device,
                        "model": info.get("model", "Unknown"),
                        "serial": info.get("serial", ""),
                        "is_nvme": info.get("is_nvme", False),
                    },
                ))
        
        return components
    
    def collect(self, machine_id: str, caps: Capabilities) -> list[TelemetryPoint]:
        """Collect current SMART metrics."""
        if not caps.has_smartctl:
            return []
        
        points = []
        devices = self._discover_devices()
        
        for device in devices:
            device_name = device.replace("/dev/", "").replace("\\", "_")
            component_id = f"{machine_id}_smart_{device_name}"
            
            smart_data = self._get_smart_attributes(device)
            
            for metric, value in smart_data.items():
                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric=metric,
                    value=value,
                    unit=self._get_unit(metric),
                ))
        
        return points
    
    def _discover_devices(self) -> list[str]:
        """Discover available disk devices."""
        os_info = get_os_info()
        devices = []
        smartctl = _get_smartctl_path()
        if not smartctl:
            return []

        # Try smartctl --scan first
        try:
            result = subprocess.run(
                [smartctl, "--scan"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                for line in result.stdout.strip().split("\n"):
                    if line:
                        # Format: /dev/sda -d sat # /dev/sda, ATA device
                        parts = line.split()
                        if parts:
                            devices.append(parts[0])
        except (subprocess.SubprocessError, OSError):
            pass

        # If scan didn't work, try common device paths
        if not devices:
            common_devices = get_common_disk_devices()
            for device in common_devices:
                if self._is_device_accessible(device):
                    devices.append(device)

        return devices
    
    def _is_device_accessible(self, device: str) -> bool:
        """Check if a device is accessible via smartctl."""
        smartctl = _get_smartctl_path()
        if not smartctl:
            return False

        try:
            result = subprocess.run(
                [smartctl, "-i", device],
                capture_output=True,
                text=True,
                timeout=5,
            )
            # Return code 0 or 4 (SMART not available but device exists)
            return result.returncode in (0, 4)
        except (subprocess.SubprocessError, OSError):
            return False
    
    def _get_device_info(self, device: str) -> Optional[dict]:
        """Get basic device information."""
        smartctl = _get_smartctl_path()
        if not smartctl:
            return None

        try:
            result = subprocess.run(
                [smartctl, "-i", device],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode not in (0, 4):
                return None
            
            info = {
                "model": "",
                "serial": "",
                "is_nvme": False,
            }
            
            output = result.stdout
            
            # Check for NVMe
            if "NVMe" in output or "nvme" in device:
                info["is_nvme"] = True
            
            # Parse model
            for pattern in [
                r"Model Family:\s*(.+)",
                r"Device Model:\s*(.+)",
                r"Model Number:\s*(.+)",
            ]:
                match = re.search(pattern, output)
                if match:
                    info["model"] = match.group(1).strip()
                    break
            
            # Parse serial
            match = re.search(r"Serial Number:\s*(.+)", output)
            if match:
                info["serial"] = match.group(1).strip()
            
            return info
            
        except (subprocess.SubprocessError, OSError):
            return None
    
    def _get_smart_attributes(self, device: str) -> dict[str, float]:
        """Get SMART attributes for a device."""
        attributes = {}
        
        # First check if it's NVMe
        is_nvme = "nvme" in device.lower()
        
        if is_nvme:
            attributes.update(self._get_nvme_attributes(device))
        else:
            attributes.update(self._get_ata_attributes(device))
        
        return attributes
    
    def _get_nvme_attributes(self, device: str) -> dict[str, float]:
        """Get NVMe health attributes."""
        attributes = {}
        smartctl = _get_smartctl_path()
        if not smartctl:
            return attributes

        try:
            result = subprocess.run(
                [smartctl, "-A", device],
                capture_output=True,
                text=True,
                timeout=10,
            )
            
            output = result.stdout
            
            # Parse percentage used
            match = re.search(r"Percentage Used:\s*(\d+)", output)
            if match:
                attributes["percentage_used"] = float(match.group(1))
            
            # Parse power on hours
            match = re.search(r"Power On Hours:\s*([\d,]+)", output)
            if match:
                hours = match.group(1).replace(",", "")
                attributes["power_on_hours"] = float(hours)
            
            # Parse available spare
            match = re.search(r"Available Spare:\s*(\d+)", output)
            if match:
                attributes["available_spare"] = float(match.group(1))
            
            # Parse media errors
            match = re.search(r"Media and Data Integrity Errors:\s*(\d+)", output)
            if match:
                attributes["media_errors"] = float(match.group(1))
                
        except (subprocess.SubprocessError, OSError):
            pass
        
        return attributes
    
    def _get_ata_attributes(self, device: str) -> dict[str, float]:
        """Get ATA/SATA SMART attributes."""
        attributes = {}
        smartctl = _get_smartctl_path()
        if not smartctl:
            return attributes

        try:
            result = subprocess.run(
                [smartctl, "-A", device],
                capture_output=True,
                text=True,
                timeout=10,
            )
            
            output = result.stdout
            
            # Define attributes we want to extract
            # Format: ID# ATTRIBUTE_NAME FLAG VALUE WORST THRESH TYPE UPDATED WHEN_FAILED RAW_VALUE
            attr_patterns = {
                "reallocated_sector_ct": r"5\s+Reallocated_Sector_Ct\s+\S+\s+\d+\s+\d+\s+\d+\s+\S+\s+\S+\s+\S+\s+(\d+)",
                "current_pending_sector": r"197\s+Current_Pending_Sector\s+\S+\s+\d+\s+\d+\s+\d+\s+\S+\s+\S+\s+\S+\s+(\d+)",
                "power_on_hours": r"9\s+Power_On_Hours\s+\S+\s+\d+\s+\d+\s+\d+\s+\S+\s+\S+\s+\S+\s+(\d+)",
                "media_wearout_indicator": r"233\s+Media_Wearout_Indicator\s+\S+\s+(\d+)",
                "temperature_celsius": r"194\s+Temperature_Celsius\s+\S+\s+\d+\s+\d+\s+\d+\s+\S+\s+\S+\s+\S+\s+(\d+)",
            }
            
            for attr_name, pattern in attr_patterns.items():
                match = re.search(pattern, output)
                if match:
                    attributes[attr_name] = float(match.group(1))
                    
        except (subprocess.SubprocessError, OSError):
            pass
        
        return attributes
    
    def _get_unit(self, metric: str) -> Optional[str]:
        """Get the unit for a metric."""
        units = {
            "reallocated_sector_ct": "count",
            "current_pending_sector": "count",
            "power_on_hours": "hours",
            "media_wearout_indicator": "%",
            "percentage_used": "%",
            "available_spare": "%",
            "media_errors": "count",
            "temperature_celsius": "C",
        }
        return units.get(metric)
