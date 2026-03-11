"""
NVIDIA GPU collector using nvidia-smi.

Collects GPU temperature, utilization, and memory metrics when nvidia-smi
is available.
"""

import subprocess
from typing import Optional

from ..core.capabilities import Capabilities
from .base import Collector, ComponentInfo, TelemetryPoint


class NvidiaGPUCollector(Collector):
    """Collector for NVIDIA GPU metrics via nvidia-smi."""
    
    @property
    def name(self) -> str:
        return "gpu_nvidia_smi"
    
    @property
    def component_type(self) -> str:
        return "gpu"
    
    def is_supported(self, caps: Capabilities) -> bool:
        return caps.has_nvidia_smi
    
    def inventory(self, machine_id: str, caps: Capabilities) -> list[ComponentInfo]:
        """Inventory NVIDIA GPUs on this system."""
        if not caps.has_nvidia_smi:
            return []
        
        components = []
        
        try:
            # Query GPU names
            result = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=index,name,memory.total",
                    "--format=csv,noheader,nounits"
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            
            if result.returncode == 0:
                for line in result.stdout.strip().split("\n"):
                    if line:
                        parts = [p.strip() for p in line.split(",")]
                        if len(parts) >= 3:
                            idx = parts[0]
                            name = parts[1]
                            mem_total = parts[2]
                            
                            components.append(ComponentInfo(
                                component_id=f"{machine_id}_gpu{idx}",
                                type="gpu",
                                name=f"gpu{idx}",
                                meta={
                                    "model": name,
                                    "memory_total_mb": float(mem_total) if mem_total else None,
                                },
                            ))
        except (subprocess.SubprocessError, OSError):
            pass
        
        return components
    
    def collect(self, machine_id: str, caps: Capabilities) -> list[TelemetryPoint]:
        """Collect current GPU metrics."""
        if not caps.has_nvidia_smi:
            return []
        
        points = []
        
        try:
            # Query all GPU metrics at once
            result = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=index,temperature.gpu,utilization.gpu,utilization.memory,memory.total,memory.used",
                    "--format=csv,noheader,nounits"
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            
            if result.returncode == 0:
                for line in result.stdout.strip().split("\n"):
                    if line:
                        parts = [p.strip() for p in line.split(",")]
                        if len(parts) >= 6:
                            idx = parts[0]
                            component_id = f"{machine_id}_gpu{idx}"
                            
                            # Temperature
                            if parts[1] and parts[1] != "[N/A]":
                                points.append(TelemetryPoint.now(
                                    machine_id=machine_id,
                                    component_id=component_id,
                                    metric="gpu_temp_c",
                                    value=float(parts[1]),
                                    unit="C",
                                ))
                            
                            # GPU utilization
                            if parts[2] and parts[2] != "[N/A]":
                                points.append(TelemetryPoint.now(
                                    machine_id=machine_id,
                                    component_id=component_id,
                                    metric="gpu_util_percent",
                                    value=float(parts[2]),
                                    unit="%",
                                ))
                            
                            # Memory utilization
                            if parts[3] and parts[3] != "[N/A]":
                                points.append(TelemetryPoint.now(
                                    machine_id=machine_id,
                                    component_id=component_id,
                                    metric="gpu_mem_util_percent",
                                    value=float(parts[3]),
                                    unit="%",
                                ))
                            
                            # Memory total
                            if parts[4] and parts[4] != "[N/A]":
                                points.append(TelemetryPoint.now(
                                    machine_id=machine_id,
                                    component_id=component_id,
                                    metric="gpu_mem_total_mb",
                                    value=float(parts[4]),
                                    unit="MB",
                                ))
                            
                            # Memory used
                            if parts[5] and parts[5] != "[N/A]":
                                points.append(TelemetryPoint.now(
                                    machine_id=machine_id,
                                    component_id=component_id,
                                    metric="gpu_mem_used_mb",
                                    value=float(parts[5]),
                                    unit="MB",
                                ))
        except (subprocess.SubprocessError, OSError):
            pass
        
        return points
