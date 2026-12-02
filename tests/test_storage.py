import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from App.storage import (
    initialize_database,
    load_device_statuses,
    load_recent_alerts,
    load_recent_readings,
    save_reading,
)
from App.telemetry import parse_telemetry


FIXTURES = Path(__file__).parent / "fixtures"


def read_fixture(name):
    return (FIXTURES / name).read_bytes()


class SQLiteStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "telemetry.sqlite3"
        initialize_database(self.db_path)
        self.start = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_valid_mqtt_fixture_is_stored_and_survives_reopen(self):
        reading = parse_telemetry(read_fixture("normal_message.json"), "motor/unit-a")
        save_reading(reading, self.start, self.db_path)

        # Reinitialize to model the app starting again against the same database.
        initialize_database(self.db_path)
        history = load_recent_readings(self.db_path)

        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["topic"], "motor/unit-a")
        self.assertEqual(history[0]["sequence"], 42)
        self.assertEqual(history[0]["temperature"], 28.5)

    def test_alert_events_are_recorded_once_and_cleared_on_recovery(self):
        abnormal = parse_telemetry(read_fixture("abnormal_message.json"), "motor/unit-a")
        normal = parse_telemetry(read_fixture("normal_message.json"), "motor/unit-a")
        save_reading(abnormal, self.start, self.db_path)
        save_reading(abnormal, self.start + timedelta(seconds=1), self.db_path)
        save_reading(normal, self.start + timedelta(seconds=2), self.db_path)

        events = load_recent_alerts(self.db_path)

        self.assertEqual([event["event_type"] for event in events], ["CLEARED", "ALERT"])
        self.assertEqual(events[0]["alert"], "ABNORMAL_MOTION")
        self.assertEqual(events[1]["alert"], "ABNORMAL_MOTION")

    def test_device_status_uses_latest_message_after_restart(self):
        normal = parse_telemetry(read_fixture("normal_message.json"), "motor/unit-a")
        abnormal = parse_telemetry(read_fixture("abnormal_message.json"), "motor/unit-b")
        save_reading(normal, self.start, self.db_path)
        save_reading(abnormal, self.start + timedelta(seconds=5), self.db_path)

        statuses = load_device_statuses(self.db_path)

        self.assertEqual(statuses[0]["topic"], "motor/unit-b")
        self.assertEqual(statuses[0]["modelLabel"], "abnormal_motion")
        self.assertEqual(len(statuses), 2)

    def test_bad_mqtt_fixture_is_rejected_before_storage(self):
        with self.assertRaises(ValueError):
            parse_telemetry(read_fixture("malformed_message.json"), "motor/unit-a")
        self.assertEqual(load_recent_readings(self.db_path), [])


if __name__ == "__main__":
    unittest.main()
