"""
Scheduler module for running the collection loop.

Handles periodic collection of telemetry, feature computation,
inference, and alert generation.
"""

import time
import signal
import logging
from dataclasses import dataclass
from typing import Optional, Callable

from ..core.config import Config, get_db_path
from ..core.capabilities import Capabilities, detect_capabilities, get_machine_id
from ..storage.db import Database
from ..collectors import get_supported_collectors
from ..collectors.base import Collector
from ..features.builders import build_features_batch
from ..inference.health import compute_all_health
from ..utils.timeparse import now_utc
from ..utils.osinfo import get_os_info

logger = logging.getLogger(__name__)


@dataclass
class SchedulerStats:
    """Statistics from scheduler run."""
    ticks: int = 0
    telemetry_points: int = 0
    features_computed: int = 0
    inference_runs: int = 0
    alerts_generated: int = 0
    errors: int = 0


class Scheduler:
    """
    Agent scheduler that runs collectors at fixed intervals.
    
    Each tick:
    1. Run inventory once at start
    2. Execute all supported collectors
    3. Write telemetry batch to DB
    4. Compute features for short windows (5m, 1h)
    5. Run inference (rules + anomaly)
    6. Generate alerts if thresholds crossed
    """
    
    def __init__(
        self,
        config: Config,
        db: Database,
        capabilities: Capabilities,
        machine_id: str,
        on_tick: Optional[Callable[[SchedulerStats], None]] = None,
    ):
        self.config = config
        self.db = db
        self.capabilities = capabilities
        self.machine_id = machine_id
        self.on_tick = on_tick
        
        self._running = False
        self._collectors: list[Collector] = []
        self._stats = SchedulerStats()
        self._inventory_done = False
        
    def _setup_collectors(self) -> None:
        """Initialize supported collectors."""
        self._collectors = get_supported_collectors(self.capabilities)
        logger.info(f"Initialized {len(self._collectors)} collectors: "
                   f"{[c.name for c in self._collectors]}")
        
    def _run_inventory(self) -> None:
        """Run inventory for all collectors and store components."""
        if self._inventory_done:
            return
            
        logger.info("Running component inventory...")
        
        for collector in self._collectors:
            try:
                components = collector.safe_inventory(self.machine_id, self.capabilities)
                for comp in components:
                    self.db.upsert_component(
                        component_id=comp.component_id,
                        machine_id=self.machine_id,
                        type_=comp.type,
                        name=comp.name,
                        meta=comp.meta,
                    )
                logger.debug(f"{collector.name}: inventoried {len(components)} components")
            except Exception as e:
                logger.error(f"Inventory error for {collector.name}: {e}")
                self._stats.errors += 1
                
        self._inventory_done = True
        logger.info("Component inventory complete")
        
    def _collect_telemetry(self) -> int:
        """Run all collectors and store telemetry. Returns point count."""
        all_points = []
        
        for collector in self._collectors:
            try:
                points = collector.safe_collect(self.machine_id, self.capabilities)
                all_points.extend(points)
                logger.debug(f"{collector.name}: collected {len(points)} points")
            except Exception as e:
                logger.error(f"Collection error for {collector.name}: {e}")
                self._stats.errors += 1
                
        if all_points:
            # Convert to tuples for batch insert
            rows = [
                (p.ts, p.machine_id, p.component_id, p.metric, p.value, p.unit)
                for p in all_points
            ]
            self.db.insert_telemetry_batch(rows)
            
        return len(all_points)
        
    def _compute_features(self) -> int:
        """Compute features for short windows. Returns feature count."""
        # Only compute short windows during live collection
        windows = ["5m", "1h"]
        
        try:
            features = build_features_batch(
                db=self.db,
                machine_id=self.machine_id,
                windows=windows,
            )
            
            if features:
                self.db.insert_features_batch(features)
                
            return len(features)
        except Exception as e:
            logger.error(f"Feature computation error: {e}")
            self._stats.errors += 1
            return 0
            
    def _run_inference(self) -> int:
        """Run health inference for all components. Returns inference count."""
        try:
            results = compute_all_health(
                db=self.db,
                machine_id=self.machine_id,
                window="1h",
            )

            ts = now_utc()
            count = 0

            for result in results:
                self.db.insert_inference(
                    ts=ts,
                    machine_id=self.machine_id,
                    component_id=result.component_id,
                    state=result.state,
                    health_score=result.health_score,
                    anomaly_score=result.anomaly_score,
                    confidence=result.confidence,
                    reasons=result.reasons,
                )
                count += 1

                # Check for alerts
                self._check_alerts(result, ts)

            return count
        except Exception as e:
            logger.error(f"Inference error: {e}")
            self._stats.errors += 1
            return 0
            
    def _check_alerts(self, result, ts: str) -> None:
        """Check if an alert should be generated for a health result."""
        from ..alerts.engine import should_generate_alert, create_alert
        
        try:
            if should_generate_alert(self.db, self.machine_id, result):
                alert = create_alert(result, ts, self.machine_id)
                if alert:
                    self.db.insert_alert(
                        ts=alert["ts"],
                        machine_id=alert["machine_id"],
                        component_id=alert["component_id"],
                        severity=alert["severity"],
                        title=alert["title"],
                        details=alert["details"],
                    )
                    self._stats.alerts_generated += 1
                    logger.warning(f"Alert generated: {alert['title']}")
        except Exception as e:
            logger.error(f"Alert check error: {e}")
            
    def _tick(self) -> None:
        """Execute one collection cycle."""
        tick_start = time.time()
        
        # Run inventory on first tick
        self._run_inventory()
        
        # Collect telemetry
        points = self._collect_telemetry()
        self._stats.telemetry_points += points
        
        # Compute features
        features = self._compute_features()
        self._stats.features_computed += features
        
        # Run inference
        inferences = self._run_inference()
        self._stats.inference_runs += inferences
        
        self._stats.ticks += 1
        
        elapsed = time.time() - tick_start
        logger.info(f"Tick {self._stats.ticks}: "
                   f"{points} telemetry, {features} features, "
                   f"{inferences} inferences in {elapsed:.2f}s")
        
        if self.on_tick:
            self.on_tick(self._stats)
            
    def start(self, max_ticks: Optional[int] = None) -> SchedulerStats:
        """
        Start the scheduler loop.
        
        Args:
            max_ticks: Maximum number of ticks to run (None for infinite)
            
        Returns:
            Final statistics
        """
        self._running = True
        self._stats = SchedulerStats()
        
        # Setup signal handlers for graceful shutdown
        def signal_handler(signum, frame):
            logger.info("Received shutdown signal")
            self._running = False
            
        original_sigint = signal.signal(signal.SIGINT, signal_handler)
        original_sigterm = signal.signal(signal.SIGTERM, signal_handler)
        
        try:
            self._setup_collectors()
            
            logger.info(f"Starting scheduler with {self.config.sample_interval}s interval")
            
            while self._running:
                tick_start = time.time()
                
                self._tick()
                
                # Check if we've reached max ticks
                if max_ticks and self._stats.ticks >= max_ticks:
                    logger.info(f"Reached max ticks ({max_ticks})")
                    break
                    
                # Sleep for remaining interval
                elapsed = time.time() - tick_start
                sleep_time = max(0, self.config.sample_interval - elapsed)
                
                if sleep_time > 0 and self._running:
                    logger.debug(f"Sleeping for {sleep_time:.1f}s")
                    # Sleep in small increments to allow interrupt
                    sleep_end = time.time() + sleep_time
                    while time.time() < sleep_end and self._running:
                        time.sleep(min(1.0, sleep_end - time.time()))
                        
        finally:
            # Restore original signal handlers
            signal.signal(signal.SIGINT, original_sigint)
            signal.signal(signal.SIGTERM, original_sigterm)
            
        logger.info(f"Scheduler stopped. Stats: {self._stats}")
        return self._stats
        
    def stop(self) -> None:
        """Stop the scheduler loop."""
        logger.info("Stopping scheduler...")
        self._running = False


def create_scheduler(
    config: Optional[Config] = None,
    on_tick: Optional[Callable[[SchedulerStats], None]] = None,
) -> Scheduler:
    """
    Factory function to create a configured scheduler.
    
    Args:
        config: Configuration (uses defaults if None)
        on_tick: Optional callback called after each tick
        
    Returns:
        Configured Scheduler instance
    """
    if config is None:
        config = Config()
        
    db = Database(get_db_path())
    capabilities = detect_capabilities()
    machine_id = get_machine_id()
    
    # Ensure machine is registered
    os_info = get_os_info()
    db.upsert_machine(
        machine_id=machine_id,
        os=os_info.system,
        os_version=os_info.release,
        arch=os_info.machine,
        agent_version="0.1.0",
        capabilities=capabilities.__dict__,
    )
    
    return Scheduler(
        config=config,
        db=db,
        capabilities=capabilities,
        machine_id=machine_id,
        on_tick=on_tick,
    )
