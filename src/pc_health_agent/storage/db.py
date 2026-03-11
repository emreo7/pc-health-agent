"""
SQLite database management for PC Health Agent.
"""

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Generator, Optional

from ..core.config import get_db_path
from ..utils.timeparse import format_iso, parse_iso, now_utc
from . import schema


@dataclass
class Machine:
    """Machine record."""
    machine_id: str
    created_at: datetime
    os: str
    os_version: str
    arch: str
    agent_version: str
    capabilities_json: str


@dataclass
class Component:
    """Component record."""
    component_id: str
    machine_id: str
    type: str
    name: str
    meta_json: Optional[str] = None
    
    @property
    def meta(self) -> dict:
        if self.meta_json:
            return json.loads(self.meta_json)
        return {}


@dataclass
class TelemetryRow:
    """Telemetry record from database."""
    id: int
    ts: datetime
    machine_id: str
    component_id: str
    metric: str
    value: float
    unit: Optional[str]


@dataclass
class FeatureRow:
    """Feature record from database."""
    id: int
    ts: datetime
    machine_id: str
    component_id: str
    feature: str
    value: float
    window: str


@dataclass
class InferenceRow:
    """Inference record from database."""
    id: int
    ts: datetime
    machine_id: str
    component_id: str
    state: str
    health_score: Optional[float]
    anomaly_score: Optional[float]
    confidence: Optional[str]
    reasons_json: Optional[str]
    
    @property
    def reasons(self) -> list[str]:
        if self.reasons_json:
            return json.loads(self.reasons_json)
        return []


@dataclass
class AlertRow:
    """Alert record from database."""
    id: int
    ts: datetime
    machine_id: str
    component_id: str
    severity: str
    title: str
    details_json: Optional[str]
    acknowledged: bool
    
    @property
    def details(self) -> dict:
        if self.details_json:
            return json.loads(self.details_json)
        return {}


class Database:
    """SQLite database manager."""
    
    def __init__(self, db_path: Optional[Path] = None):
        """Initialize database connection."""
        self.db_path = db_path or get_db_path()
        self._conn: Optional[sqlite3.Connection] = None
    
    @contextmanager
    def connection(self) -> Generator[sqlite3.Connection, None, None]:
        """Context manager for database connection."""
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.db_path))
            self._conn.row_factory = sqlite3.Row
        yield self._conn
    
    def close(self) -> None:
        """Close the database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None
    
    def init_schema(self) -> None:
        """Create database schema if not exists."""
        with self.connection() as conn:
            cursor = conn.cursor()
            
            # Create tables
            for sql in schema.ALL_TABLES:
                cursor.execute(sql)
            
            # Create indexes
            for sql in schema.CREATE_INDEXES:
                cursor.execute(sql)
            
            conn.commit()
    
    # Machine operations
    
    def upsert_machine(
        self,
        machine_id: str,
        os: str,
        os_version: str,
        arch: str,
        agent_version: str,
        capabilities_json: str
    ) -> None:
        """Insert or update machine record."""
        with self.connection() as conn:
            cursor = conn.cursor()
            
            # Check if exists
            cursor.execute(
                "SELECT machine_id FROM machines WHERE machine_id = ?",
                (machine_id,)
            )
            exists = cursor.fetchone() is not None
            
            if exists:
                cursor.execute("""
                    UPDATE machines 
                    SET os = ?, os_version = ?, arch = ?, 
                        agent_version = ?, capabilities_json = ?
                    WHERE machine_id = ?
                """, (os, os_version, arch, agent_version, capabilities_json, machine_id))
            else:
                cursor.execute("""
                    INSERT INTO machines 
                    (machine_id, created_at, os, os_version, arch, agent_version, capabilities_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    machine_id, format_iso(now_utc()), os, os_version,
                    arch, agent_version, capabilities_json
                ))
            
            conn.commit()
    
    def get_machine(self, machine_id: str) -> Optional[Machine]:
        """Get machine by ID."""
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM machines WHERE machine_id = ?",
                (machine_id,)
            )
            row = cursor.fetchone()
            if row:
                return Machine(
                    machine_id=row["machine_id"],
                    created_at=parse_iso(row["created_at"]),
                    os=row["os"],
                    os_version=row["os_version"],
                    arch=row["arch"],
                    agent_version=row["agent_version"],
                    capabilities_json=row["capabilities_json"],
                )
            return None
    
    # Component operations
    
    def upsert_component(
        self,
        component_id: str,
        machine_id: str,
        type_: str,
        name: str,
        meta: Optional[dict] = None
    ) -> None:
        """Insert or update component record."""
        meta_json = json.dumps(meta) if meta else None
        
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO components 
                (component_id, machine_id, type, name, meta_json)
                VALUES (?, ?, ?, ?, ?)
            """, (component_id, machine_id, type_, name, meta_json))
            conn.commit()
    
    def get_components(self, machine_id: str) -> list[Component]:
        """Get all components for a machine."""
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM components WHERE machine_id = ?",
                (machine_id,)
            )
            return [
                Component(
                    component_id=row["component_id"],
                    machine_id=row["machine_id"],
                    type=row["type"],
                    name=row["name"],
                    meta_json=row["meta_json"],
                )
                for row in cursor.fetchall()
            ]
    
    def get_component(self, component_id: str) -> Optional[Component]:
        """Get component by ID."""
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM components WHERE component_id = ?",
                (component_id,)
            )
            row = cursor.fetchone()
            if row:
                return Component(
                    component_id=row["component_id"],
                    machine_id=row["machine_id"],
                    type=row["type"],
                    name=row["name"],
                    meta_json=row["meta_json"],
                )
            return None
    
    # Telemetry operations
    
    def insert_telemetry(
        self,
        ts: datetime,
        machine_id: str,
        component_id: str,
        metric: str,
        value: float,
        unit: Optional[str] = None
    ) -> int:
        """Insert a telemetry point."""
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO telemetry (ts, machine_id, component_id, metric, value, unit)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (format_iso(ts), machine_id, component_id, metric, value, unit))
            conn.commit()
            return cursor.lastrowid or 0
    
    def insert_telemetry_batch(self, rows: list[tuple]) -> int:
        """
        Insert multiple telemetry points.
        
        Each tuple: (ts, machine_id, component_id, metric, value, unit)
        """
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.executemany("""
                INSERT INTO telemetry (ts, machine_id, component_id, metric, value, unit)
                VALUES (?, ?, ?, ?, ?, ?)
            """, [
                (format_iso(ts) if isinstance(ts, datetime) else ts, mid, cid, m, v, u)
                for ts, mid, cid, m, v, u in rows
            ])
            conn.commit()
            return cursor.rowcount
    
    def get_telemetry(
        self,
        machine_id: str,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        component_id: Optional[str] = None,
        metric: Optional[str] = None,
        limit: Optional[int] = None
    ) -> list[TelemetryRow]:
        """Query telemetry with filters."""
        with self.connection() as conn:
            cursor = conn.cursor()
            
            sql = "SELECT * FROM telemetry WHERE machine_id = ?"
            params: list[Any] = [machine_id]
            
            if start_time:
                sql += " AND ts >= ?"
                params.append(format_iso(start_time))
            
            if end_time:
                sql += " AND ts <= ?"
                params.append(format_iso(end_time))
            
            if component_id:
                sql += " AND component_id = ?"
                params.append(component_id)
            
            if metric:
                sql += " AND metric = ?"
                params.append(metric)
            
            sql += " ORDER BY ts DESC"
            
            if limit:
                sql += f" LIMIT {limit}"
            
            cursor.execute(sql, params)
            
            return [
                TelemetryRow(
                    id=row["id"],
                    ts=parse_iso(row["ts"]),
                    machine_id=row["machine_id"],
                    component_id=row["component_id"],
                    metric=row["metric"],
                    value=row["value"],
                    unit=row["unit"],
                )
                for row in cursor.fetchall()
            ]
    
    def get_latest_telemetry(
        self,
        machine_id: str,
        component_id: Optional[str] = None
    ) -> Optional[datetime]:
        """Get the timestamp of the most recent telemetry."""
        with self.connection() as conn:
            cursor = conn.cursor()
            
            sql = "SELECT MAX(ts) as max_ts FROM telemetry WHERE machine_id = ?"
            params: list[Any] = [machine_id]
            
            if component_id:
                sql += " AND component_id = ?"
                params.append(component_id)
            
            cursor.execute(sql, params)
            row = cursor.fetchone()
            
            if row and row["max_ts"]:
                return parse_iso(row["max_ts"])
            return None
    
    def get_telemetry_count(
        self,
        machine_id: str,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> int:
        """Get count of telemetry points."""
        with self.connection() as conn:
            cursor = conn.cursor()
            
            sql = "SELECT COUNT(*) as cnt FROM telemetry WHERE machine_id = ?"
            params: list[Any] = [machine_id]
            
            if start_time:
                sql += " AND ts >= ?"
                params.append(format_iso(start_time))
            
            if end_time:
                sql += " AND ts <= ?"
                params.append(format_iso(end_time))
            
            cursor.execute(sql, params)
            row = cursor.fetchone()
            return row["cnt"] if row else 0
    
    # Feature operations
    
    def insert_feature(
        self,
        ts: datetime,
        machine_id: str,
        component_id: str,
        feature: str,
        value: float,
        window: str
    ) -> int:
        """Insert a feature row."""
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO features (ts, machine_id, component_id, feature, value, window)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (format_iso(ts), machine_id, component_id, feature, value, window))
            conn.commit()
            return cursor.lastrowid or 0
    
    def insert_features_batch(self, rows: list[tuple]) -> int:
        """Insert multiple feature rows."""
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.executemany("""
                INSERT INTO features (ts, machine_id, component_id, feature, value, window)
                VALUES (?, ?, ?, ?, ?, ?)
            """, [
                (format_iso(ts) if isinstance(ts, datetime) else ts, mid, cid, f, v, w)
                for ts, mid, cid, f, v, w in rows
            ])
            conn.commit()
            return cursor.rowcount
    
    def get_features(
        self,
        machine_id: str,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        component_id: Optional[str] = None,
        window: Optional[str] = None
    ) -> list[FeatureRow]:
        """Query features with filters."""
        with self.connection() as conn:
            cursor = conn.cursor()
            
            sql = "SELECT * FROM features WHERE machine_id = ?"
            params: list[Any] = [machine_id]
            
            if start_time:
                sql += " AND ts >= ?"
                params.append(format_iso(start_time))
            
            if end_time:
                sql += " AND ts <= ?"
                params.append(format_iso(end_time))
            
            if component_id:
                sql += " AND component_id = ?"
                params.append(component_id)
            
            if window:
                sql += " AND window = ?"
                params.append(window)
            
            sql += " ORDER BY ts DESC"
            cursor.execute(sql, params)
            
            return [
                FeatureRow(
                    id=row["id"],
                    ts=parse_iso(row["ts"]),
                    machine_id=row["machine_id"],
                    component_id=row["component_id"],
                    feature=row["feature"],
                    value=row["value"],
                    window=row["window"],
                )
                for row in cursor.fetchall()
            ]
    
    def get_feature_count(self, machine_id: str, component_type: Optional[str] = None) -> int:
        """Get count of feature rows."""
        with self.connection() as conn:
            cursor = conn.cursor()
            
            if component_type:
                sql = """
                    SELECT COUNT(*) as cnt FROM features f
                    JOIN components c ON f.component_id = c.component_id
                    WHERE f.machine_id = ? AND c.type = ?
                """
                cursor.execute(sql, (machine_id, component_type))
            else:
                sql = "SELECT COUNT(*) as cnt FROM features WHERE machine_id = ?"
                cursor.execute(sql, (machine_id,))
            
            row = cursor.fetchone()
            return row["cnt"] if row else 0
    
    # Inference operations
    
    def insert_inference(
        self,
        ts: datetime,
        machine_id: str,
        component_id: str,
        state: str,
        health_score: Optional[float] = None,
        anomaly_score: Optional[float] = None,
        confidence: Optional[str] = None,
        reasons: Optional[list[str]] = None
    ) -> int:
        """Insert an inference row."""
        reasons_json = json.dumps(reasons) if reasons else None
        
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO inference 
                (ts, machine_id, component_id, state, health_score, anomaly_score, confidence, reasons_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                format_iso(ts), machine_id, component_id, state,
                health_score, anomaly_score, confidence, reasons_json
            ))
            conn.commit()
            return cursor.lastrowid or 0
    
    def get_inference(
        self,
        machine_id: str,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        component_id: Optional[str] = None,
        limit: Optional[int] = None
    ) -> list[InferenceRow]:
        """Query inference with filters."""
        with self.connection() as conn:
            cursor = conn.cursor()
            
            sql = "SELECT * FROM inference WHERE machine_id = ?"
            params: list[Any] = [machine_id]
            
            if start_time:
                sql += " AND ts >= ?"
                params.append(format_iso(start_time))
            
            if end_time:
                sql += " AND ts <= ?"
                params.append(format_iso(end_time))
            
            if component_id:
                sql += " AND component_id = ?"
                params.append(component_id)
            
            sql += " ORDER BY ts DESC"
            
            if limit:
                sql += f" LIMIT {limit}"
            
            cursor.execute(sql, params)
            
            return [
                InferenceRow(
                    id=row["id"],
                    ts=parse_iso(row["ts"]),
                    machine_id=row["machine_id"],
                    component_id=row["component_id"],
                    state=row["state"],
                    health_score=row["health_score"],
                    anomaly_score=row["anomaly_score"],
                    confidence=row["confidence"],
                    reasons_json=row["reasons_json"],
                )
                for row in cursor.fetchall()
            ]
    
    def get_latest_inference_per_component(
        self,
        machine_id: str
    ) -> dict[str, InferenceRow]:
        """Get the most recent inference for each component."""
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM inference 
                WHERE machine_id = ?
                AND id IN (
                    SELECT MAX(id) FROM inference 
                    WHERE machine_id = ?
                    GROUP BY component_id
                )
            """, (machine_id, machine_id))
            
            result = {}
            for row in cursor.fetchall():
                inf = InferenceRow(
                    id=row["id"],
                    ts=parse_iso(row["ts"]),
                    machine_id=row["machine_id"],
                    component_id=row["component_id"],
                    state=row["state"],
                    health_score=row["health_score"],
                    anomaly_score=row["anomaly_score"],
                    confidence=row["confidence"],
                    reasons_json=row["reasons_json"],
                )
                result[inf.component_id] = inf
            return result
    
    def get_recent_states(
        self,
        machine_id: str,
        component_id: str,
        count: int = 3
    ) -> list[str]:
        """Get the N most recent states for a component."""
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT state FROM inference 
                WHERE machine_id = ? AND component_id = ?
                ORDER BY ts DESC LIMIT ?
            """, (machine_id, component_id, count))
            return [row["state"] for row in cursor.fetchall()]
    
    # Alert operations
    
    def insert_alert(
        self,
        ts: datetime,
        machine_id: str,
        component_id: str,
        severity: str,
        title: str,
        details: Optional[dict] = None
    ) -> int:
        """Insert an alert."""
        details_json = json.dumps(details) if details else None
        
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO alerts 
                (ts, machine_id, component_id, severity, title, details_json)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (format_iso(ts), machine_id, component_id, severity, title, details_json))
            conn.commit()
            return cursor.lastrowid or 0
    
    def get_alerts(
        self,
        machine_id: str,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        severity: Optional[str] = None,
        acknowledged: Optional[bool] = None
    ) -> list[AlertRow]:
        """Query alerts with filters."""
        with self.connection() as conn:
            cursor = conn.cursor()
            
            sql = "SELECT * FROM alerts WHERE machine_id = ?"
            params: list[Any] = [machine_id]
            
            if start_time:
                sql += " AND ts >= ?"
                params.append(format_iso(start_time))
            
            if end_time:
                sql += " AND ts <= ?"
                params.append(format_iso(end_time))
            
            if severity:
                sql += " AND severity = ?"
                params.append(severity)
            
            if acknowledged is not None:
                sql += " AND acknowledged = ?"
                params.append(1 if acknowledged else 0)
            
            sql += " ORDER BY ts DESC"
            cursor.execute(sql, params)
            
            return [
                AlertRow(
                    id=row["id"],
                    ts=parse_iso(row["ts"]),
                    machine_id=row["machine_id"],
                    component_id=row["component_id"],
                    severity=row["severity"],
                    title=row["title"],
                    details_json=row["details_json"],
                    acknowledged=bool(row["acknowledged"]),
                )
                for row in cursor.fetchall()
            ]
    
    def acknowledge_alert(self, alert_id: int) -> None:
        """Mark an alert as acknowledged."""
        with self.connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE alerts SET acknowledged = 1 WHERE id = ?",
                (alert_id,)
            )
            conn.commit()
    
    def has_recent_alert(
        self,
        machine_id: str,
        component_id: str,
        title: str,
        within_seconds: int = 300
    ) -> bool:
        """Check if there's a recent alert with the same title."""
        with self.connection() as conn:
            cursor = conn.cursor()
            
            from datetime import timedelta
            cutoff = now_utc() - timedelta(seconds=within_seconds)
            
            cursor.execute("""
                SELECT COUNT(*) as cnt FROM alerts 
                WHERE machine_id = ? AND component_id = ? AND title = ? AND ts >= ?
            """, (machine_id, component_id, title, format_iso(cutoff)))
            
            row = cursor.fetchone()
            return row["cnt"] > 0 if row else False
