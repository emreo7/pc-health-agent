"""
CPU collector using psutil.

Collects CPU utilization, frequency, and context switch metrics.
"""

import psutil

from ..core.capabilities import Capabilities
from .base import Collector, ComponentInfo, TelemetryPoint


class CPUCollector(Collector):
    """Collector for CPU metrics via psutil."""
    
    @property
    def name(self) -> str:
        return "cpu_psutil"
    
    @property
    def component_type(self) -> str:
        return "cpu"
    
    def is_supported(self, caps: Capabilities) -> bool:
        # CPU metrics are always available via psutil
        return True
    
    def inventory(self, machine_id: str, caps: Capabilities) -> list[ComponentInfo]:
        """Inventory CPU(s) on this system."""
        components = []
        
        # Get CPU info
        cpu_count = psutil.cpu_count(logical=True) or 1
        physical_count = psutil.cpu_count(logical=False) or 1
        
        # Try to get frequency info
        freq_info = {}
        try:
            freq = psutil.cpu_freq()
            if freq:
                freq_info = {
                    "max_freq_mhz": freq.max,
                    "min_freq_mhz": freq.min,
                }
        except Exception:
            pass
        
        components.append(ComponentInfo(
            component_id=f"{machine_id}_cpu0",
            type="cpu",
            name="cpu0",
            meta={
                "logical_cores": cpu_count,
                "physical_cores": physical_count,
                **freq_info,
            },
        ))
        
        return components
    
    def collect(self, machine_id: str, caps: Capabilities) -> list[TelemetryPoint]:
        """Collect current CPU metrics."""
        points = []
        component_id = f"{machine_id}_cpu0"
        
        # Total CPU percentage (blocking call with 0.1s interval for accuracy)
        try:
            cpu_percent = psutil.cpu_percent(interval=0.1)
            points.append(TelemetryPoint.now(
                machine_id=machine_id,
                component_id=component_id,
                metric="cpu_percent_total",
                value=cpu_percent,
                unit="%",
            ))
        except Exception:
            pass
        
        # Per-core CPU percentage
        try:
            per_cpu = psutil.cpu_percent(interval=None, percpu=True)
            for i, pct in enumerate(per_cpu):
                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric=f"cpu_percent_core_{i}",
                    value=pct,
                    unit="%",
                ))
        except Exception:
            pass
        
        # CPU frequency if available
        if caps.has_cpu_freq:
            try:
                freq = psutil.cpu_freq()
                if freq and freq.current:
                    points.append(TelemetryPoint.now(
                        machine_id=machine_id,
                        component_id=component_id,
                        metric="cpu_freq_current_mhz",
                        value=freq.current,
                        unit="MHz",
                    ))
            except Exception:
                pass
        
        # Context switches and interrupts
        try:
            stats = psutil.cpu_stats()
            if stats:
                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="cpu_ctx_switches",
                    value=float(stats.ctx_switches),
                    unit="count",
                ))
                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="cpu_interrupts",
                    value=float(stats.interrupts),
                    unit="count",
                ))
        except Exception:
            pass
        
        # CPU temperatures if available
        if caps.has_cpu_temps:
            try:
                temps = psutil.sensors_temperatures()
                if temps:
                    # Try common temperature sensor names
                    for sensor_name in ["coretemp", "k10temp", "cpu_thermal", "cpu-thermal"]:
                        if sensor_name in temps:
                            for entry in temps[sensor_name]:
                                points.append(TelemetryPoint.now(
                                    machine_id=machine_id,
                                    component_id=component_id,
                                    metric=f"cpu_temp_{entry.label or 'core'}_c",
                                    value=entry.current,
                                    unit="C",
                                ))
                            break
            except Exception:
                pass
        
        return points
