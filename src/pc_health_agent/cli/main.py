"""
Main CLI entry point for PC Health Agent.

This module defines all CLI commands using Typer.
"""

import sys
import signal
import json
import csv
from pathlib import Path
from typing import Optional
from datetime import datetime, timezone

import typer

from ..core.config import Config, get_app_dir, get_db_path, ensure_app_dirs, load_config
from ..core.logging import setup_logging, get_logger
from ..core.capabilities import detect_capabilities, get_machine_id, Capabilities
from ..core.scheduler import Scheduler
from ..storage.db import Database
from ..storage.schema import init_schema
from ..collectors import get_supported_collectors
from ..utils.timeparse import parse_window, format_duration, format_relative_time, now_utc, parse_iso
from ..utils.osinfo import get_os_info

# Try to import rich for better output
try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich import print as rprint
    RICH_AVAILABLE = True
    console = Console()
except ImportError:
    RICH_AVAILABLE = False
    console = None

app = typer.Typer(
    name="pc-health",
    help="PC Health Agent - Local system health monitoring and diagnostics.",
    add_completion=False,
)

logger = get_logger(__name__)


def print_info(msg: str) -> None:
    """Print info message."""
    if RICH_AVAILABLE:
        console.print(f"[green][OK][/green] {msg}")
    else:
        print(f"[OK] {msg}")


def print_warning(msg: str) -> None:
    """Print warning message."""
    if RICH_AVAILABLE:
        console.print(f"[yellow][WARNING][/yellow] {msg}")
    else:
        print(f"[WARNING] {msg}")


def print_error(msg: str) -> None:
    """Print error message."""
    if RICH_AVAILABLE:
        console.print(f"[red][ERROR][/red] {msg}")
    else:
        print(f"[ERROR] {msg}")


def get_db() -> Database:
    """Get database instance."""
    db_path = get_db_path()
    return Database(db_path)


@app.command()
def init(
    debug: bool = typer.Option(False, "--debug", "-d", help="Enable debug logging"),
) -> None:
    """
    Initialize PC Health Agent.
    
    Creates application directories, initializes the database,
    detects hardware capabilities, and performs initial inventory.
    """
    setup_logging(debug=debug)
    
    print_info("Initializing PC Health Agent...")
    
    # Create directories
    app_dir = ensure_app_dirs()
    print_info(f"Application directory: {app_dir}")
    
    # Initialize database
    db_path = get_db_path()
    init_schema(db_path)
    print_info(f"Database initialized: {db_path}")
    
    # Detect capabilities
    caps = detect_capabilities()
    print_info("Hardware capabilities detected:")
    
    cap_items = [
        ("Battery", caps.has_battery),
        ("CPU Temperature", caps.has_cpu_temps),
        ("CPU Frequency", caps.has_cpu_freq),
        ("Disk I/O", caps.has_disk_io),
        ("SMART (smartctl)", caps.has_smartctl),
        ("NVIDIA GPU (nvidia-smi)", caps.has_nvidia_smi),
        ("HWiNFO Sensors", caps.has_hwinfo),
    ]
    
    for name, available in cap_items:
        status = "[OK] Available" if available else "[X] Not available"
        if RICH_AVAILABLE:
            color = "green" if available else "dim"
            console.print(f"  [{color}]{name}: {status}[/{color}]")
        else:
            print(f"  {name}: {status}")
    
    # Register machine
    machine_id = get_machine_id()
    os_info = get_os_info()
    
    db = get_db()
    
    from .. import __version__
    
    db.upsert_machine(
        machine_id=machine_id,
        os=os_info.os_type,
        os_version=os_info.os_version,
        arch=os_info.arch,
        agent_version=__version__,
        capabilities_json=json.dumps({
            "has_battery": caps.has_battery,
            "has_smartctl": caps.has_smartctl,
            "has_nvidia_smi": caps.has_nvidia_smi,
            "has_hwinfo": caps.has_hwinfo,
            "has_cpu_temps": caps.has_cpu_temps,
            "has_cpu_freq": caps.has_cpu_freq,
            "has_disk_io": caps.has_disk_io,
        })
    )
    print_info(f"Machine registered: {os_info.hostname} ({machine_id[:8]}...)")
    
    # Run initial inventory
    collectors = get_supported_collectors(caps)
    print_info(f"Active collectors: {len(collectors)}")
    
    component_count = 0
    for collector in collectors:
        components = collector.safe_inventory(machine_id, caps)
        for comp in components:
            db.upsert_component(
                component_id=comp.component_id,
                machine_id=machine_id,
                type_=comp.type,
                name=comp.name,
                meta=comp.meta,
            )
            component_count += 1
    
    print_info(f"Components inventoried: {component_count}")
    print_info("Initialization complete!")
    print_info("")
    print_info("Next steps:")
    print_info("  1. Run 'pc-health sample' to collect a single data point")
    print_info("  2. Run 'pc-health start' to begin continuous monitoring")
    print_info("  3. Run 'pc-health status' to check current state")


@app.command()
def components(
    debug: bool = typer.Option(False, "--debug", "-d", help="Enable debug logging"),
) -> None:
    """
    Show detected hardware components and capabilities.
    """
    setup_logging(debug=debug)
    
    caps = detect_capabilities()
    machine_id = get_machine_id()
    
    db = get_db()
    comps = db.get_components(machine_id)
    
    if RICH_AVAILABLE:
        # Capabilities panel
        cap_lines = []
        cap_items = [
            ("Battery", caps.has_battery),
            ("CPU Temperature", caps.has_cpu_temps),
            ("CPU Frequency", caps.has_cpu_freq),
            ("Disk I/O", caps.has_disk_io),
            ("SMART (smartctl)", caps.has_smartctl),
            ("NVIDIA GPU", caps.has_nvidia_smi),
        ]
        for name, available in cap_items:
            icon = "[green][OK][/green]" if available else "[dim][X][/dim]"
            cap_lines.append(f"{icon} {name}")
        
        console.print(Panel("\n".join(cap_lines), title="Capabilities"))
        
        # Components table
        if comps:
            table = Table(title="Registered Components")
            table.add_column("Type", style="cyan")
            table.add_column("Name", style="white")
            table.add_column("ID", style="dim")
            
            for comp in comps:
                table.add_row(comp.type, comp.name, comp.component_id[:16] + "...")
            
            console.print(table)
        else:
            print_warning("No components registered. Run 'pc-health init' first.")
    else:
        print("=== Capabilities ===")
        cap_items = [
            ("Battery", caps.has_battery),
            ("CPU Temperature", caps.has_cpu_temps),
            ("CPU Frequency", caps.has_cpu_freq),
            ("Disk I/O", caps.has_disk_io),
            ("SMART", caps.has_smartctl),
            ("NVIDIA GPU", caps.has_nvidia_smi),
        ]
        for name, available in cap_items:
            status = "Yes" if available else "No"
            print(f"  {name}: {status}")
        
        print("\n=== Components ===")
        if comps:
            for comp in comps:
                print(f"  [{comp.type}] {comp.name}")
        else:
            print("  No components registered.")


@app.command()
def sample(
    debug: bool = typer.Option(False, "--debug", "-d", help="Enable debug logging"),
) -> None:
    """
    Collect a single telemetry sample.
    
    Runs all collectors once and stores the data.
    """
    setup_logging(debug=debug)
    
    caps = detect_capabilities()
    machine_id = get_machine_id()
    collectors = get_supported_collectors(caps)
    
    if not collectors:
        print_error("No collectors available. Run 'pc-health init' first.")
        raise typer.Exit(1)
    
    db = get_db()
    total_metrics = 0
    
    # Get component mapping
    components = db.get_components(machine_id)
    comp_map = {c.component_id: c for c in components}
    
    for collector in collectors:
        telemetry = collector.safe_collect(machine_id, caps)

        for point in telemetry:
            component_id = point.component_id

            # Ensure component exists
            if component_id not in comp_map:
                db.upsert_component(
                    component_id=component_id,
                    machine_id=machine_id,
                    type_=collector.component_type,
                    name=component_id.split("_")[-1] if "_" in component_id else component_id,
                )

            db.insert_telemetry(
                ts=point.ts,
                machine_id=machine_id,
                component_id=component_id,
                metric=point.metric,
                value=point.value,
                unit=point.unit,
            )
            total_metrics += 1

    print_info(f"Collected {total_metrics} metrics from {len(collectors)} collectors")

    # Run inference on collected data
    from ..inference.health import compute_all_health

    try:
        results = compute_all_health(
            db=db,
            machine_id=machine_id,
            window="1h",
        )

        ts = now_utc()
        for result in results:
            db.insert_inference(
                ts=ts,
                machine_id=machine_id,
                component_id=result.component_id,
                state=result.state,
                health_score=result.health_score,
                anomaly_score=result.anomaly_score,
                confidence=result.confidence,
                reasons=result.reasons,
            )
    except Exception as e:
        logger.debug(f"Inference error (this is normal for first sample): {e}")


@app.command()
def start(
    interval: int = typer.Option(30, "--interval", "-i", help="Sample interval in seconds"),
    debug: bool = typer.Option(False, "--debug", "-d", help="Enable debug logging"),
) -> None:
    """
    Start continuous monitoring.
    
    Runs collectors at the specified interval and performs
    feature computation and inference.
    """
    setup_logging(debug=debug)
    
    config = load_config()
    config.sample_interval = interval
    
    caps = detect_capabilities()
    machine_id = get_machine_id()
    db_path = get_db_path()
    
    # Verify initialization
    db = Database(db_path)
    machine = db.get_machine(machine_id)
    if machine is None:
        print_error("Machine not initialized. Run 'pc-health init' first.")
        raise typer.Exit(1)
    
    print_info(f"Starting PC Health Agent (interval: {interval}s)")
    print_info("Press Ctrl+C to stop")
    print_info("")

    scheduler = Scheduler(config, db, caps, machine_id)
    
    # Handle graceful shutdown
    def signal_handler(signum, frame):
        print_info("\nShutting down...")
        scheduler.stop()
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        scheduler.start()
    except KeyboardInterrupt:
        print_info("\nStopped by user")


@app.command()
def status(
    debug: bool = typer.Option(False, "--debug", "-d", help="Enable debug logging"),
) -> None:
    """
    Show current system status.
    
    Displays latest telemetry, inference results, and active alerts.
    """
    setup_logging(debug=debug)
    
    machine_id = get_machine_id()
    db = get_db()
    
    machine = db.get_machine(machine_id)
    if machine is None:
        print_error("Machine not initialized. Run 'pc-health init' first.")
        raise typer.Exit(1)
    
    # Get component count
    components = db.get_components(machine_id)
    
    # Get telemetry count
    total_telemetry = db.get_telemetry_count(machine_id)
    
    # Get latest inference (returns dict[component_id, InferenceRow])
    latest_inference = db.get_latest_inference_per_component(machine_id)
    
    # Get active alerts
    alerts = db.get_alerts(machine_id, acknowledged=False)[:10]  # Limit to 10
    
    if RICH_AVAILABLE:
        # Machine info
        console.print(Panel(
            f"OS: {machine.os} {machine.os_version}\n"
            f"Architecture: {machine.arch}\n"
            f"Components: {len(components)}\n"
            f"Total telemetry points: {total_telemetry}",
            title="Machine Status",
        ))
        
        # Inference summary
        if latest_inference:
            table = Table(title="Latest Health Status")
            table.add_column("Component", style="cyan")
            table.add_column("State", justify="center")
            table.add_column("Confidence")
            table.add_column("Last Updated")
            
            state_colors = {
                "OK": "green",
                "INFO": "blue",
                "WARNING": "yellow",
                "CRITICAL": "red",
            }
            
            for comp_id, inf in latest_inference.items():
                color = state_colors.get(inf.state, "white")
                state_display = f"[{color}]{inf.state}[/{color}]"
                
                # Get component name
                comp = next((c for c in components if c.component_id == comp_id), None)
                comp_name = comp.name if comp else comp_id[:16]
                
                time_ago = format_relative_time(inf.ts if isinstance(inf.ts, datetime) else parse_iso(str(inf.ts)))
                
                table.add_row(comp_name, state_display, inf.confidence or "N/A", time_ago)
            
            console.print(table)
        else:
            print_warning("No inference data yet. Run 'pc-health sample' or 'pc-health start'.")
        
        # Active alerts
        if alerts:
            console.print(f"\n[yellow][WARNING] {len(alerts)} active alert(s)[/yellow]")
            for alert in alerts[:5]:
                console.print(f"  - [{alert.severity}] {alert.title}")
    else:
        print(f"=== Machine Status ===")
        print(f"  OS: {machine.os} {machine.os_version}")
        print(f"  Components: {len(components)}")
        print(f"  Telemetry points: {total_telemetry}")
        
        if latest_inference:
            print(f"\n=== Health Status ===")
            for comp_id, inf in latest_inference.items():
                comp = next((c for c in components if c.component_id == comp_id), None)
                comp_name = comp.name if comp else comp_id[:16]
                print(f"  {comp_name}: {inf.state} ({inf.confidence or 'N/A'})")
        
        if alerts:
            print(f"\n=== Active Alerts ({len(alerts)}) ===")
            for alert in alerts[:5]:
                print(f"  [{alert.severity}] {alert.title}")


def _show_component_details(
    db: Database,
    machine_id: str,
    time_window: str,
    show_cpu: bool,
    show_memory: bool,
    show_disk: bool,
    show_battery: bool
) -> None:
    """Display detailed metrics for specific components."""
    from ..utils.timeparse import parse_window
    from datetime import datetime, timezone

    window_seconds = parse_window(time_window)
    after_time = datetime.now(timezone.utc).timestamp() - window_seconds
    after_dt = datetime.fromtimestamp(after_time, timezone.utc)

    components = db.get_components(machine_id)

    # Filter components by type
    target_types = []
    if show_cpu:
        target_types.append("cpu")
    if show_memory:
        target_types.append("memory")
    if show_disk:
        target_types.append("disk")
    if show_battery:
        target_types.append("battery")

    for comp in components:
        if comp.type not in target_types:
            continue

        # Skip obsolete cpu_temp_lhm component (legacy, replaced by cpu0)
        if comp.name == "cpu_temp_lhm":
            continue

        # Get telemetry for this component
        telemetry = db.get_telemetry(
            machine_id=machine_id,
            component_id=comp.component_id,
            start_time=after_dt,
        )

        if not telemetry:
            print_warning(f"No telemetry data for {comp.name} in last {time_window}")
            continue

        # Group metrics by name (store both values and unit)
        metrics_data = {}
        metrics_units = {}
        for t in telemetry:
            if t.metric not in metrics_data:
                metrics_data[t.metric] = []
                metrics_units[t.metric] = t.unit
            metrics_data[t.metric].append(t.value)

        # Display based on component type
        if comp.type == "cpu":
            _display_cpu_metrics(comp, metrics_data, metrics_units, time_window)
        elif comp.type == "memory":
            _display_memory_metrics(comp, metrics_data, time_window)
        elif comp.type == "disk":
            _display_disk_metrics(comp, metrics_data, time_window)
        elif comp.type == "battery":
            _display_battery_metrics(comp, metrics_data, time_window)


def _display_cpu_metrics(comp, metrics_data: dict, metrics_units: dict, time_window: str) -> None:
    """Display detailed CPU metrics."""
    if RICH_AVAILABLE:
        console.print(f"\n[cyan bold]CPU: {comp.name}[/cyan bold]")
        console.print(f"[dim]Time window: {time_window}[/dim]\n")

        # Thermal Health Metrics - include all metrics with unit="C" or containing 'temp'
        # Exclude metrics that are all zeros (like critical_temperature readings that aren't reported)
        temp_metrics = {k: v for k, v in metrics_data.items()
                       if ('temp' in k.lower() or metrics_units.get(k) == 'C')
                       and not (all(val == 0 for val in v) and 'critical' in k.lower())}
        if temp_metrics:
            console.print("[yellow]Thermal Health:[/yellow]")

            # First, show aggregate metrics (single current value only)
            aggregate_metrics = ['temp_min', 'temp_max', 'temp_avg', 'temp_core_max', 'temp_core_average', 'temp_cpu_package',
                               'hwinfo_temp_min', 'hwinfo_temp_max', 'hwinfo_temp_avg']
            for metric_name in aggregate_metrics:
                if metric_name in temp_metrics:
                    values = temp_metrics[metric_name]
                    if values:
                        console.print(f"  {metric_name}: {values[-1]:.1f}°C")

            # Then, show per-core metrics sorted by core number
            # Exclude distance_to_tjmax metrics (thermal headroom - less critical for health display)
            import re
            core_metrics = {}
            for metric, values in temp_metrics.items():
                if metric not in aggregate_metrics and 'distance_to_tjmax' not in metric.lower():
                    # Extract core number
                    match = re.search(r'core[_#](\d+)', metric.lower())
                    if match:
                        core_num = int(match.group(1))
                        if core_num not in core_metrics:
                            core_metrics[core_num] = []
                        core_metrics[core_num].append((metric, values))

            # Display cores in sorted order
            for core_num in sorted(core_metrics.keys()):
                console.print(f"\n  [cyan]CPU Core #{core_num}:[/cyan]")
                for metric, values in sorted(core_metrics[core_num], key=lambda x: x[0]):
                    if values:
                        console.print(f"    {metric}:")
                        console.print(f"      Current: {values[-1]:.1f}°C")
                        console.print(f"      Min: {min(values):.1f}°C")
                        console.print(f"      Max: {max(values):.1f}°C")
                        console.print(f"      Avg: {sum(values)/len(values):.1f}°C")

        # Power & Electrical Health
        power_metrics = {k: v for k, v in metrics_data.items() if any(x in k.lower() for x in ['power', 'voltage', 'vcore'])}
        if power_metrics:
            console.print("\n[yellow]Power & Electrical:[/yellow]")
            for metric, values in power_metrics.items():
                if values:
                    unit = "V" if "voltage" in metric.lower() else "W"
                    console.print(f"  {metric}:")
                    console.print(f"    Current: {values[-1]:.2f} {unit}")
                    console.print(f"    Min: {min(values):.2f} {unit}")
                    console.print(f"    Max: {max(values):.2f} {unit}")
                    console.print(f"    Avg: {sum(values)/len(values):.2f} {unit}")

        # Frequency & Performance
        freq_metrics = {k: v for k, v in metrics_data.items() if 'freq' in k.lower() or 'clock' in k.lower()}
        if freq_metrics:
            console.print("\n[yellow]Frequency & Performance:[/yellow]")
            for metric, values in freq_metrics.items():
                if values:
                    console.print(f"  {metric}:")
                    console.print(f"    Current: {values[-1]:.0f} MHz")
                    console.print(f"    Min: {min(values):.0f} MHz")
                    console.print(f"    Max: {max(values):.0f} MHz")
                    console.print(f"    Avg: {sum(values)/len(values):.0f} MHz")

        # Utilization
        util_metrics = {k: v for k, v in metrics_data.items() if 'util' in k.lower() or 'usage' in k.lower() or 'percent' in k.lower()}
        if util_metrics:
            console.print("\n[yellow]Utilization:[/yellow]")

            # Separate aggregate metrics from per-core metrics
            import re
            aggregate_util = []
            core_util = {}

            for metric, values in util_metrics.items():
                if values and 'freq' not in metric.lower() and 'temp' not in metric.lower():
                    # Check if it's a per-core metric
                    match = re.search(r'core[_#]?(\d+)', metric.lower())
                    if match:
                        core_num = int(match.group(1))
                        if core_num not in core_util:
                            core_util[core_num] = []
                        core_util[core_num].append((metric, values))
                    else:
                        # Aggregate metric
                        aggregate_util.append((metric, values))

            # Display aggregate metrics first
            for metric, values in sorted(aggregate_util, key=lambda x: x[0]):
                console.print(f"  {metric}:")
                console.print(f"    Current: {values[-1]:.1f}%")
                console.print(f"    Min: {min(values):.1f}%")
                console.print(f"    Max: {max(values):.1f}%")
                console.print(f"    Avg: {sum(values)/len(values):.1f}%")

            # Display per-core metrics in sorted order (simplified format - no metric name)
            for core_num in sorted(core_util.keys()):
                console.print(f"\n  [cyan]CPU Core #{core_num}:[/cyan]")
                # Assume there's only one metric per core (cpu_percent_core_N)
                # Just show the values directly without the metric name
                for metric, values in sorted(core_util[core_num], key=lambda x: x[0]):
                    console.print(f"    Current: {values[-1]:.1f}%")
                    console.print(f"    Min: {min(values):.1f}%")
                    console.print(f"    Max: {max(values):.1f}%")
                    console.print(f"    Avg: {sum(values)/len(values):.1f}%")

        # All other metrics (exclude critical_temperature metrics that are all zeros)
        other_metrics = {k: v for k, v in metrics_data.items()
                        if k not in temp_metrics and k not in power_metrics
                        and k not in freq_metrics and k not in util_metrics
                        and not (all(val == 0 for val in v) and 'critical_temperature' in k.lower())}
        if other_metrics:
            console.print("\n[yellow]Other Metrics:[/yellow]")
            for metric, values in other_metrics.items():
                if values:
                    console.print(f"  {metric}: {values[-1]:.2f}")
    else:
        print(f"\n=== CPU: {comp.name} (last {time_window}) ===")
        for metric, values in metrics_data.items():
            if values:
                print(f"  {metric}:")
                print(f"    Current: {values[-1]:.2f}")
                print(f"    Min: {min(values):.2f}")
                print(f"    Max: {max(values):.2f}")
                print(f"    Avg: {sum(values)/len(values):.2f}")


def _display_memory_metrics(comp, metrics_data: dict, time_window: str) -> None:
    """Display detailed memory metrics."""
    if RICH_AVAILABLE:
        console.print(f"\n[cyan bold]Memory: {comp.name}[/cyan bold]")
        console.print(f"[dim]Time window: {time_window}[/dim]\n")

        # Memory Usage
        console.print("[yellow]Memory Usage:[/yellow]")
        for metric, values in metrics_data.items():
            if values:
                if 'percent' in metric.lower():
                    console.print(f"  {metric}:")
                    console.print(f"    Current: {values[-1]:.1f}%")
                    console.print(f"    Min: {min(values):.1f}%")
                    console.print(f"    Max: {max(values):.1f}%")
                    console.print(f"    Avg: {sum(values)/len(values):.1f}%")
                elif 'bytes' in metric.lower() or 'used' in metric.lower() or 'available' in metric.lower():
                    # Convert to GB
                    console.print(f"  {metric}:")
                    console.print(f"    Current: {values[-1]/1024**3:.2f} GB")
                    console.print(f"    Min: {min(values)/1024**3:.2f} GB")
                    console.print(f"    Max: {max(values)/1024**3:.2f} GB")
                    console.print(f"    Avg: {sum(values)/len(values)/1024**3:.2f} GB")
                else:
                    console.print(f"  {metric}: {values[-1]:.2f}")
    else:
        print(f"\n=== Memory: {comp.name} (last {time_window}) ===")
        for metric, values in metrics_data.items():
            if values:
                print(f"  {metric}:")
                print(f"    Current: {values[-1]:.2f}")
                print(f"    Min: {min(values):.2f}")
                print(f"    Max: {max(values):.2f}")


def _display_disk_metrics(comp, metrics_data: dict, time_window: str) -> None:
    """Display detailed disk metrics."""
    if RICH_AVAILABLE:
        console.print(f"\n[cyan bold]Disk: {comp.name}[/cyan bold]")
        console.print(f"[dim]Time window: {time_window}[/dim]\n")

        # SMART Health (if available)
        smart_metrics = {k: v for k, v in metrics_data.items() if any(x in k.lower() for x in ['reallocated', 'pending', 'percentage_used', 'power_on_hours', 'media'])}
        if smart_metrics:
            console.print("[yellow]SMART Health:[/yellow]")
            for metric, values in smart_metrics.items():
                if values:
                    if 'hours' in metric.lower():
                        console.print(f"  {metric}: {values[-1]:.0f} hours ({values[-1]/24/365:.1f} years)")
                    elif 'percent' in metric.lower():
                        console.print(f"  {metric}: {values[-1]:.1f}%")
                    else:
                        console.print(f"  {metric}: {values[-1]:.0f}")

        # Disk I/O Performance
        io_metrics = {k: v for k, v in metrics_data.items() if any(x in k.lower() for x in ['read', 'write', 'io'])}
        if io_metrics:
            console.print("\n[yellow]I/O Performance:[/yellow]")
            for metric, values in io_metrics.items():
                if values:
                    if 'bytes' in metric.lower():
                        console.print(f"  {metric}:")
                        console.print(f"    Current: {values[-1]/1024**2:.2f} MB/s")
                        console.print(f"    Min: {min(values)/1024**2:.2f} MB/s")
                        console.print(f"    Max: {max(values)/1024**2:.2f} MB/s")
                        console.print(f"    Avg: {sum(values)/len(values)/1024**2:.2f} MB/s")
                    else:
                        console.print(f"  {metric}: {values[-1]:.2f}")

        # Space Usage
        space_metrics = {k: v for k, v in metrics_data.items() if any(x in k.lower() for x in ['total', 'used', 'free', 'percent'])}
        if space_metrics:
            console.print("\n[yellow]Space Usage:[/yellow]")
            for metric, values in space_metrics.items():
                if values and metric not in smart_metrics:
                    if 'percent' in metric.lower():
                        console.print(f"  {metric}: {values[-1]:.1f}%")
                    elif 'bytes' in metric.lower():
                        console.print(f"  {metric}: {values[-1]/1024**3:.2f} GB")
                    else:
                        console.print(f"  {metric}: {values[-1]:.2f}")
    else:
        print(f"\n=== Disk: {comp.name} (last {time_window}) ===")
        for metric, values in metrics_data.items():
            if values:
                print(f"  {metric}: Current={values[-1]:.2f}, Min={min(values):.2f}, Max={max(values):.2f}")


def _display_battery_metrics(comp, metrics_data: dict, time_window: str) -> None:
    """Display detailed battery metrics."""
    if RICH_AVAILABLE:
        console.print(f"\n[cyan bold]Battery: {comp.name}[/cyan bold]")
        console.print(f"[dim]Time window: {time_window}[/dim]\n")

        console.print("[yellow]Battery Status:[/yellow]")
        for metric, values in metrics_data.items():
            if values:
                if 'percent' in metric.lower():
                    console.print(f"  {metric}:")
                    console.print(f"    Current: {values[-1]:.1f}%")
                    console.print(f"    Min: {min(values):.1f}%")
                    console.print(f"    Max: {max(values):.1f}%")
                    console.print(f"    Avg: {sum(values)/len(values):.1f}%")
                elif 'time' in metric.lower() or 'secsleft' in metric.lower():
                    console.print(f"  {metric}:")
                    if values[-1] > 0:
                        hours = values[-1] / 3600
                        console.print(f"    Current: {hours:.1f} hours")
                    else:
                        console.print(f"    Current: N/A (charging or fully charged)")
                elif 'power' in metric.lower():
                    console.print(f"  {metric}: {values[-1]:.2f} W")
                else:
                    console.print(f"  {metric}: {values[-1]:.2f}")
    else:
        print(f"\n=== Battery: {comp.name} (last {time_window}) ===")
        for metric, values in metrics_data.items():
            if values:
                print(f"  {metric}: Current={values[-1]:.2f}, Min={min(values):.2f}, Max={max(values):.2f}")


def _run_cpu_analysis(db: Database, machine_id: str, window: str) -> None:
    """
    Run comprehensive CPU health analysis and display results.

    Args:
        db: Database instance
        machine_id: Machine ID
        window: Time window for analysis (e.g., "24h", "7d")
    """
    from ..inference.cpu_analyzer import CPUAnalyzer

    # Get CPU components
    components = db.get_components(machine_id)
    cpu_components = [c for c in components if c.type == "cpu"]

    if not cpu_components:
        print_error("No CPU components found. Run 'pc-health init' first.")
        return

    # Analyze each CPU component (usually just one)
    for cpu_comp in cpu_components:
        analyzer = CPUAnalyzer(db, machine_id, cpu_comp.component_id)
        result = analyzer.analyze(window=window)

        # Display results
        if RICH_AVAILABLE:
            # Header
            console.print(f"\n[cyan bold]CPU Health Analysis: {cpu_comp.name}[/cyan bold]")
            console.print(f"[dim]Time window: {window}[/dim]\n")

            # Health Score
            score_color = "green" if result.health_score >= 80 else "yellow" if result.health_score >= 60 else "red"
            console.print(f"[{score_color} bold]Health Score: {result.health_score:.1f}/100[/{score_color} bold]\n")

            # Overall State
            state = result.worst_severity
            state_colors = {
                "OK": "green",
                "INFO": "blue",
                "WARNING": "yellow",
                "CRITICAL": "red",
            }
            state_color = state_colors.get(state, "white")
            console.print(f"Overall State: [{state_color} bold]{state}[/{state_color} bold]\n")

            # Violations by category
            if result.violations:
                console.print("[yellow bold]Rule Violations:[/yellow bold]\n")

                # Group violations by category
                thermal_violations = [v for v in result.violations if v.rule_id.startswith('T')]
                frequency_violations = [v for v in result.violations if v.rule_id.startswith('F')]
                power_violations = [v for v in result.violations if v.rule_id.startswith('P')]
                utilization_violations = [v for v in result.violations if v.rule_id.startswith('U')]
                cross_metric_violations = [v for v in result.violations if v.rule_id.startswith('X')]

                def display_violations(category_name: str, violations: list):
                    if violations:
                        console.print(f"[cyan]{category_name}:[/cyan]")
                        for v in violations:
                            sev_color = state_colors.get(v.severity, "white")
                            console.print(f"  [{sev_color}]●[/{sev_color}] [{v.rule_id}] {v.rule_name}")
                            console.print(f"    [{sev_color}]{v.severity}[/{sev_color}]: {v.message}")
                            if v.details:
                                details_str = ", ".join([f"{k}={v:.2f}" if isinstance(v, float) else f"{k}={v}"
                                                        for k, v in v.details.items()])
                                console.print(f"    [dim]{details_str}[/dim]")
                            console.print()

                display_violations("🌡️  Thermal Health", thermal_violations)
                display_violations("⚡ Frequency & Performance", frequency_violations)
                display_violations("🔋 Power & Electrical", power_violations)
                display_violations("📊 Utilization Patterns", utilization_violations)
                display_violations("🔗 Cross-Metric Analysis", cross_metric_violations)
            else:
                console.print("[green]✓ No rule violations detected - CPU is operating normally[/green]\n")

            # Metrics Summary (optional - show key metrics)
            if result.metrics_summary:
                console.print("\n[yellow bold]Key Metrics Summary:[/yellow bold]")

                # Temperature
                temp_metrics = {k: v for k, v in result.metrics_summary.items()
                              if 'temp' in k.lower() and 'package' in k.lower() or 'avg' in k.lower()}
                if temp_metrics:
                    console.print("\n[cyan]Temperature:[/cyan]")
                    for metric, stats in list(temp_metrics.items())[:3]:  # Show max 3
                        if stats and stats['mean']:
                            console.print(f"  {metric}: {stats['mean']:.1f}°C (range: {stats['min']:.1f}-{stats['max']:.1f}°C)")

                # Utilization
                util_metric = result.metrics_summary.get('cpu_percent_total')
                if util_metric and util_metric['mean']:
                    console.print("\n[cyan]Utilization:[/cyan]")
                    console.print(f"  CPU: {util_metric['mean']:.1f}% (range: {util_metric['min']:.1f}-{util_metric['max']:.1f}%)")

                # Frequency
                freq_metric = result.metrics_summary.get('cpu_freq_current_mhz')
                if freq_metric and freq_metric['mean']:
                    console.print("\n[cyan]Frequency:[/cyan]")
                    console.print(f"  Current: {freq_metric['mean']:.0f} MHz (range: {freq_metric['min']:.0f}-{freq_metric['max']:.0f} MHz)")
        else:
            # Plain text output
            print(f"\n=== CPU Health Analysis: {cpu_comp.name} ===")
            print(f"Time window: {window}")
            print(f"\nHealth Score: {result.health_score:.1f}/100")
            print(f"Overall State: {result.worst_severity}")

            if result.violations:
                print("\nRule Violations:")
                for v in result.violations:
                    print(f"\n  [{v.rule_id}] {v.rule_name}")
                    print(f"  {v.severity}: {v.message}")
            else:
                print("\nNo rule violations detected - CPU is operating normally")


def _run_component_health_analysis(
    db: Database,
    machine_id: str,
    window: str,
    component_types: set[str],
) -> None:
    """
    Run rule-based health analysis for the selected component types (non-CPU or mixed).
    """
    from ..inference.health import compute_health

    components = db.get_components(machine_id)
    selected_components = [c for c in components if c.type in component_types]

    if not selected_components:
        print_warning("No matching components found. Run 'pc-health init' first.")
        return

    results = []
    for comp in selected_components:
        try:
            results.append(compute_health(
                db=db,
                machine_id=machine_id,
                component_id=comp.component_id,
                component_type=comp.type,
                anomaly_detector=None,
                window=window,
            ))
        except Exception:
            results.append(None)

    if RICH_AVAILABLE:
        table = Table(title=f"Health Analysis (last {window})")
        table.add_column("Component", style="cyan")
        table.add_column("Type", style="dim")
        table.add_column("State", justify="center")
        table.add_column("Health Score")
        table.add_column("Anomaly Score")

        state_colors = {
            "OK": "green",
            "INFO": "blue",
            "WARNING": "yellow",
            "CRITICAL": "red",
        }

        for comp, result in zip(selected_components, results):
            if result is None:
                table.add_row(comp.name, comp.type, "[dim]N/A[/dim]", "-", "-")
                continue
            color = state_colors.get(result.state, "white")
            state_display = f"[{color}]{result.state}[/{color}]"
            health_score = f"{result.health_score:.0f}" if result.health_score is not None else "-"
            anomaly_score = f"{result.anomaly_score:.2f}" if result.anomaly_score is not None else "-"
            table.add_row(comp.name, comp.type, state_display, health_score, anomaly_score)

        console.print(table)

        for comp, result in zip(selected_components, results):
            if result is None or result.state == "OK":
                continue
            if result.reasons:
                console.print(f"\n[yellow]{comp.name}:[/yellow]")
                for reason in result.reasons:
                    console.print(f"  ƒ?› {reason}")
    else:
        print(f"=== Health Analysis (last {window}) ===")
        for comp, result in zip(selected_components, results):
            name = comp.name
            if result is None:
                print(f"\n{name}: N/A")
                continue
            print(f"\n{name}: {result.state}")
            if result.health_score is not None:
                print(f"  Health Score: {result.health_score:.0f}")
            if result.reasons:
                for reason in result.reasons:
                    print(f"  - {reason}")


@app.command()
def health(
    last: str = typer.Option("24h", "--last", "-l", help="Time window to analyze (e.g., 1h, 7d)"),
    cpu: bool = typer.Option(False, "--cpu", help="Select CPU component"),
    memory: bool = typer.Option(False, "--memory", help="Select memory component"),
    disk: bool = typer.Option(False, "--disk", help="Select disk component"),
    battery: bool = typer.Option(False, "--battery", help="Select battery component"),
    info: bool = typer.Option(False, "--info", help="Show detailed component metrics"),
    analyze: bool = typer.Option(False, "--analyze", help="Run comprehensive rule-based health analysis"),
    debug: bool = typer.Option(False, "--debug", "-d", help="Enable debug logging"),
) -> None:
    """
    Show health analysis and component information.

    Examples:
      pc-health health                        # Show overall health status
      pc-health health --cpu --info           # Show detailed CPU metrics
      pc-health health --cpu --analyze        # Run comprehensive CPU analysis
      pc-health health --memory --info        # Show detailed memory metrics
      pc-health health --disk --info          # Show detailed disk metrics
    """
    setup_logging(debug=debug)

    machine_id = get_machine_id()
    db = get_db()

    machine = db.get_machine(machine_id)
    if machine is None:
        print_error("Machine not initialized. Run 'pc-health init' first.")
        raise typer.Exit(1)

    def _selected_types() -> set[str]:
        selected = set()
        if cpu:
            selected.add("cpu")
        if memory:
            selected.add("memory")
        if disk:
            selected.add("disk")
        if battery:
            selected.add("battery")
        return selected

    selected_types = _selected_types()

    # Check if user requested CPU analysis
    if analyze and cpu and selected_types == {"cpu"}:
        _run_cpu_analysis(db, machine_id, last)
        return

    # Generic component analysis for non-CPU types (or mixed types)
    if analyze and selected_types:
        _run_component_health_analysis(db, machine_id, last, selected_types)
        return

    # Check if user requested component-specific info view
    component_specific = bool(selected_types)

    if component_specific and info:
        # Show detailed component metrics
        _show_component_details(db, machine_id, last, cpu, memory, disk, battery)
        return

    # If component flag is used without --info or --analyze, show error
    if component_specific and not info and not analyze:
        print_error("Please specify --info or --analyze with component flag")
        print_info("Examples:")
        print_info("  pc-health health --cpu --info      # Show detailed metrics")
        print_info("  pc-health health --cpu --analyze   # Run comprehensive analysis")
        raise typer.Exit(1)

    # Get latest inference
    latest_inference = db.get_latest_inference_per_component(machine_id)
    components = db.get_components(machine_id)

    if not latest_inference:
        print_warning("No health data available. Run 'pc-health sample' first.")
        return
    
    # Display results
    if RICH_AVAILABLE:
        table = Table(title=f"Health Analysis (last {last})")
        table.add_column("Component", style="cyan")
        table.add_column("Type", style="dim")
        table.add_column("State", justify="center")
        table.add_column("Health Score")
        table.add_column("Anomaly Score")
        
        state_colors = {
            "OK": "green",
            "INFO": "blue",
            "WARNING": "yellow",
            "CRITICAL": "red",
        }
        
        for comp_id, inf in latest_inference.items():
            color = state_colors.get(inf.state, "white")
            state_display = f"[{color}]{inf.state}[/{color}]"
            
            comp = next((c for c in components if c.component_id == comp_id), None)
            comp_name = comp.name if comp else comp_id[:16]
            comp_type = comp.type if comp else "unknown"
            
            health_score = f"{inf.health_score:.0f}" if inf.health_score is not None else "-"
            anomaly_score = f"{inf.anomaly_score:.2f}" if inf.anomaly_score is not None else "-"
            
            table.add_row(comp_name, comp_type, state_display, health_score, anomaly_score)
        
        console.print(table)
        
        # Show reasons for non-OK states
        for comp_id, inf in latest_inference.items():
            if inf.state != "OK" and inf.reasons:
                comp = next((c for c in components if c.component_id == comp_id), None)
                comp_name = comp.name if comp else comp_id[:16]
                console.print(f"\n[yellow]{comp_name}:[/yellow]")
                for reason in inf.reasons:
                    console.print(f"  • {reason}")
    else:
        print(f"=== Health Analysis (last {last}) ===")
        for comp_id, inf in latest_inference.items():
            comp = next((c for c in components if c.component_id == comp_id), None)
            comp_name = comp.name if comp else comp_id[:16]
            print(f"\n{comp_name}: {inf.state}")
            if inf.health_score is not None:
                print(f"  Health Score: {inf.health_score:.0f}")
            if inf.reasons:
                for reason in inf.reasons:
                    print(f"  - {reason}")


@app.command()
def alerts(
    last: str = typer.Option("7d", "--last", "-l", help="Time window (e.g., 1h, 7d)"),
    all_alerts: bool = typer.Option(False, "--all", "-a", help="Include acknowledged alerts"),
    debug: bool = typer.Option(False, "--debug", "-d", help="Enable debug logging"),
) -> None:
    """
    List alerts.
    """
    setup_logging(debug=debug)
    
    machine_id = get_machine_id()
    db = get_db()
    
    window_seconds = parse_window(last)
    after_time = datetime.now(timezone.utc).timestamp() - window_seconds
    after_dt = datetime.fromtimestamp(after_time, timezone.utc)
    
    alert_list = db.get_alerts(
        machine_id,
        start_time=after_dt,
        acknowledged=None if all_alerts else False,
    )
    
    if not alert_list:
        print_info(f"No alerts in the last {last}")
        return
    
    if RICH_AVAILABLE:
        table = Table(title=f"Alerts (last {last})")
        table.add_column("Time", style="dim")
        table.add_column("Severity", justify="center")
        table.add_column("Title")
        table.add_column("Ack", justify="center")
        
        severity_colors = {
            "INFO": "blue",
            "WARNING": "yellow",
            "CRITICAL": "red",
        }
        
        for alert in alert_list:
            color = severity_colors.get(alert.severity, "white")
            sev_display = f"[{color}]{alert.severity}[/{color}]"
            ack = "[OK]" if alert.acknowledged else ""
            time_str = format_relative_time(alert.ts if isinstance(alert.ts, datetime) else parse_iso(str(alert.ts)))
            table.add_row(time_str, sev_display, alert.title, ack)
        
        console.print(table)
    else:
        print(f"=== Alerts (last {last}) ===")
        for alert in alert_list:
            ack = " [ACK]" if alert.acknowledged else ""
            time_str = format_relative_time(alert.ts if isinstance(alert.ts, datetime) else parse_iso(str(alert.ts)))
            print(f"  [{alert.severity}] {time_str}: {alert.title}{ack}")


@app.command()
def ask(
    question: str = typer.Argument(..., help="Your question about system health"),
    last: Optional[str] = typer.Option(None, "--last", "-l", help="Time window to analyze"),
    debug: bool = typer.Option(False, "--debug", "-d", help="Enable debug logging"),
) -> None:
    """
    Ask a question about your system's health.
    
    Examples:
      pc-health ask "Why is my fan so loud?"
      pc-health ask "Is my battery draining too fast?"
      pc-health ask "What's wrong with my computer?"
    """
    setup_logging(debug=debug)
    
    from ..qa.intents import classify_intent, get_default_window
    from ..qa.playbooks import run_playbook
    from ..qa.respond import generate_response
    
    # Classify intent
    intent_match = classify_intent(question)
    
    # Determine time window
    if last is None:
        window = get_default_window(intent_match.intent)
    else:
        window = last
    
    caps = detect_capabilities()
    machine_id = get_machine_id()
    db = get_db()
    
    machine = db.get_machine(machine_id)
    if machine is None:
        print_error("Machine not initialized. Run 'pc-health init' first.")
        raise typer.Exit(1)
    
    # Run the appropriate playbook
    analysis = run_playbook(
        intent_match.intent,
        db,
        None,  # conn not used - db manages its own connections
        machine_id,
        caps,
        window,
    )
    
    # Generate response
    response = generate_response(
        question=question,
        intent=intent_match.intent,
        analysis=analysis,
        window=window,
    )
    
    # Display response
    if RICH_AVAILABLE:
        console.print(Panel(response, title="Analysis", border_style="cyan"))
    else:
        print("\n" + "=" * 60)
        print(response)
        print("=" * 60)


def _friendly_metric(metric: str) -> str:
    """Convert internal metric names to human-readable labels."""
    import re

    m = metric

    # Strip source prefixes
    m = re.sub(r'^hwinfo_', '', m)
    m = re.sub(r'^cpu_', '', m)
    m = re.sub(r'^mem_', '', m)
    m = re.sub(r'^disk_', '', m)
    m = re.sub(r'^battery_', '', m)
    m = re.sub(r'^swap_', 'swap_', m)

    # Rename obscure terms
    m = m.replace('_distance_to_tjmax', '_thermal_headroom')
    m = m.replace('_critical_temperature', '_critical_temp')
    m = m.replace('ctx_switches', 'context_switches')
    m = m.replace('secs_left', 'time_remaining_secs')
    m = m.replace('plugged', 'plugged_in')
    m = m.replace('percent', 'usage_pct')
    m = m.replace('_mhz', '_MHz')
    m = m.replace('_bytes', '_bytes')  # keep as-is (already clear)

    # p-core / e-core temp: hwinfo_p-core_0 → p_core_0_temp_C
    m = re.sub(r'^(p|e)-core_(\d+)$', lambda x: f'{x.group(1)}_core_{x.group(2)}_temp_C', m)
    m = re.sub(r'^(p|e)-core_(\d+)_thermal_headroom$', lambda x: f'{x.group(1)}_core_{x.group(2)}_thermal_headroom_C', m)
    m = re.sub(r'^(p|e)-core_(\d+)_critical_temp$', lambda x: f'{x.group(1)}_core_{x.group(2)}_critical_temp_C', m)

    # cpu_percent_core_N → core_N_usage_pct
    m = re.sub(r'^percent_core_(\d+)$', r'core_\1_usage_pct', m)

    # cpu_ia_cores / cpu_gt_cores_graphics
    m = m.replace('cpu_ia_cores', 'ia_cores_temp_C')
    m = m.replace('cpu_gt_cores_graphics', 'gt_graphics_temp_C')
    m = m.replace('core_max', 'core_max_temp_C')
    m = m.replace('cpu_package', 'package_temp_C')
    m = m.replace('temp_min', 'temp_min_C')
    m = m.replace('temp_max', 'temp_max_C')
    m = m.replace('temp_avg', 'temp_avg_C')

    return m


@app.command()
def export(
    format: str = typer.Option("csv", "--format", "-f", help="Output format: csv or json"),
    last: str = typer.Option("24h", "--last", "-l", help="Time window to export"),
    out: Optional[Path] = typer.Option(None, "--out", "-o", help="Output file path"),
    debug: bool = typer.Option(False, "--debug", "-d", help="Enable debug logging"),
) -> None:
    """
    Export telemetry and inference data.
    """
    setup_logging(debug=debug)
    
    if format not in ("csv", "json"):
        print_error("Format must be 'csv' or 'json'")
        raise typer.Exit(1)
    
    machine_id = get_machine_id()
    db = get_db()
    
    window_seconds = parse_window(last)
    after_time = datetime.now(timezone.utc).timestamp() - window_seconds
    after_dt = datetime.fromtimestamp(after_time, timezone.utc)
    
    components = db.get_components(machine_id)
    comp_map = {c.component_id: c for c in components}

    # Collect all telemetry rows
    all_rows = []
    for comp in components:
        telemetry = db.get_telemetry(machine_id, start_time=after_dt, component_id=comp.component_id)
        for t in telemetry:
            all_rows.append(t)

    if not all_rows:
        print_warning(f"No telemetry data in the last {last}")
        return

    # Determine output path
    if out is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out = Path(f"pc_health_export_{timestamp}.{format}")

    # Export
    if format == "json":
        # Group metrics by timestamp, sorted chronologically
        from collections import defaultdict
        snapshots: dict = defaultdict(dict)
        for t in all_rows:
            ts_key = t.ts.isoformat() if isinstance(t.ts, datetime) else str(t.ts)
            comp = comp_map.get(t.component_id)
            label = f"{comp.type}.{comp.name}.{_friendly_metric(t.metric)}" if comp else _friendly_metric(t.metric)
            snapshots[ts_key][label] = t.value

        result = [
            {"timestamp": ts, "metrics": metrics}
            for ts, metrics in sorted(snapshots.items())
        ]
        with open(out, "w") as f:
            json.dump(result, f, indent=2, default=str)
    else:  # csv
        all_telemetry = []
        for t in sorted(all_rows, key=lambda r: r.ts):
            comp = comp_map.get(t.component_id)
            all_telemetry.append({
                "timestamp": t.ts.isoformat() if isinstance(t.ts, datetime) else str(t.ts),
                "component_type": comp.type if comp else "",
                "component_name": comp.name if comp else "",
                "metric_name": t.metric,
                "metric_value": t.value,
            })
        with open(out, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["timestamp", "component_type", "component_name", "metric_name", "metric_value"])
            writer.writeheader()
            writer.writerows(all_telemetry)
    
    print_info(f"Exported {len(all_rows)} records to {out}")


@app.command()
def train(
    debug: bool = typer.Option(False, "--debug", "-d", help="Enable debug logging"),
) -> None:
    """
    Train anomaly detection models.
    
    Requires at least 200 telemetry samples per component type.
    """
    setup_logging(debug=debug)
    
    print_warning("Anomaly detection training not yet implemented.")
    print_info("Continue collecting data with 'pc-health start' to build up samples.")


@app.command()
def version() -> None:
    """Show version information."""
    from .. import __version__
    print(f"PC Health Agent v{__version__}")


def main() -> None:
    """Main entry point."""
    app()


if __name__ == "__main__":
    main()
