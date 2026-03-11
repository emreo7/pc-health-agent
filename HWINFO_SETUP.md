# HWiNFO Integration Setup Guide

This guide explains how to set up and use HWiNFO with the PC Health Agent to collect enhanced hardware sensor data.

## ⚠️ CRITICAL REQUIREMENT

**THE SENSORS WINDOW MUST BE OPEN!**

HWiNFO shared memory is **ONLY** active when the Sensors window is open. If you:
- Only have the main HWiNFO window open → **WILL NOT WORK**
- Closed the Sensors window → **WILL NOT WORK**
- Only have HWiNFO in the system tray → **WILL NOT WORK**

**You MUST:**
1. Launch HWiNFO64/32
2. Click the **"Sensors"** button (or press `S`)
3. **Keep the Sensors window OPEN** (you can minimize it, but DO NOT close it)

---

## Overview

HWiNFO is a professional hardware monitoring tool that provides comprehensive sensor data for:
- CPU temperatures (per-core and package)
- Motherboard sensors (VRM, chipset temps)
- GPU temperatures and power
- Disk temperatures
- Fan speeds
- Voltages and power consumption

The PC Health Agent integrates with HWiNFO via **shared memory**, allowing real-time access to all sensor data.

---

## Prerequisites

### 1. Download and Install HWiNFO

- **Download:** https://www.hwinfo.com/download/
- **Choose either:**
  - HWiNFO64 (for 64-bit Windows)
  - HWiNFO32 (for 32-bit Windows)
- **Installation:** Use installer or portable version

### 2. System Requirements

- **Operating System:** Windows only (shared memory is Windows-specific)
- **Python Dependencies:** None (uses built-in `ctypes`)
- **Terminal:** PowerShell or CMD (Git Bash/MINGW is not supported due to ctypes incompatibility)

---

## Configuration Steps

### Step 1: Enable Shared Memory in HWiNFO

1. **Launch HWiNFO64/32**
2. Click the **⚙️ Settings** icon (or press `S`)
3. Navigate to the **"Shared Memory Support"** section (usually in the left panel)
4. **✓ Check "Enable Shared Memory Support"**
5. Click **OK** to save settings
6. **Restart HWiNFO** for changes to take effect

### Step 2: Open the Sensors Window (CRITICAL!)

**⚠️ THIS IS THE MOST IMPORTANT STEP!**

1. **In the HWiNFO main window, click the "Sensors" button**
   - Or press the `S` key on your keyboard
   - This will open a new window showing all hardware sensors

2. **Keep the Sensors window OPEN at all times**
   - You can minimize it to the taskbar
   - You can move it to another monitor
   - **DO NOT close this window!**
   - Shared memory is ONLY active when this window is open

3. **Verify the window is actually open**
   - Check your taskbar for a window titled "HWiNFO64 Sensors" or "Sensor Status"
   - If you don't see it, HWiNFO shared memory will NOT work

**Common mistake:** People enable shared memory but forget to open the Sensors window. The main HWiNFO window is NOT enough!

### Step 3: Verify Integration

Run the test script to verify HWiNFO is accessible:

```bash
cd pc-health-agent
python test_hwinfo.py
```

**Expected Output (if working):**
```
============================================================
HWiNFO Integration Test
============================================================

[1] Checking HWiNFO shared memory availability...
    ✓ HWiNFO shared memory is ACCESSIBLE

[2] Reading sensor data from HWiNFO...
    ✓ Successfully opened HWiNFO shared memory

[3] CPU Temperature Sensors:
    • CPU (Tctl/Tdie): 45.0°C
    • Core 0: 42.5°C
    • Core 1: 43.2°C
    ...

    Total CPU temperature sensors found: 8

[5] HWiNFO Shared Memory Info:
    Signature: 0x5348574E
    Version: 2
    Revision: 0
    Number of sensors: 156
    Number of readings: 423
```

**If NOT working:**
```
[1] Checking HWiNFO shared memory availability...
    ✗ HWiNFO shared memory is NOT accessible

Please ensure:
  1. HWiNFO64 or HWiNFO32 is running
  2. Settings > 'Shared Memory Support' is ENABLED
  3. The Sensors window is open
```

---

## Using HWiNFO with PC Health Agent

### Initialization

When you run `pc-health init`, you'll see:

```
[OK] Hardware capabilities detected:
  Battery: [OK] Available
  CPU Temperature: [X] Not available
  CPU Frequency: [OK] Available
  Disk I/O: [OK] Available
  SMART (smartctl): [OK] Available
  NVIDIA GPU (nvidia-smi): [X] Not available
  HWiNFO Sensors: [OK] Available          ← This should show [OK]
```

### Sample Collection

Run a single data collection:

```bash
pc-health sample
```

The agent will collect:
- All standard metrics (CPU usage, memory, disk I/O)
- **Enhanced CPU temperatures from HWiNFO** (per-core, package, etc.)

### Continuous Monitoring

Start continuous monitoring:

```bash
pc-health start
```

The agent will poll HWiNFO sensors every 30 seconds (default) along with other metrics.

---

## Collected Metrics from HWiNFO

The HWiNFO collector adds the following metrics to the `cpu0` component:

### Individual Sensors
- `hwinfo_cpu_tctl_tdie` - AMD Tctl/Tdie temperature
- `hwinfo_core_0`, `hwinfo_core_1`, ... - Per-core temperatures
- `hwinfo_cpu_package` - Package temperature (Intel)
- Any other CPU-related temperature sensors detected

### Aggregate Metrics
- `hwinfo_temp_avg` - Average of all CPU temperature sensors
- `hwinfo_temp_max` - Maximum temperature across all sensors
- `hwinfo_temp_min` - Minimum temperature across all sensors

All temperatures are in **degrees Celsius (°C)**.

---

## Important Limitations

### ⚠️ 12-Hour Limit (Free Version)

**The free version of HWiNFO only provides shared memory support for 12 hours.**

After 12 hours:
- Shared memory becomes unavailable
- You must **restart HWiNFO** to re-enable it
- The PC Health Agent will gracefully handle this (no crashes)

**Solutions:**
1. **Manual:** Restart HWiNFO every 12 hours
2. **Pro Version:** Purchase HWiNFO Pro (unlimited shared memory)
3. **Automated Script:** Use a scheduled task to restart HWiNFO

### Windows Only (PowerShell/CMD Required)

HWiNFO shared memory is Windows-specific and requires a native Windows terminal:

**✓ SUPPORTED:**
- PowerShell
- Command Prompt (CMD)
- Windows Terminal

**✗ NOT SUPPORTED:**
- Git Bash
- MINGW64/MSYS2
- Cygwin
- WSL (Windows Subsystem for Linux)

**Why?** The `ctypes.windll` library used to access Windows shared memory causes segmentation faults when run through POSIX-like environments (Git Bash, MINGW). The application will automatically disable HWiNFO integration when it detects these environments.

**On Linux/macOS:**
- The HWiNFO collector will be automatically disabled
- Other collectors (psutil-based) will continue to work

---

## Troubleshooting

### Problem: "HWiNFO Sensors: [X] Not available"

**Run the diagnostic tool first:**
```bash
cd pc-health-agent
python diagnose_hwinfo.py
```

This will tell you exactly what's wrong. Common issues:

**1. HWiNFO is not running**
- **Solution:** Launch HWiNFO64.exe or HWiNFO32.exe

**2. Sensors window is closed** ⚠️ **MOST COMMON ISSUE**
- **Solution:** Click the "Sensors" button in HWiNFO main window (or press `S`)
- **Verify:** Check taskbar for "HWiNFO64 Sensors" window
- **Remember:** Shared memory ONLY works when Sensors window is OPEN!

**3. Shared memory not enabled**
- **Solution:** Settings → Shared Memory Support → Enable checkbox → OK → Restart HWiNFO

**4. HWiNFO needs restart**
- **Solution:** Close HWiNFO completely, then restart it

**Quick checklist:**
1. ✓ Is HWiNFO64.exe or HWiNFO32.exe running? (Check Task Manager)
2. ✓ Is the **Sensors window** open? (Check taskbar - NOT just main window!)
3. ✓ Is "Shared Memory Support" enabled in settings?
4. ✓ Did you restart HWiNFO after enabling shared memory?
5. ✓ Are you running on Windows?

**Still not working?**
```bash
python diagnose_hwinfo.py
```

### Problem: No Temperature Sensors Found

Some systems may not expose CPU temperatures through HWiNFO's shared memory interface. Try:
1. Check if temperatures are visible in the HWiNFO Sensors window
2. Look for sensors named differently (the collector filters for "cpu", "core", "package")
3. Run `test_hwinfo.py` and check the "All Available Sensors" section

### Problem: Shared Memory Expired (12-hour limit)

**Symptoms:**
- HWiNFO collector stops working after 12 hours
- `test_hwinfo.py` shows "NOT accessible"

**Solution:**
1. Close HWiNFO completely
2. Relaunch HWiNFO
3. Verify shared memory is still enabled in settings
4. Run `pc-health init` again

---

## Comparison: HWiNFO vs LibreHardwareMonitor

| Feature | HWiNFO | LibreHardwareMonitor |
|---------|--------|----------------------|
| **Sensor Coverage** | Excellent (CPU, GPU, MB, disks) | Limited (CPU temps only) |
| **Stability** | Very stable, actively maintained | Less stable |
| **Windows 11 Support** | Full support | Partial support |
| **Access Method** | Shared memory (fast) | WMI (slower) |
| **Free Limitation** | 12-hour shared memory limit | None |
| **Admin Required** | No | Yes (for WMI) |

---

## Advanced Configuration

### Custom Sensor Filtering

The HWiNFO collector filters sensors in [cpu_hwinfo.py:125-129](pc-health-agent/src/pc_health_agent/collectors/cpu_hwinfo.py#L125-L129):

```python
if ('cpu' in label_lower or 'core' in label_lower or 'package' in label_lower) and \
   ('temp' in label_lower or unit.lower() == 'c' or unit.lower() == '°c'):
    temperatures[label_name] = value
```

To include additional sensors (e.g., motherboard VRM temps), modify this filter.

### Debugging Shared Memory

To see all available sensors:

```python
from pc_health_agent.collectors.cpu_hwinfo import HWiNFOReader

reader = HWiNFOReader()
if reader.open():
    all_sensors = reader.get_all_sensors()
    for name, value in all_sensors.items():
        print(f"{name}: {value}")
    reader.close()
```

---

## FAQ

**Q: Can I use HWiNFO and LibreHardwareMonitor together?**
A: Yes, both collectors can run simultaneously. The agent will use whichever is available.

**Q: Does this work with HWiNFO in portable mode?**
A: Yes, both installer and portable versions work the same.

**Q: Will this slow down my system?**
A: No, reading from shared memory is extremely fast (microseconds).

**Q: Can I use HWiNFO for GPU temperatures?**
A: Yes! Modify the sensor filter to include GPU-related keywords.

**Q: What if HWiNFO crashes?**
A: The agent gracefully handles this - the HWiNFO collector will return empty data, but other collectors continue working.

---

## Support

- **HWiNFO Official Site:** https://www.hwinfo.com/
- **HWiNFO Forum:** https://www.hwinfo.com/forum/
- **Shared Memory SDK:** https://www.hwinfo.com/sdk/

---

## Quick Start Summary

Follow these steps in order:

1. ✅ **Install HWiNFO64/32** from https://www.hwinfo.com/download/

2. ✅ **Launch HWiNFO** (HWiNFO64.exe or HWiNFO32.exe)

3. ✅ **Enable Shared Memory:**
   - Click Settings (⚙️) → Shared Memory Support
   - Check "Enable Shared Memory Support" → OK
   - Restart HWiNFO

4. ✅ **OPEN THE SENSORS WINDOW!** ⚠️ **CRITICAL!**
   - Click "Sensors" button in main window (or press `S`)
   - Keep this window OPEN (minimize if needed, but don't close!)

5. ✅ **Verify it's working (MUST RUN FROM POWERSHELL):**
   ```powershell
   cd pc-health-agent
   python test_hwinfo_quick.py
   ```
   Should show CPU temperatures if working correctly

6. ✅ **Initialize PC Health Agent:**
   ```bash
   pc-health init
   ```
   Should show: `HWiNFO Sensors: [OK] Available`

7. ✅ **Start monitoring:**
   ```bash
   pc-health start
   ```

**Remember:** The Sensors window must ALWAYS be open for HWiNFO integration to work!
