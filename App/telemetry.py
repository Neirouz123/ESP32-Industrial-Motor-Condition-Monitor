"""Validation and small pure helpers for incoming MQTT telemetry."""

import json
import math
from datetime import datetime


REQUIRED_FIELDS = (
    "temperature",
    "humidity",
    "accelStdX",
    "accelStdY",
    "accelStdZ",
    "modelLabel",
    "abnormalProbability",
    "alert",
)
NUMERIC_FIELDS = (
    "temperature",
    "humidity",
    "accelStdX",
    "accelStdY",
    "accelStdZ",
    "abnormalProbability",
)
VALID_MODEL_LABELS = {"normal_motion", "abnormal_motion"}


def parse_telemetry(payload, topic):
    """Decode and validate a telemetry payload, returning a normalized reading."""
    if isinstance(payload, bytes):
        try:
            payload = payload.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError("payload is not valid UTF-8") from error
    if not isinstance(payload, str):
        raise ValueError("payload must be text or UTF-8 bytes")

    try:
        reading = json.loads(payload)
    except json.JSONDecodeError as error:
        raise ValueError(f"invalid JSON: {error.msg}") from error
    if not isinstance(reading, dict):
        raise ValueError("JSON payload must be an object")

    missing = [field for field in REQUIRED_FIELDS if field not in reading]
    if missing:
        raise ValueError("message is missing fields: " + ", ".join(missing))

    for field in NUMERIC_FIELDS:
        value = reading[field]
        if isinstance(value, bool):
            raise ValueError(f"{field} must be numeric")
        try:
            value = float(value)
        except (TypeError, ValueError) as error:
            raise ValueError(f"{field} must be numeric") from error
        if not math.isfinite(value):
            raise ValueError(f"{field} must be finite")
        reading[field] = value

    if not 0 <= reading["humidity"] <= 100:
        raise ValueError("humidity must be between 0 and 100")
    if not 0 <= reading["abnormalProbability"] <= 1:
        raise ValueError("abnormalProbability must be between 0 and 1")
    if any(reading[field] < 0 for field in ("accelStdX", "accelStdY", "accelStdZ")):
        raise ValueError("acceleration standard deviations cannot be negative")
    if reading["modelLabel"] not in VALID_MODEL_LABELS:
        raise ValueError("modelLabel is not a recognized class")
    if not isinstance(reading["alert"], str):
        raise ValueError("alert must be text")

    reading["topic"] = topic
    return reading


def add_history_point(history, reading, received_at, limit=60):
    """Return bounded chart history with the newest reading appended."""
    if limit < 1:
        raise ValueError("history limit must be positive")
    point = {
        "time": received_at.strftime("%H:%M:%S"),
        "temperature": reading["temperature"],
        "abnormalProbability": reading["abnormalProbability"],
    }
    return (history + [point])[-limit:]


def is_stale(last_received, now=None, timeout_seconds=6):
    """Report whether the device has not sent a reading within the timeout."""
    if last_received is None:
        return True
    now = now or datetime.now()
    return (now - last_received).total_seconds() > timeout_seconds


def is_alerting(alert):
    """Return whether an alert value represents any non-normal condition."""
    return alert != "NORMAL"
