"""
CPU temperature collector using HWiNFO shared memory.

Collects CPU temperature metrics when HWiNFO is running with shared memory enabled.
Requires HWiNFO64/32 to be running with "Shared Memory Support" enabled in settings.
"""

import ctypes
import struct
from typing import Optional, Dict

from ..core.capabilities import Capabilities
from .base import Collector, ComponentInfo, TelemetryPoint


# HWiNFO Shared Memory Constants
HWINFO_SENSORS_SM2_NAME = "Global\\HWiNFO_SENS_SM2"
# Signature observed from HWiNFO shared memory ("HWiS" little-endian)
HWINFO_SIGNATURE = 0x53695748


class HWiNFOHeader(ctypes.Structure):
    """HWiNFO shared memory header structure."""
    _pack_ = 1
    _fields_ = [
        ("dwSignature", ctypes.c_uint32),
        ("dwVersion", ctypes.c_uint32),
        ("dwRevision", ctypes.c_uint32),
        ("poll_time", ctypes.c_int64),
        ("dwOffsetOfSensorSection", ctypes.c_uint32),
        ("dwSizeOfSensorElement", ctypes.c_uint32),
        ("dwNumSensorElements", ctypes.c_uint32),
        ("dwOffsetOfReadingSection", ctypes.c_uint32),
        ("dwSizeOfReadingElement", ctypes.c_uint32),
        ("dwNumReadingElements", ctypes.c_uint32),
    ]


def _check_hwinfo_shared_memory() -> bool:
    """Check if HWiNFO shared memory is accessible."""
    import platform
    import os

    # Must check platform BEFORE accessing ctypes.windll
    if platform.system() != "Windows":
        return False

    # Skip if running under MINGW/Git Bash (causes segfaults with ctypes.windll)
    if 'MSYSTEM' in os.environ:
        return False

    try:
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


class HWiNFOReader:
    """Reader for HWiNFO shared memory."""

    def __init__(self):
        self.handle = None
        self.ptr = None
        self.header: Optional[HWiNFOHeader] = None
        self._max_view_size = 0

    def open(self) -> bool:
        """Open HWiNFO shared memory."""
        import platform
        import os

        # Must check platform BEFORE accessing ctypes.windll
        if platform.system() != "Windows":
            return False

        # Avoid known hang under MINGW/Git Bash terminals
        if 'MSYSTEM' in os.environ:
            return False

        try:
            kernel32 = ctypes.windll.kernel32

            # Ensure correct pointer sizes on 64-bit Python
            kernel32.OpenFileMappingW.restype = ctypes.c_void_p
            kernel32.OpenFileMappingW.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_wchar_p]
            kernel32.MapViewOfFile.restype = ctypes.c_void_p
            kernel32.MapViewOfFile.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint32,
                ctypes.c_uint32,
                ctypes.c_uint32,
                ctypes.c_size_t,
            ]
            kernel32.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
            kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

            # Open the shared memory mapping
            self.handle = kernel32.OpenFileMappingW(
                0x0004,  # FILE_MAP_READ
                False,
                HWINFO_SENSORS_SM2_NAME
            )

            if not self.handle:
                return False

            # Map view of file (entire mapping)
            self.ptr = kernel32.MapViewOfFile(
                self.handle,
                0x0004,  # FILE_MAP_READ
                0,
                0,
                0
            )

            if not self.ptr:
                self.close()
                return False

            # Store as plain ints for pointer arithmetic
            self.handle = int(self.handle)
            self.ptr = int(self.ptr)

            # Read header using safe memmove
            header_buffer = ctypes.create_string_buffer(ctypes.sizeof(HWiNFOHeader))
            ctypes.memmove(header_buffer, self.ptr, ctypes.sizeof(HWiNFOHeader))
            self.header = HWiNFOHeader.from_buffer_copy(header_buffer)

            # Verify signature
            if self.header.dwSignature != HWINFO_SIGNATURE:
                self.close()
                return False

            # Sanity check header values
            if (self.header.dwNumReadingElements > 10000 or
                self.header.dwSizeOfReadingElement > 10000 or
                self.header.dwOffsetOfReadingSection > 1000000):
                self.close()
                return False

            # Compute a conservative view limit to avoid overruns
            estimated_size = (
                self.header.dwOffsetOfReadingSection +
                (self.header.dwSizeOfReadingElement * min(self.header.dwNumReadingElements, 1000))
            )
            # Cap to 8 MB to stay safe even if header values are off
            self._max_view_size = min(estimated_size, 8 * 1024 * 1024)

            return True

        except Exception:
            self.close()
            return False

    def _read_bytes(self, offset: int, length: int) -> bytes:
        """Read a slice of bytes from the shared memory mapping."""
        if not self.ptr or not self._max_view_size:
            return b""

        try:
            if offset < 0 or offset >= self._max_view_size:
                return b""
            safe_length = min(length, max(0, self._max_view_size - offset))

            buffer = ctypes.create_string_buffer(safe_length)
            ctypes.memmove(buffer, self.ptr + offset, safe_length)
            return buffer.raw
        except Exception:
            return b""

    def close(self):
        """Close HWiNFO shared memory."""
        import platform

        if platform.system() != "Windows":
            return

        try:
            kernel32 = ctypes.windll.kernel32
            if self.ptr:
                kernel32.UnmapViewOfFile(self.ptr)
                self.ptr = None
            if self.handle:
                kernel32.CloseHandle(self.handle)
                self.handle = None
        except Exception:
            pass

        self.header = None
        self._max_view_size = 0

    def get_cpu_temperatures(self) -> Dict[str, float]:
        """Extract CPU temperature readings using correct HWiNFO structure offsets."""
        if not self.ptr or not self.header:
            return {}

        temperatures = {}

        try:
            # Get reading section parameters
            reading_offset = self.header.dwOffsetOfReadingSection
            reading_size = self.header.dwSizeOfReadingElement
            num_readings = self.header.dwNumReadingElements

            # Sanity check: prevent reading too many elements
            if num_readings > 1000 or reading_size == 0 or reading_size > 10000:
                return {}

            # Limit loop iterations for safety
            max_iterations = min(num_readings, 1000)
            shm_size = self._max_view_size
            if shm_size == 0:
                return {}

            for i in range(max_iterations):
                try:
                    offset = reading_offset + (i * reading_size)
                    if offset + reading_size > shm_size:
                        break

                    reading_bytes = self._read_bytes(offset, reading_size)
                    if len(reading_bytes) < 292:
                        continue

                    label_name = reading_bytes[12:140].split(b'\x00', 1)[0].decode('utf-8', errors='ignore')

                    # Skip if label is empty
                    if not label_name:
                        continue

                    unit = reading_bytes[268:284].split(b'\x00', 1)[0].decode('utf-8', errors='ignore')
                    unit_simplified = "".join(ch for ch in unit.lower() if ch.isalpha())
                    value = struct.unpack('<d', reading_bytes[284:292])[0]

                    # Skip if value is NaN or out of reasonable range
                    if not (-200 < value < 200):
                        continue

                    # Filter for CPU temperature sensors
                    label_lower = label_name.lower()
                    if ('cpu' in label_lower or 'core' in label_lower or 'package' in label_lower) and \
                       ('temp' in label_lower or unit_simplified == 'c'):
                        temperatures[label_name] = value

                    # Safety limit: stop if we found enough temperatures
                    if len(temperatures) > 50:
                        break

                except Exception:
                    # Skip this reading if there's an error
                    continue

        except Exception:
            pass

        return temperatures

    def get_all_sensors(self) -> Dict[str, float]:
        """Extract all sensor readings using correct structure offsets (for debugging)."""
        if not self.ptr or not self.header:
            return {}

        sensors = {}

        try:
            reading_offset = self.header.dwOffsetOfReadingSection
            reading_size = self.header.dwSizeOfReadingElement
            num_readings = self.header.dwNumReadingElements

            # Limit to prevent hangs
            max_iterations = min(num_readings, 1000)
            shm_size = self._max_view_size
            if shm_size == 0:
                return {}

            for i in range(max_iterations):
                try:
                    offset = reading_offset + (i * reading_size)
                    if offset + reading_size > shm_size:
                        break

                    reading_bytes = self._read_bytes(offset, reading_size)
                    if len(reading_bytes) < 292:
                        continue

                    label_name = reading_bytes[12:140].split(b'\x00', 1)[0].decode('utf-8', errors='ignore')

                    if not label_name:
                        continue

                    unit = reading_bytes[268:284].split(b'\x00', 1)[0].decode('utf-8', errors='ignore')
                    value = struct.unpack('<d', reading_bytes[284:292])[0]

                    sensors[f"{label_name} ({unit})"] = value

                except Exception:
                    continue

        except Exception:
            pass

        return sensors


class CpuHWiNFOCollector(Collector):
    """Collector for CPU temperature metrics via HWiNFO shared memory."""

    @property
    def name(self) -> str:
        return "cpu_hwinfo"

    @property
    def component_type(self) -> str:
        return "cpu"

    def is_supported(self, caps: Capabilities) -> bool:
        """Check if HWiNFO shared memory is available."""
        # Only supported on Windows
        if caps.os != "Windows":
            return False

        # Check if shared memory is accessible
        return caps.has_hwinfo

    def inventory(self, machine_id: str, caps: Capabilities) -> list[ComponentInfo]:
        """
        Inventory CPU components with temperature sensors.

        Note: This collector adds temperature data to the main cpu0 component
        created by CPUCollector, rather than creating a separate component.
        """
        if not self.is_supported(caps):
            return []

        # Don't create a separate component - add to existing cpu0
        return []

    def collect(self, machine_id: str, caps: Capabilities) -> list[TelemetryPoint]:
        """Collect current CPU temperature metrics from HWiNFO."""
        if not self.is_supported(caps):
            return []

        points = []
        component_id = f"{machine_id}_cpu0"

        reader = HWiNFOReader()

        try:
            if not reader.open():
                return []

            temperatures = reader.get_cpu_temperatures()

            # Collect all temperature values for aggregation
            temp_values = []

            for sensor_name, value in temperatures.items():
                # Skip invalid values
                if value < -100 or value > 150:
                    continue

                temp_values.append(value)

                # Clean up sensor name for metric
                # e.g., "CPU (Tctl/Tdie)" -> "temp_cpu_tctl_tdie"
                metric_name = sensor_name.lower()
                metric_name = metric_name.replace('(', '').replace(')', '')
                metric_name = metric_name.replace('/', '_').replace(' ', '_')
                metric_name = metric_name.replace('#', '').replace('.', '_')
                metric_name = f"hwinfo_{metric_name}"

                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric=metric_name,
                    value=value,
                    unit="C",
                ))

            # Add aggregate metrics if we have temperature data
            if temp_values:
                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="hwinfo_temp_avg",
                    value=sum(temp_values) / len(temp_values),
                    unit="C",
                ))

                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="hwinfo_temp_max",
                    value=max(temp_values),
                    unit="C",
                ))

                points.append(TelemetryPoint.now(
                    machine_id=machine_id,
                    component_id=component_id,
                    metric="hwinfo_temp_min",
                    value=min(temp_values),
                    unit="C",
                ))
        except Exception:
            # Catch any errors (including segfaults from ctypes)
            return []
        finally:
            try:
                reader.close()
            except Exception:
                pass

        return points
