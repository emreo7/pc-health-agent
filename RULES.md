# Health Rules Reference

This document describes every rule used to evaluate component health. Rules come from two layers:

- **`cpu_analyzer.py`** — deep CPU-specific analysis (used by `pc-health health --cpu --analyze`)
- **`rules.py`** — general component rules (used by `pc-health health` for all components)

Health scores are penalized per violation. The worst severity across all violations determines the overall state: OK → INFO → WARNING → CRITICAL.

---

## CPU (`cpu_analyzer.py`)

### Thermal Rules

| ID | Name | Trigger | Severity | Penalty |
|----|------|---------|----------|---------|
| T1 | Gradual thermal degradation | Temperature increased ≥10°C from first half to second half of window | CRITICAL | -40 |
| T1 | Gradual thermal degradation | Temperature increased ≥7°C | WARNING | -20 |
| T1 | Gradual thermal degradation | Temperature increased ≥4°C | INFO | -5 |
| T2 | Excessive time in high-temperature zone | ≥25% of samples at or above 85°C | CRITICAL | -40 |
| T2 | Excessive time in high-temperature zone | ≥10% of samples at or above 85°C | WARNING | -20 |
| T3 | Cooling inefficiency during idle | Mean idle temperature (util <5%) ≥55°C | WARNING | -15 |
| T4 | Per-core thermal imbalance | Max core temp − min core temp ≥15°C | WARNING | -10 |
| T4 | Per-core thermal imbalance | Max core temp − min core temp ≥12°C | INFO | -5 |

**Notes:**
- T1 requires more than 50 samples to fire.
- T3 requires at least 3 idle samples to fire.
- T4 requires at least 2 cores with temperature data.
- Temperature source checked in order: `temp_cpu_package`, `temp_avg`, `temp_core_average`, `hwinfo_temp_avg`.

---

### Frequency & Performance Rules

| ID | Name | Trigger | Severity | Penalty |
|----|------|---------|----------|---------|
| F1 | Frequency throttling under load | Average frequency during high load (util ≥70%) is ≤60% of max spec freq | CRITICAL | -40 |
| F2 | Boost capability degradation | Max observed frequency over entire window is <90% of spec max | WARNING | -15 |
| F3 | Frequency stuck high at idle | Average idle frequency (util <5%) is ≥70% of max spec freq | INFO | -5 |

**Notes:**
- F1 and F3 require CPU max frequency stored in component metadata.
- F2 requires more than 50 frequency samples.

---

### Power Rules

| ID | Name | Trigger | Severity | Penalty |
|----|------|---------|----------|---------|
| P2 | Power throttling | Power during high-util periods is not ≥20% above overall average | CRITICAL | -40 |
| P3 | Voltage instability | Voltage coefficient of variation (stddev/mean) ≥5% | WARNING | -15 |

**Notes:**
- P2 requires a CPU power metric, utilization metric, and frequency metric, plus more than 10 high-util samples.
- P3 requires at least 10 voltage samples. Checks any metric with `voltage` or `vcore` in the name.
- P1 (power inefficiency) is defined but not yet implemented.

---

### Utilization Rules

| ID | Name | Trigger | Severity | Penalty |
|----|------|---------|----------|---------|
| U1 | No idle periods | CPU utilization >20% for ≥95% of all samples | WARNING | -15 |
| U2 | Single-core saturation | 1 core averaging ≥90% while at least 2× as many cores average ≤30% | WARNING | -10 |
| U2 | Single-core saturation | Multiple cores saturated with many underutilized cores | INFO | -5 |

---

### Cross-Metric Rules

| ID | Name | Trigger | Severity | Penalty |
|----|------|---------|----------|---------|
| X1 | Heat without work | ≥10% of samples have temp ≥70°C while util ≤20% | WARNING | -20 |
| X2 | Work without performance | High utilization (≥80%) paired with frequency ≤50% of max for ≥5% of time | CRITICAL | -40 |

**Notes:**
- X1 requires both a temperature metric and utilization metric.
- X2 requires CPU max frequency in component metadata.
- X3 (performance without efficiency) is defined but not yet implemented.

---

## General Components (`rules.py`)

These rules run for all components via `pc-health health`. They use aggregated feature values (mean, max, slope over the time window).

---

### CPU (general)

| Trigger | Severity |
|---------|----------|
| Sustained CPU usage ≥95% over 1h | CRITICAL |
| Sustained CPU usage ≥90% over 1h | WARNING |
| Sustained CPU usage ≥75% over 1h | INFO |

---

### Memory

| Trigger | Severity |
|---------|----------|
| Mean memory usage ≥95% | CRITICAL |
| Mean memory usage ≥85% | WARNING |
| Mean swap usage ≥50% | WARNING |

---

### Disk (usage)

| Trigger | Severity |
|---------|----------|
| Mean disk usage ≥99% | CRITICAL |
| Mean disk usage ≥95% | WARNING |
| Mean disk usage ≥85% | INFO |

---

### Disk (SMART)

| Trigger | Severity |
|---------|----------|
| Reallocated sectors >100 | CRITICAL |
| Reallocated sectors >0 | WARNING |
| Pending (unstable) sectors >10 | CRITICAL |
| Pending (unstable) sectors >0 | WARNING |
| NVMe percentage used ≥95% | CRITICAL |
| NVMe percentage used ≥80% | WARNING |

---

### Battery

| Trigger | Severity |
|---------|----------|
| Battery level ≤10% | CRITICAL |
| Battery level ≤20% | WARNING |
| Drain rate >2% per sample (slope) | WARNING |

---

### GPU

| Trigger | Severity |
|---------|----------|
| Max GPU temperature ≥95°C | CRITICAL |
| Max GPU temperature ≥85°C | WARNING |
| Mean GPU memory utilization ≥95% | WARNING |

---

## Health Score Calculation

For CPU deep analysis (`--analyze`), the score starts at 100 and each violation subtracts its penalty. The minimum score is 0.

For battery and disk (general health), penalties are applied by state:

| State | Penalty |
|-------|---------|
| OK | 0 |
| INFO | -5 |
| WARNING | -20 |
| CRITICAL | -50 |

Plus an additional −2 per distinct reason, and up to −20 from the anomaly score (0–1 scale).

For CPU, memory, and GPU in general health, no numeric score is computed — only the state label (OK/INFO/WARNING/CRITICAL) is reported.
