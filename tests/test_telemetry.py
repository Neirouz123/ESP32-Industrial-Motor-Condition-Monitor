import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from App.telemetry import add_history_point, is_alerting, is_stale, parse_telemetry

FIXTURES = Path(__file__).parent / "fixtures"


def valid_message(**overrides):
    reading = {
        "temperature": 28.5,
        "humidity": 45,
        "accelStdX": 0.12,
        "accelStdY": 0.08,
        "accelStdZ": 0.21,
        "modelLabel": "normal_motion",
        "abnormalProbability": 0.13,
        "alert": "NORMAL",
    }
    reading.update(overrides)
    return json.dumps(reading)


class ParseTelemetryTests(unittest.TestCase):
    def test_parses_valid_utf8_message_and_attaches_topic(self):
        payload = (FIXTURES / "normal_message.json").read_bytes()
        reading = parse_telemetry(payload, "motor/demo")

        self.assertEqual(reading["topic"], "motor/demo")
        self.assertEqual(reading["temperature"], 28.5)
        self.assertEqual(reading["modelLabel"], "normal_motion")

    def test_rejects_message_missing_required_fields(self):
        with self.assertRaisesRegex(ValueError, "missing fields"):
            parse_telemetry('{"temperature": 25}', "motor/demo")

    def test_rejects_malformed_json(self):
        with self.assertRaisesRegex(ValueError, "invalid JSON"):
            parse_telemetry((FIXTURES / "malformed_message.json").read_bytes(), "motor/demo")

    def test_rejects_probability_outside_zero_to_one(self):
        with self.assertRaisesRegex(ValueError, "abnormalProbability"):
            parse_telemetry(valid_message(abnormalProbability=1.2), "motor/demo")

    def test_rejects_non_finite_sensor_values(self):
        with self.assertRaisesRegex(ValueError, "must be finite"):
            parse_telemetry(valid_message(accelStdX="NaN"), "motor/demo")

    def test_abnormal_model_message_is_preserved_as_an_alert(self):
        reading = parse_telemetry(
            (FIXTURES / "abnormal_message.json").read_bytes(),
            "motor/demo",
        )

        self.assertTrue(is_alerting(reading["alert"]))
        self.assertEqual(reading["modelLabel"], "abnormal_motion")

    def test_normal_alert_is_not_flagged(self):
        self.assertFalse(is_alerting("NORMAL"))


class DeviceHealthTests(unittest.TestCase):
    def test_device_is_stale_without_a_reading(self):
        self.assertTrue(is_stale(None))

    def test_recent_reading_is_live_and_old_reading_is_stale(self):
        now = datetime(2026, 1, 1, 12, 0, 10)

        self.assertFalse(is_stale(now - timedelta(seconds=5), now=now))
        self.assertTrue(is_stale(now - timedelta(seconds=7), now=now))

    def test_new_reading_restores_live_status_after_stale_period(self):
        now = datetime(2026, 1, 1, 12, 0, 10)
        last_received = now - timedelta(seconds=7)

        self.assertTrue(is_stale(last_received, now=now))
        last_received = now
        self.assertFalse(is_stale(last_received, now=now))


class HistoryTests(unittest.TestCase):
    def test_history_keeps_only_the_newest_entries(self):
        now = datetime(2026, 1, 1, 12, 0, 0)
        history = [{"time": str(index)} for index in range(3)]
        reading = parse_telemetry(valid_message(), "motor/demo")

        updated = add_history_point(history, reading, now, limit=3)

        self.assertEqual(len(updated), 3)
        self.assertEqual(updated[-1]["temperature"], 28.5)


if __name__ == "__main__":
    unittest.main()
