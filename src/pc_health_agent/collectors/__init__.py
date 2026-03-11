"""Collector modules for PC Health Agent."""

from .base import Collector, ComponentInfo, TelemetryPoint
from .cpu_psutil import CPUCollector
from .cpu_hwinfo import CpuHWiNFOCollector
from .cpu_librehardware import CpuLibreHardwareCollector
from .memory_psutil import MemoryCollector
from .battery_psutil import BatteryCollector
from .disk_io_psutil import DiskIOCollector
from .disk_smartctl import DiskSmartCollector
from .gpu_nvidia_smi import NvidiaGPUCollector


# All available collectors
ALL_COLLECTORS: list[type[Collector]] = [
    CPUCollector,
    CpuHWiNFOCollector,
    CpuLibreHardwareCollector,
    MemoryCollector,
    BatteryCollector,
    DiskIOCollector,
    DiskSmartCollector,
    NvidiaGPUCollector,
]


def get_supported_collectors(caps) -> list[Collector]:
    """
    Get instances of all collectors that are supported on this system.
    
    Args:
        caps: Detected system capabilities
        
    Returns:
        List of collector instances
    """
    collectors = []
    for collector_class in ALL_COLLECTORS:
        try:
            collector = collector_class()
            if collector.is_supported(caps):
                collectors.append(collector)
        except Exception:
            pass
    return collectors


__all__ = [
    "Collector",
    "ComponentInfo",
    "TelemetryPoint",
    "CPUCollector",
    "CpuHWiNFOCollector",
    "CpuLibreHardwareCollector",
    "MemoryCollector",
    "BatteryCollector",
    "DiskIOCollector",
    "DiskSmartCollector",
    "NvidiaGPUCollector",
    "ALL_COLLECTORS",
    "get_supported_collectors",
]
