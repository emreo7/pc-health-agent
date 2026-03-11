"""
SQLite database schema for PC Health Agent.
"""

# SQL statements for creating tables

CREATE_MACHINES_TABLE = """
CREATE TABLE IF NOT EXISTS machines (
    machine_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    os TEXT NOT NULL,
    os_version TEXT,
    arch TEXT,
    agent_version TEXT,
    capabilities_json TEXT
)
"""

CREATE_COMPONENTS_TABLE = """
CREATE TABLE IF NOT EXISTS components (
    component_id TEXT PRIMARY KEY,
    machine_id TEXT NOT NULL,
    type TEXT NOT NULL,
    name TEXT NOT NULL,
    meta_json TEXT,
    FOREIGN KEY (machine_id) REFERENCES machines(machine_id)
)
"""

CREATE_TELEMETRY_TABLE = """
CREATE TABLE IF NOT EXISTS telemetry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    machine_id TEXT NOT NULL,
    component_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT,
    FOREIGN KEY (machine_id) REFERENCES machines(machine_id),
    FOREIGN KEY (component_id) REFERENCES components(component_id)
)
"""

CREATE_FEATURES_TABLE = """
CREATE TABLE IF NOT EXISTS features (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    machine_id TEXT NOT NULL,
    component_id TEXT NOT NULL,
    feature TEXT NOT NULL,
    value REAL NOT NULL,
    window TEXT NOT NULL,
    FOREIGN KEY (machine_id) REFERENCES machines(machine_id),
    FOREIGN KEY (component_id) REFERENCES components(component_id)
)
"""

CREATE_INFERENCE_TABLE = """
CREATE TABLE IF NOT EXISTS inference (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    machine_id TEXT NOT NULL,
    component_id TEXT NOT NULL,
    state TEXT NOT NULL,
    health_score REAL,
    anomaly_score REAL,
    confidence TEXT,
    reasons_json TEXT,
    FOREIGN KEY (machine_id) REFERENCES machines(machine_id),
    FOREIGN KEY (component_id) REFERENCES components(component_id)
)
"""

CREATE_ALERTS_TABLE = """
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    machine_id TEXT NOT NULL,
    component_id TEXT NOT NULL,
    severity TEXT NOT NULL,
    title TEXT NOT NULL,
    details_json TEXT,
    acknowledged INTEGER DEFAULT 0,
    FOREIGN KEY (machine_id) REFERENCES machines(machine_id),
    FOREIGN KEY (component_id) REFERENCES components(component_id)
)
"""

# Indexes for common queries
CREATE_INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_telemetry_ts ON telemetry(ts)",
    "CREATE INDEX IF NOT EXISTS idx_telemetry_component ON telemetry(component_id, ts)",
    "CREATE INDEX IF NOT EXISTS idx_telemetry_metric ON telemetry(metric, ts)",
    "CREATE INDEX IF NOT EXISTS idx_features_ts ON features(ts)",
    "CREATE INDEX IF NOT EXISTS idx_features_component ON features(component_id, ts)",
    "CREATE INDEX IF NOT EXISTS idx_inference_ts ON inference(ts)",
    "CREATE INDEX IF NOT EXISTS idx_inference_component ON inference(component_id, ts)",
    "CREATE INDEX IF NOT EXISTS idx_alerts_ts ON alerts(ts)",
    "CREATE INDEX IF NOT EXISTS idx_alerts_severity ON alerts(severity, ts)",
]

ALL_TABLES = [
    CREATE_MACHINES_TABLE,
    CREATE_COMPONENTS_TABLE,
    CREATE_TELEMETRY_TABLE,
    CREATE_FEATURES_TABLE,
    CREATE_INFERENCE_TABLE,
    CREATE_ALERTS_TABLE,
]

# Component types
COMPONENT_TYPES = ["cpu", "memory", "battery", "disk", "gpu"]

# Inference states
STATES = ["OK", "INFO", "WARNING", "CRITICAL"]

# Confidence levels
CONFIDENCE_LEVELS = ["LOW", "MEDIUM", "HIGH"]

# Alert severities
SEVERITIES = ["INFO", "WARNING", "CRITICAL"]


def init_schema(db_path) -> None:
    """
    Initialize the database schema.
    
    Creates all tables and indexes if they don't exist.
    
    Args:
        db_path: Path to the SQLite database file
    """
    import sqlite3
    from pathlib import Path
    
    # Ensure parent directory exists
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    
    conn = sqlite3.connect(str(db_path))
    cursor = conn.cursor()
    
    try:
        # Create tables
        for table_sql in ALL_TABLES:
            cursor.execute(table_sql)
        
        # Create indexes
        for index_sql in CREATE_INDEXES:
            cursor.execute(index_sql)
        
        conn.commit()
    finally:
        conn.close()
