"""
CPU temperature collector using LibreHardwareMonitor WMI interface.

Collects CPU temperature metrics when LibreHardwareMonitor is running.
This requires LibreHardwareMonitor to be running with administrator privileges.
"""

from typing import Optional
import subprocess

from ..core.capabilities import Capabilities
from .base import Collector, ComponentInfo, TelemetryPoint


def _check_librehardware_wmi() -> bool:
    """Check if LibreHardwareMonitor WMI interface is available."""
    try:
        result = subprocess.run(
            [
                "powershell",
                "-Command",
                "Get-WmiObject -Namespace root\\LibreHardwareMonitor -Class Sensor -ErrorAction Stop | Select-Object -First 1"
            ],
            capture_output=True,
            timeout=5,
            text=True,
        )
        return result.returncode == 0 and result.stdout.strip() != ""
    except (subprocess.SubprocessError, OSError):
        return False


class CpuLibreHardwareCollector(Collector):
    """Collector for CPU temperature metrics via LibreHardwareMonitor WMI."""

    @property
    def name(self) -> str:
        return "cpu_librehardware"

    @property
    def component_type(self) -> str:
        return "cpu"

    def is_supported(self, caps: Capabilities) -> bool:
        """Check if LibreHardwareMonitor WMI is available."""
        # Only supported on Windows
        if caps.os != "Windows":
            return False

        # Check if WMI interface is available
        return _check_librehardware_wmi()

    def inventory(self, machine_id: str, caps: Capabilities) -> list[ComponentInfo]:
        """
        Inventory CPU components with temperature sensors.

        Note: This collector adds temperature data to the main cpu0 component
        created by CPUCollector, rather than creating a separate component.
        """
        if not self.is_supported(caps):
            return []

        # Don't create a separate component - we'll add temperature data
        # to the existing cpu0 component created by CPUCollector
        return []

    def collect(self, machine_id: str, caps: Capabilities) -> list[TelemetryPoint]:
        """
        Collect current CPU temperature metrics.

        Temperature data is added to the main cpu0 component to keep all
        CPU metrics together in one place.
        """
        if not self.is_supported(caps):
            return []

        points = []
        # Use the same component ID as CPUCollector
        component_id = f"{machine_id}_cpu0"

        # First, try to get TjMax value for conversion
        tjmax = self._get_tjmax()

        # Query for all CPU temperature values
        try:
            result = subprocess.run(
                [
                    "powershell",
                    "-Command",
                    (
                        "Get-WmiObject -Namespace root\\LibreHardwareMonitor -Class Sensor | "
                        "Where-Object { $_.Parent -like '*cpu*' -and $_.SensorType -eq 'Temperature' } | "
                        "Select-Object Name, Value"
                    )
                ],
                capture_output=True,
                timeout=10,
                text=True,
            )

            if result.returncode != 0:
                return []

            lines = result.stdout.strip().split('\n')
            # Skip header lines
            sensor_lines = [l for l in lines if l.strip() and not l.startswith('-')
                          and 'Name' not in l and 'Value' not in l]

            # Parse and sort sensors
            sensor_data = []
            temperatures = []

            for line in sensor_lines:
                parts = line.strip().split()
                if len(parts) >= 2:
                    try:
                        sensor_name = ' '.join(parts[:-1])
                        value = float(parts[-1])

                        # Skip "Distance to TjMax" sensors - we'll convert them to actual temps
                        if 'distance' in sensor_name.lower() and 'tjmax' in sensor_name.lower():
                            # Convert to actual temperature
                            if tjmax:
                                actual_temp = tjmax - value
                                # Create a new sensor name for the actual temperature
                                core_name = sensor_name.replace('Distance to TjMax', '').strip()
                                sensor_data.append((core_name, actual_temp))
                                temperatures.append(actual_temp)
                        else:
                            # Regular temperature sensor
                            sensor_data.append((sensor_name, value))
                            temperatures.append(value)
                    except (ValueError, IndexError):
                        continue

            # Sort sensors by core number
            def extract_core_number(sensor_name):
                """Extract core number from sensor name for sorting."""
                import re
                # Look for patterns like "Core #1", "CPU Core #12", etc.
                match = re.search(r'#(\d+)', sensor_name)
                if match:
                    return int(match.group(1))
                # Look for patterns like "Core 1", "CPU Core 12", etc.
                match = re.search(r'core\s+(\d+)', sensor_name.lower())
                if match:
                    return int(match.group(1))
                # No number found, put at end
                return 999999

            sensor_data.sort(key=lambda x: extract_core_number(x[0]))

            # Create telemetry points in sorted order
            for sensor_name, value in sensor_data:
                metric_name = f"temp_{sensor_name.lower().replace(' ', '_').replace('#', '')}"
                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric=metric_name,
                    value=value,
                    unit="C",
                ))

            # Add aggregate metrics
            if temperatures:
                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="temp_avg",
                    value=sum(temperatures) / len(temperatures),
                    unit="C",
                ))

                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="temp_max",
                    value=max(temperatures),
                    unit="C",
                ))

                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="temp_min",
                    value=min(temperatures),
                    unit="C",
                ))

        except (subprocess.SubprocessError, OSError):
            pass

        return points

    def _get_tjmax(self) -> Optional[float]:
        """Get TjMax value from LibreHardwareMonitor if available."""
        try:
            result = subprocess.run(
                [
                    "powershell",
                    "-Command",
                    (
                        "Get-WmiObject -Namespace root\\LibreHardwareMonitor -Class Sensor | "
                        "Where-Object { $_.Name -like '*TjMax*' -or $_.Name -like '*Tj Max*' } | "
                        "Select-Object -First 1 Value"
                    )
                ],
                capture_output=True,
                timeout=5,
                text=True,
            )

            if result.returncode == 0 and result.stdout.strip():
                lines = [l for l in result.stdout.strip().split('\n')
                        if l.strip() and not l.startswith('-') and 'Value' not in l]
                if lines:
                    return float(lines[0].strip())
        except (subprocess.SubprocessError, OSError, ValueError):
            pass

        # Default TjMax for modern Intel CPUs if not found
        return 100.0
