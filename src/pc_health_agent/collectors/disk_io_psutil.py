"""
Disk I/O collector using psutil.

Collects disk read/write operations, bytes transferred, and disk usage.
"""

import psutil

from ..core.capabilities import Capabilities
from ..utils.osinfo import get_root_filesystem_path
from .base import Collector, ComponentInfo, TelemetryPoint


class DiskIOCollector(Collector):
    """Collector for disk I/O metrics via psutil."""
    
    @property
    def name(self) -> str:
        return "disk_io_psutil"
    
    @property
    def component_type(self) -> str:
        return "disk"
    
    def is_supported(self, caps: Capabilities) -> bool:
        return caps.has_disk_io
    
    def inventory(self, machine_id: str, caps: Capabilities) -> list[ComponentInfo]:
        """Inventory disks on this system."""
        components = []
        
        try:
            # Get disk partitions for usage info
            partitions = psutil.disk_partitions()
            root_path = get_root_filesystem_path()
            
            # Find the root filesystem
            root_device = None
            for part in partitions:
                if part.mountpoint == root_path or part.mountpoint == "/":
                    root_device = part.device
                    break
            
            # Get disk IO counters per disk
            io_counters = psutil.disk_io_counters(perdisk=True)
            
            # Create component for each disk with IO counters
            for i, (disk_name, counters) in enumerate(io_counters.items()):
                # Skip loop devices, ram disks, etc.
                if disk_name.startswith(("loop", "ram", "dm-")):
                    continue
                
                is_root = root_device and disk_name in root_device
                
                components.append(ComponentInfo(
                    component_id=f"{machine_id}_disk_{disk_name}",
                    type="disk",
                    name=disk_name,
                    meta={
                        "is_root": is_root,
                    },
                ))
            
            # If no disks found via IO counters, add a generic disk0
            if not components:
                components.append(ComponentInfo(
                    component_id=f"{machine_id}_disk0",
                    type="disk",
                    name="disk0",
                    meta={"is_root": True},
                ))
                
        except Exception:
            # Fallback
            components.append(ComponentInfo(
                component_id=f"{machine_id}_disk0",
                type="disk",
                name="disk0",
                meta={},
            ))
        
        return components
    
    def collect(self, machine_id: str, caps: Capabilities) -> list[TelemetryPoint]:
        """Collect current disk metrics."""
        points = []
        
        # Collect IO counters per disk
        try:
            io_counters = psutil.disk_io_counters(perdisk=True)
            
            for disk_name, counters in io_counters.items():
                # Skip loop devices, ram disks, etc.
                if disk_name.startswith(("loop", "ram", "dm-")):
                    continue
                
                component_id = f"{machine_id}_disk_{disk_name}"
                
                # Read bytes (cumulative)
                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="read_bytes",
                    value=float(counters.read_bytes),
                    unit="bytes",
                ))
                
                # Write bytes (cumulative)
                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="write_bytes",
                    value=float(counters.write_bytes),
                    unit="bytes",
                ))
                
                # Read count (cumulative)
                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="read_count",
                    value=float(counters.read_count),
                    unit="count",
                ))
                
                # Write count (cumulative)
                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="write_count",
                    value=float(counters.write_count),
                    unit="count",
                ))
                
                # Read time (ms, if available)
                if hasattr(counters, 'read_time'):
                    points.append(TelemetryPoint.now(
                        machine_id=machine_id,
                        component_id=component_id,
                        metric="read_time_ms",
                        value=float(counters.read_time),
                        unit="ms",
                    ))
                
                # Write time (ms, if available)
                if hasattr(counters, 'write_time'):
                    points.append(TelemetryPoint.now(
                        machine_id=machine_id,
                        component_id=component_id,
                        metric="write_time_ms",
                        value=float(counters.write_time),
                        unit="ms",
                    ))
        except Exception:
            pass
        
        # Collect disk usage for root filesystem
        try:
            root_path = get_root_filesystem_path()
            usage = psutil.disk_usage(root_path)
            
            # Use a consistent component ID for root disk usage
            component_id = f"{machine_id}_disk_root"
            
            points.append(TelemetryPoint.now(
                machine_id=machine_id,
                component_id=component_id,
                metric="disk_used_bytes",
                value=float(usage.used),
                unit="bytes",
            ))
            
            points.append(TelemetryPoint.now(
                machine_id=machine_id,
                component_id=component_id,
                metric="disk_free_bytes",
                value=float(usage.free),
                unit="bytes",
            ))
            
            points.append(TelemetryPoint.now(
                machine_id=machine_id,
                component_id=component_id,
                metric="disk_total_bytes",
                value=float(usage.total),
                unit="bytes",
            ))
            
            points.append(TelemetryPoint.now(
                machine_id=machine_id,
                component_id=component_id,
                metric="disk_percent",
                value=usage.percent,
                unit="%",
            ))
        except Exception:
            pass
        
        return points
