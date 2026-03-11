# PC Health Agent

[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)]()
[![Status](https://img.shields.io/badge/status-alpha-orange)]()

A cross-platform Python CLI tool for **local** PC health monitoring and diagnostics. All data stays on your machine — no cloud, no telemetry.

```
$ pc-health status

  ╭─────────────────── Machine Status ───────────────────╮
  │ OS: Windows 11 22631                                  │
  │ Architecture: AMD64                                   │
  │ Components: 6  |  Telemetry points: 4,820            │
  ╰───────────────────────────────────────────────────────╯

  ┏━━━━━━━━━━━━━━━┳━━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━━━━━━━┓
  ┃ Component     ┃ State   ┃ Confidence ┃ Last Updated┃
  ┡━━━━━━━━━━━━━━━╇━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━━━━━━┩
  │ cpu0          │ OK      │ HIGH       │ 30 sec ago  │
  │ memory0       │ OK      │ HIGH       │ 30 sec ago  │
  │ battery0      │ WARNING │ HIGH       │ 30 sec ago  │
  │ root          │ OK      │ MEDIUM     │ 30 sec ago  │
  └───────────────┴─────────┴────────────┴─────────────┘

  ⚠ 1 active alert: Battery charge below 20%
```

---

## Table of Contents

1. [Features](#features)
2. [Installation](#installation)
3. [Prerequisites](#prerequisites)
4. [Quick Start](#quick-start)
5. [Command Reference](#command-reference)
6. [Usage Examples](#usage-examples)
7. [Troubleshooting](#troubleshooting)
8. [Data Storage & Privacy](#data-storage--privacy)
9. [Limitations](#limitations)

---

## Features

- **Telemetry Collection** — CPU, memory, battery, disk I/O, SMART data, GPU metrics
- **Local Storage** — All data stored in SQLite on your machine
- **Health Inference** — Rule-based health scoring with anomaly detection
- **Diagnostic Q&A** — Ask plain-English questions about your system
- **Alerts** — Triggered when health thresholds are crossed
- **Export** — Save collected data to JSON or CSV for external analysis

---

## Installation

```bash
# Clone the repository
git clone https://github.com/emreo7/pc-health-agent.git
cd pc-health-agent

# Install
pip install -e .

# Verify
pc-health version
```

### Dependencies

Installed automatically:

| Package | Purpose |
|---------|---------|
| `psutil` | System metrics (CPU, memory, battery, disk) |
| `typer` | CLI framework |
| `rich` | Terminal output formatting |
| `numpy` | Statistical computations |
| `joblib` | Model persistence |

**Optional — anomaly detection (ML):**

```bash
pip install -e ".[ml]"   # installs scikit-learn
```

---

## Prerequisites

### Required

- **Python 3.11+**
- **pip**

### Optional (for enhanced features)

#### CPU Temperature on Windows

CPU temperature is not exposed through standard Windows APIs. Use **HWiNFO** to enable it:

1. Download and install [HWiNFO](https://www.hwinfo.com/download/)
2. Open HWiNFO → Settings → check **Shared Memory Support**
3. Keep HWiNFO running in the background

See [HWINFO_SETUP.md](HWINFO_SETUP.md) for detailed instructions.

#### CPU Temperature on Linux

```bash
sudo apt-get install lm-sensors
sudo sensors-detect
```

#### SMART Disk Health

**Linux/macOS:**
```bash
sudo apt-get install smartmontools   # Debian/Ubuntu
sudo dnf install smartmontools       # Fedora
brew install smartmontools           # macOS
```

**Windows:** Download from [smartmontools.org](https://www.smartmontools.org/wiki/Download)

> SMART access requires elevated permissions (sudo / Administrator).

#### NVIDIA GPU Monitoring

Requires `nvidia-smi`, which ships with NVIDIA drivers. Verify with:
```bash
nvidia-smi --version
```

---

## Quick Start

```bash
# 1. Initialize (run once)
pc-health init

# 2. Collect a sample to verify everything works
pc-health sample

# 3. Start continuous monitoring (Ctrl+C to stop)
pc-health start

# 4. Check health status
pc-health status

# 5. Ask a question
pc-health ask "Why is my fan so loud?"
```

---

## Command Reference

| Command | Description |
|---------|-------------|
| `pc-health init` | Initialize the agent — run this first |
| `pc-health sample` | Collect one telemetry snapshot |
| `pc-health start` | Start continuous monitoring |
| `pc-health status` | Show current health and active alerts |
| `pc-health health` | Detailed health analysis per component |
| `pc-health components` | List detected hardware and capabilities |
| `pc-health alerts` | List generated alerts |
| `pc-health ask "..."` | Ask a plain-English diagnostic question |
| `pc-health export` | Export telemetry to CSV or JSON |
| `pc-health train` | Train anomaly detection models |
| `pc-health version` | Show version |

All commands support `--debug` / `-d` for verbose logging.

---

### `pc-health init`

Initialize the agent. **Run this first.**

```bash
pc-health init
```

Creates app directories, initializes the database, detects hardware capabilities, and inventories components.

---

### `pc-health sample`

Collect a single telemetry snapshot and run health inference.

```bash
pc-health sample
```

Useful for testing collectors or triggering a one-off data point.

---

### `pc-health start`

Start continuous monitoring.

```bash
pc-health start [--interval SECONDS]
```

| Option | Default | Description |
|--------|---------|-------------|
| `--interval`, `-i` | `30` | Collection interval in seconds |

Collects telemetry, computes rolling features (5m, 1h windows), runs health inference, and generates alerts — on every tick.

---

### `pc-health status`

Show current machine status, latest health state per component, and active alerts.

```bash
pc-health status
```

---

### `pc-health health`

Show health analysis for all or specific components.

```bash
pc-health health [--last WINDOW] [--cpu|--memory|--disk|--battery] [--info|--analyze]
```

| Option | Default | Description |
|--------|---------|-------------|
| `--last`, `-l` | `24h` | Time window |
| `--cpu / --memory / --disk / --battery` | — | Filter to a specific component |
| `--info` | — | Show detailed raw metrics for the component |
| `--analyze` | — | Run comprehensive rule-based analysis |

**Time window formats:** `30s`, `5m`, `1h`, `24h`, `7d`, `30d`

**Examples:**
```bash
pc-health health                       # Overall health summary
pc-health health --cpu --info          # Detailed CPU metrics
pc-health health --cpu --analyze       # Full CPU rule analysis
pc-health health --memory --info       # Detailed memory metrics
pc-health health --last 7d             # Last 7 days
```

> See [RULES.md](RULES.md) for the full list of health rules and thresholds.

---

### `pc-health components`

Show detected hardware components and which capabilities are available.

```bash
pc-health components
```

---

### `pc-health alerts`

List health alerts.

```bash
pc-health alerts [--last WINDOW] [--all]
```

| Option | Default | Description |
|--------|---------|-------------|
| `--last`, `-l` | `7d` | Time window |
| `--all`, `-a` | — | Include acknowledged alerts |

---

### `pc-health ask`

Ask a plain-English question about your system's health.

```bash
pc-health ask "QUESTION" [--last WINDOW]
```

| Option | Default | Description |
|--------|---------|-------------|
| `--last`, `-l` | Auto | Time window (auto-selected from question context) |

**Supported topics:**

| Topic | Example |
|-------|---------|
| Fan noise | `"Why is my fan so loud?"` |
| Overheating | `"My laptop is overheating"` |
| Performance | `"Why is my computer slow?"` |
| Battery | `"Is my battery draining too fast?"` |
| Disk | `"Is my disk healthy?"` |
| General | `"Is everything OK?"` |

---

### `pc-health export`

Export collected telemetry to a file.

```bash
pc-health export [--format csv|json] [--last WINDOW] [--out PATH]
```

| Option | Default | Description |
|--------|---------|-------------|
| `--format`, `-f` | `csv` | Output format |
| `--last`, `-l` | `24h` | Time window |
| `--out`, `-o` | Auto-named | Output file path |

**JSON output** groups all metrics by timestamp snapshot:
```json
[
  {
    "timestamp": "2026-03-07T10:00:00+00:00",
    "metrics": {
      "cpu.cpu0.total_usage_pct": 12.3,
      "cpu.cpu0.package_temp_C": 52.0,
      "memory.memory0.usage_pct": 54.1
    }
  }
]
```

---

### `pc-health train`

Train anomaly detection models (requires `scikit-learn` and 200+ samples).

```bash
pc-health train
```

> Anomaly model training is not yet implemented. Rule-based health analysis is fully functional.

---

## Usage Examples

### Daily monitoring workflow

```bash
pc-health start &          # Run in background
pc-health status           # Check anytime
pc-health alerts           # Review alerts
pc-health ask "What's wrong with my computer?"
```

### One-time health check

```bash
pc-health init
pc-health sample
pc-health health
```

### Investigating fan noise

```bash
pc-health ask "Why is my fan making noise?" --last 30d
pc-health health --cpu --analyze --last 7d
pc-health export --format json --last 7d --out cpu_data.json
```

### Pre-travel battery check

```bash
pc-health ask "Is my battery healthy?" --last 30d
pc-health health --battery --info
```

---

## Troubleshooting

### "Machine not initialized"

```bash
pc-health init
```

### No temperature data on Windows

Install HWiNFO and enable Shared Memory Support — see [HWINFO_SETUP.md](HWINFO_SETUP.md).

### No SMART data

SMART requires elevated permissions. On Linux, run with `sudo` or add your user to the `disk` group. On Windows, run as Administrator.

### No collectors available

```bash
pc-health init   # re-run to re-detect hardware
```

### Reset the database

```bash
# WARNING: deletes all collected data
rm %APPDATA%\pc-health-agent\pc_health.db   # Windows
rm ~/.config/pc-health-agent/pc_health.db   # Linux
pc-health init
```

---

## Data Storage & Privacy

| OS | Data directory |
|----|----------------|
| Windows | `%APPDATA%\pc-health-agent\` |
| Linux | `~/.config/pc-health-agent/` |
| macOS | `~/Library/Application Support/pc-health-agent/` |

Override with the `PC_HEALTH_HOME` environment variable.

| File | Purpose |
|------|---------|
| `pc_health.db` | SQLite database — all telemetry, features, alerts |
| `models/` | Trained anomaly detection models |
| `logs/` | Debug logs (only when `--debug` is used) |

**Privacy:** 100% local. No data leaves your machine. No network calls. No telemetry.

---

## Limitations

| What | Why |
|------|-----|
| Fan RPM | Requires specific hardware/BIOS support |
| Display / touchpad / keyboard issues | No software sensors available |
| Audio problems | No standard metrics |
| AMD GPU monitoring | Only NVIDIA via `nvidia-smi` is supported |
| Anomaly model training | Not yet implemented — rule-based analysis is available |

---

## Contributing

Issues and pull requests are welcome. When reporting a bug, please include:

- Output of `pc-health components`
- Output of `pc-health status`
- Relevant logs from `pc-health <command> --debug`

---

## License

MIT — see [LICENSE](LICENSE).
