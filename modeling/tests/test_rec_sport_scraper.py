import json
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import call, patch

import requests

from modeling.src.scrapers import rec_sport_scraper as scraper


class RecSportScraperTests(unittest.TestCase):
    url = "https://example.invalid/occupancy"

    @patch.object(scraper.time, "sleep")
    @patch.object(scraper.requests, "get")
    def test_timeout_then_success_parses_source_fields(self, get, sleep):
        row = {
            "LocationId": 42,
            "FacilityId": 7,
            "CountOfParticipants": 0,
            "PercetageCapacity": 0,
            "LastCount": 0,
            "IsClosed": True,
            "LastUpdatedDateAndTime": "2026-09-01T12:00:00",
        }
        response = SimpleNamespace(
            status_code=200,
            text=json.dumps([{**row, "ignored": "extra field"}]),
        )
        get.side_effect = [requests.exceptions.Timeout("mock timeout"), response]
        collected_at = datetime(2026, 9, 1, 16)

        with patch.object(scraper, "datetime") as clock, patch("builtins.print"):
            clock.now.return_value = collected_at
            result = scraper.scrape_data(3, 2, self.url)

        self.assertEqual(get.call_args_list, [call(self.url, timeout=15)] * 2)
        sleep.assert_called_once_with(2)
        self.assertEqual(result.to_dict("records"), [{**row, "runDatetime": collected_at}])

    @patch.object(scraper.time, "sleep")
    @patch.object(scraper.requests, "get", side_effect=requests.exceptions.Timeout("mock timeout"))
    def test_exhausted_timeouts_return_no_readings(self, get, sleep):
        with patch("builtins.print"):
            self.assertIsNone(scraper.scrape_data(3, 2, self.url))

        self.assertEqual(get.call_args_list, [call(self.url, timeout=15)] * 3)
        self.assertEqual(sleep.call_args_list, [call(2)] * 2)
