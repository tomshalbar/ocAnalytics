import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import psycopg
from fastapi.testclient import TestClient

from backend.api import health, routes
from backend.main import app


class HttpBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.start = "2026-09-01T00:00:00Z"
        self.end = "2026-09-02T00:00:00Z"

    @patch.object(routes, "get_db_connection")
    def test_invalid_history_parameters_skip_database(self, connect):
        for overrides, invalid_field in (
            ({"limit": 0}, "limit"),
            ({"limit": 1001}, "limit"),
            ({"offset": -1}, "offset"),
            ({"offset": 100001}, "offset"),
            ({"start": "invalid"}, "start"),
        ):
            with self.subTest(overrides=overrides):
                response = self.client.get(
                    "/locations/42/history",
                    params={"start": self.start, "end": self.end, **overrides},
                )
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json()["detail"][0]["loc"], ["query", invalid_field])
        connect.assert_not_called()

    @patch.object(routes, "get_db_connection")
    def test_history_accepts_maximum_pagination_and_serializes_empty_page(self, connect):
        connection = connect.return_value.__enter__.return_value
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = []

        response = self.client.get(
            "/locations/42/history",
            params={"start": self.start, "end": self.end, "limit": 1000, "offset": 100000},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])
        self.assertEqual(cursor.execute.call_args.args[1][-2:], (1000, 100000))

    @patch.object(routes, "get_db_connection")
    def test_reversed_statistics_range_returns_bad_request(self, connect):
        response = self.client.get(
            "/locations/42/stats", params={"start": self.end, "end": self.start}
        )

        self.assertEqual(response.status_code, 400)
        connect.assert_not_called()

    @patch.object(health, "get_db_connection", side_effect=psycopg.OperationalError("mock failure"))
    def test_health_database_failure_returns_generic_service_unavailable(self, connect):
        with self.assertLogs(health.logger, level="ERROR"):
            response = self.client.get("/health/data")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Database health check unavailable"})
        connect.assert_called_once_with()

    @patch.object(health, "get_db_connection")
    def test_health_includes_exact_threshold_and_excludes_future_collection(self, connect):
        now = datetime(2026, 9, 1, 16, tzinfo=timezone.utc)
        connection = connect.return_value.__enter__.return_value
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = [
            {"LocationId": 42, "runDatetime": datetime(2026, 9, 1, 11, 30)},
            {"LocationId": 43, "runDatetime": datetime(2026, 9, 1, 12, 1)},
        ]

        with patch.dict(health.os.environ, {"RAW_DATA_TIMEZONE": "America/New_York"}):
            with patch.object(health, "datetime") as clock:
                clock.now.return_value = now
                response = self.client.get("/health/data")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "status": "degraded",
            "checked_at": now.isoformat(),
            "latest_collection": "2026-09-01T16:01:00+00:00",
            "total_locations": 2,
            "fresh_locations": 1,
            "stale_locations": 1,
            "freshness_threshold_minutes": 30,
        })

    @patch.object(routes, "get_db_connection")
    def test_nonnumeric_location_id_is_rejected_before_querying(self, connect):
        response = self.client.get("/locations/court-a/latest")

        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"][0]["loc"], ["path", "location_id"])
        connect.assert_not_called()

    @patch.object(routes, "query", return_value=None)
    def test_missing_latest_observation_returns_not_found(self, query):
        response = self.client.get("/locations/42/latest")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Location not found"})
        self.assertEqual(query.call_args.args[1], (42,))

    @patch.object(routes, "query")
    def test_latest_closed_observation_preserves_zero_and_null(self, query):
        collected = datetime(2026, 9, 1, 12, tzinfo=timezone.utc)
        query.return_value = {
            "id": 1,
            "LocationId": 42,
            "FacilityId": 7,
            "CountOfParticipants": None,
            "PercetageCapacity": None,
            "LastCount": 0,
            "IsClosed": True,
            "LastUpdatedDateAndTime": None,
            "runDatetime": collected,
        }

        with patch.object(routes, "datetime") as clock:
            clock.now.return_value = collected
            response = self.client.get("/locations/42/latest")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["LastCount"], 0)
        self.assertIsNone(data["CountOfParticipants"])
        self.assertIsNone(data["LastUpdatedDateAndTime"])
        self.assertTrue(data["IsClosed"])
        self.assertTrue(data["is_stale"])
        self.assertFalse(data["collection_is_stale"])
