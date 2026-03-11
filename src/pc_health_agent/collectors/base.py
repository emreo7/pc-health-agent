"""
Base collector interface for PC Health Agent.

Defines the abstract interface and data classes that all collectors must implement.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from ..core.capabilities import Capabilities
from ..utils.timeparse import now_utc


@dataclass
class ComponentInfo:
    """Information about a hardware/software component."""
    
    component_id: str
    type: str  # cpu, memory, battery, disk, gpu
    name: str  # Human-readable name like "cpu0", "disk0"
    meta: dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        # Ensure component_id follows convention
        if not self.component_id:
            self.component_id = f"{self.type}_{self.name}"


@dataclass
class TelemetryPoint:
    """A single telemetry measurement."""
    
    ts: datetime
    machine_id: str
    component_id: str
    metric: str
    value: float
    unit: Optional[str] = None
    
    @classmethod
    def now(
        cls,
        machine_id: str,
        component_id: str,
        metric: str,
        value: float,
        unit: Optional[str] = None
    ) -> "TelemetryPoint":
        """Create a telemetry point with current timestamp."""
        return cls(
            ts=now_utc(),
            machine_id=machine_id,
            component_id=component_id,
            metric=metric,
            value=value,
            unit=unit,
        )
    
    def to_db_tuple(self) -> tuple:
        """Convert to tuple for database insertion."""
        return (
            self.ts,
            self.machine_id,
            self.component_id,
            self.metric,
            self.value,
            self.unit,
        )


class Collector(ABC):
    """
    Abstract base class for telemetry collectors.
    
    Each collector is responsible for:
    1. Detecting if it's supported on the current system
    2. Inventorying the components it can monitor
    3. Collecting telemetry from those components
    """
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Unique name for this collector."""
        pass
    
    @property
    @abstractmethod
    def component_type(self) -> str:
        """Type of component this collector monitors (cpu, memory, etc.)."""
        pass
    
    @abstractmethod
    def is_supported(self, caps: Capabilities) -> bool:
        """
        Check if this collector is supported on the current system.
        
        Args:
            caps: Detected system capabilities
            
        Returns:
            True if collector can run on this system
        """
        pass
    
    @abstractmethod
    def inventory(self, machine_id: str, caps: Capabilities) -> list[ComponentInfo]:
        """
        Discover components that this collector can monitor.
        
        Args:
            machine_id: ID of the current machine
            caps: Detected system capabilities
            
        Returns:
            List of components found
        """
        pass
    
    @abstractmethod
    def collect(self, machine_id: str, caps: Capabilities) -> list[TelemetryPoint]:
        """
        Collect current telemetry from all components.
        
        Args:
            machine_id: ID of the current machine
            caps: Detected system capabilities
            
        Returns:
            List of telemetry points
        """
        pass
    
    def safe_collect(self, machine_id: str, caps: Capabilities) -> list[TelemetryPoint]:
        """
        Safely collect telemetry, catching any exceptions.
        
        Returns empty list on error.
        """
        try:
            if not self.is_supported(caps):
                return []
            return self.collect(machine_id, caps)
        except Exception:
            return []
    
    def safe_inventory(self, machine_id: str, caps: Capabilities) -> list[ComponentInfo]:
        """
        Safely inventory components, catching any exceptions.
        
        Returns empty list on error.
        """
        try:
            if not self.is_supported(caps):
                return []
            return self.inventory(machine_id, caps)
        except Exception:
            return []
