"""SQLite persistence for readings and alert state transitions."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "telemetry.sqlite3"


def _connect(db_path):
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


@contextmanager
def _database(db_path):
    connection = _connect(db_path)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_database(db_path=DEFAULT_DB_PATH):
    """Create the local database schema if it does not already exist."""
    with _database(db_path) as connection:
        connection.executescript(
            """
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_topic TEXT NOT NULL,
                sequence INTEGER,
                received_at TEXT NOT NULL,
                temperature REAL NOT NULL,
                humidity REAL NOT NULL,
                accel_std_x REAL NOT NULL,
                accel_std_y REAL NOT NULL,
                accel_std_z REAL NOT NULL,
                model_label TEXT NOT NULL,
                abnormal_probability REAL NOT NULL,
                alert TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_readings_topic_time
                ON readings(device_topic, received_at DESC);
            CREATE TABLE IF NOT EXISTS device_state (
                device_topic TEXT PRIMARY KEY,
                last_alert TEXT NOT NULL,
                last_received_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS alert_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reading_id INTEGER NOT NULL REFERENCES readings(id),
                device_topic TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                event_type TEXT NOT NULL CHECK(event_type IN ('ALERT', 'CLEARED')),
                alert TEXT NOT NULL,
                abnormal_probability REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_alert_events_time
                ON alert_events(occurred_at DESC);
            PRAGMA user_version=1;
            """
        )


def _utc_iso(value):
    value = value or datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds")


def save_reading(reading, received_at=None, db_path=DEFAULT_DB_PATH):
    """Persist a validated reading and any alert state transition atomically."""
    timestamp = _utc_iso(received_at)
    topic = reading["topic"]
    alert = reading["alert"]
    sequence = reading.get("sequence")
    payload_json = json.dumps(reading, separators=(",", ":"), sort_keys=True)

    initialize_database(db_path)
    with _database(db_path) as connection:
        cursor = connection.execute(
            """INSERT INTO readings (
                device_topic, sequence, received_at, temperature, humidity,
                accel_std_x, accel_std_y, accel_std_z, model_label,
                abnormal_probability, alert, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                topic,
                sequence,
                timestamp,
                reading["temperature"],
                reading["humidity"],
                reading["accelStdX"],
                reading["accelStdY"],
                reading["accelStdZ"],
                reading["modelLabel"],
                reading["abnormalProbability"],
                alert,
                payload_json,
            ),
        )
        reading_id = cursor.lastrowid
        previous = connection.execute(
            "SELECT last_alert FROM device_state WHERE device_topic = ?", (topic,)
        ).fetchone()
        previous_alert = previous["last_alert"] if previous else None

        if alert != previous_alert:
            if alert == "NORMAL":
                event_type = "CLEARED"
                event_alert = previous_alert
            else:
                event_type = "ALERT"
                event_alert = alert
            if event_alert:
                connection.execute(
                    """INSERT INTO alert_events (
                        reading_id, device_topic, occurred_at, event_type,
                        alert, abnormal_probability
                    ) VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        reading_id,
                        topic,
                        timestamp,
                        event_type,
                        event_alert,
                        reading["abnormalProbability"],
                    ),
                )

        connection.execute(
            """INSERT INTO device_state (device_topic, last_alert, last_received_at)
               VALUES (?, ?, ?)
               ON CONFLICT(device_topic) DO UPDATE SET
                 last_alert = excluded.last_alert,
                 last_received_at = excluded.last_received_at""",
            (topic, alert, timestamp),
        )
    return reading_id


def load_recent_readings(db_path=DEFAULT_DB_PATH, limit=60):
    """Load the newest readings in chronological order for dashboard charts."""
    initialize_database(db_path)
    with _database(db_path) as connection:
        rows = connection.execute(
            """SELECT device_topic AS topic, sequence, received_at, temperature,
                      humidity, accel_std_x AS accelStdX, accel_std_y AS accelStdY,
                      accel_std_z AS accelStdZ, model_label AS modelLabel,
                      abnormal_probability AS abnormalProbability, alert
               FROM readings ORDER BY id DESC LIMIT ?""",
            (max(1, min(int(limit), 1000)),),
        ).fetchall()
    return [dict(row) for row in reversed(rows)]


def load_recent_alerts(db_path=DEFAULT_DB_PATH, limit=25):
    """Load persisted alert and recovery events, newest first."""
    initialize_database(db_path)
    with _database(db_path) as connection:
        rows = connection.execute(
            """SELECT device_topic AS topic, occurred_at, event_type, alert,
                      abnormal_probability AS abnormalProbability
               FROM alert_events ORDER BY id DESC LIMIT ?""",
            (max(1, min(int(limit), 1000)),),
        ).fetchall()
    return [dict(row) for row in rows]


def load_device_statuses(db_path=DEFAULT_DB_PATH):
    """Return each device's latest persisted message for live/offline display."""
    initialize_database(db_path)
    with _database(db_path) as connection:
        rows = connection.execute(
            """SELECT r.device_topic AS topic, r.received_at, r.alert,
                      r.sequence, r.model_label AS modelLabel
               FROM readings AS r
               JOIN (
                   SELECT device_topic, MAX(id) AS latest_id
                   FROM readings GROUP BY device_topic
               ) AS latest ON latest.latest_id = r.id
               ORDER BY r.received_at DESC"""
        ).fetchall()
    return [dict(row) for row in rows]
