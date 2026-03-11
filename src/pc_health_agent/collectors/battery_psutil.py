"""
Battery collector using psutil.

Collects battery charge level, power state, and estimated time remaining.
"""

import psutil

from ..core.capabilities import Capabilities
from .base import Collector, ComponentInfo, TelemetryPoint


class BatteryCollector(Collector):
    """Collector for battery metrics via psutil."""
    
    @property
    def name(self) -> str:
        return "battery_psutil"
    
    @property
    def component_type(self) -> str:
        return "battery"
    
    def is_supported(self, caps: Capabilities) -> bool:
        return caps.has_battery
    
    def inventory(self, machine_id: str, caps: Capabilities) -> list[ComponentInfo]:
        """Inventory battery on this system."""
        if not caps.has_battery:
            return []
        
        components = []
        
        try:
            battery = psutil.sensors_battery()
            if battery:
                components.append(ComponentInfo(
                    component_id=f"{machine_id}_battery0",
                    type="battery",
                    name="battery0",
                    meta={
                        "has_power_plugged_info": True,
                        "has_time_left_info": battery.secsleft != psutil.POWER_TIME_UNKNOWN,
                    },
                ))
        except Exception:
            pass
        
        return components
    
    def collect(self, machine_id: str, caps: Capabilities) -> list[TelemetryPoint]:
        """Collect current battery metrics."""
        if not caps.has_battery:
            return []
        
        points = []
        component_id = f"{machine_id}_battery0"
        
        try:
            battery = psutil.sensors_battery()
            if battery:
                # Battery percentage
                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="battery_percent",
                    value=battery.percent,
                    unit="%",
                ))
                
                # Plugged in status (0 or 1)
                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="battery_plugged",
                    value=1.0 if battery.power_plugged else 0.0,
                    unit="bool",
                ))
                
                # Seconds left
                # psutil returns special values:
                # - POWER_TIME_UNKNOWN = -1
                # - POWER_TIME_UNLIMITED = -2 (when plugged in)
                secs_left = battery.secsleft
                if secs_left == psutil.POWER_TIME_UNKNOWN:
                    secs_left = -1
                elif secs_left == psutil.POWER_TIME_UNLIMITED:
                    secs_left = -2
                
                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="battery_secs_left",
                    value=float(secs_left),
                    unit="seconds",
                ))
        except Exception:
            pass
        
        return points
