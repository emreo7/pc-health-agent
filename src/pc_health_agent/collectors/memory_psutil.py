"""
Memory collector using psutil.

Collects RAM and swap usage metrics.
"""

import psutil

from ..core.capabilities import Capabilities
from .base import Collector, ComponentInfo, TelemetryPoint


class MemoryCollector(Collector):
    """Collector for memory metrics via psutil."""
    
    @property
    def name(self) -> str:
        return "memory_psutil"
    
    @property
    def component_type(self) -> str:
        return "memory"
    
    def is_supported(self, caps: Capabilities) -> bool:
        # Memory metrics are always available via psutil
        return True
    
    def inventory(self, machine_id: str, caps: Capabilities) -> list[ComponentInfo]:
        """Inventory memory on this system."""
        components = []
        
        try:
            mem = psutil.virtual_memory()
            swap = psutil.swap_memory()
            
            components.append(ComponentInfo(
                component_id=f"{machine_id}_memory0",
                type="memory",
                name="memory0",
                meta={
                    "total_bytes": mem.total,
                    "total_gb": round(mem.total / (1024**3), 2),
                    "swap_total_bytes": swap.total,
                    "swap_total_gb": round(swap.total / (1024**3), 2),
                },
            ))
        except Exception:
            # Fallback with minimal info
            components.append(ComponentInfo(
                component_id=f"{machine_id}_memory0",
                type="memory",
                name="memory0",
                meta={},
            ))
        
        return components
    
    def collect(self, machine_id: str, caps: Capabilities) -> list[TelemetryPoint]:
        """Collect current memory metrics."""
        points = []
        component_id = f"{machine_id}_memory0"
        
        # Virtual memory
        try:
            mem = psutil.virtual_memory()
            
            points.append(TelemetryPoint.now(
                machine_id=machine_id,
                component_id=component_id,
                metric="mem_used_bytes",
                value=float(mem.used),
                unit="bytes",
            ))
            
            points.append(TelemetryPoint.now(
                machine_id=machine_id,
                component_id=component_id,
                metric="mem_available_bytes",
                value=float(mem.available),
                unit="bytes",
            ))
            
            points.append(TelemetryPoint.now(
                machine_id=machine_id,
                component_id=component_id,
                metric="mem_percent",
                value=mem.percent,
                unit="%",
            ))
            
            points.append(TelemetryPoint.now(
                machine_id=machine_id,
                component_id=component_id,
                metric="mem_total_bytes",
                value=float(mem.total),
                unit="bytes",
            ))
        except Exception:
            pass
        
        # Swap memory
        try:
            swap = psutil.swap_memory()
            
            points.append(TelemetryPoint.now(
                machine_id=machine_id,
                component_id=component_id,
                metric="swap_used_bytes",
                value=float(swap.used),
                unit="bytes",
            ))
            
            points.append(TelemetryPoint.now(
                machine_id=machine_id,
                component_id=component_id,
                metric="swap_percent",
                value=swap.percent,
                unit="%",
            ))
            
            points.append(TelemetryPoint.now(
                machine_id=machine_id,
                component_id=component_id,
                metric="swap_total_bytes",
                value=float(swap.total),
                unit="bytes",
            ))
        except Exception:
            pass
        
        return points
