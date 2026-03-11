# Changelog

All notable changes to this project will be documented in this file.

---

## [0.1.0] - 2026-03-07

### Added

- **Collectors** — CPU (psutil + HWiNFO + LibreHardwareMonitor), memory, battery, disk I/O, SMART, NVIDIA GPU
- **Storage** — SQLite backend with tables for telemetry, features, inference, alerts, components, and machines
- **Health inference** — Rule-based scoring for CPU, memory, battery, and disk components
- **CPU analyzer** — Deep thermal, frequency, power, and utilization rule analysis (`pc-health health --cpu --analyze`)
- **Rolling features** — 5m and 1h rolling statistics computed each collection tick
- **Alert engine** — Generates alerts when components enter WARNING or CRITICAL states
- **Q&A system** — Intent classification and playbook-based responses to plain-English questions
- **CLI commands** — `init`, `sample`, `start`, `status`, `health`, `components`, `alerts`, `ask`, `export`, `train`, `version`
- **Export** — Telemetry export to JSON (timestamp-grouped snapshots) and CSV
- **Cross-platform** — Windows, Linux, macOS support

### Known Limitations

- Anomaly detection model training (`pc-health train`) is not yet implemented
- GPU monitoring is NVIDIA-only via `nvidia-smi`
- CPU temperature on Windows requires HWiNFO with Shared Memory enabled
