import unittest
from unittest.mock import call, patch

from cachetools import TTLCache

from backend.services.forecasting import services
from backend.services.forecasting.config import CACHE_MAX_ITEMS, CACHE_TTL_SECONDS


class ForecastCacheTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        cache = TTLCache(
            maxsize=CACHE_MAX_ITEMS, ttl=CACHE_TTL_SECONDS, timer=lambda: self.now
        )
        self.enterContext(patch.object(services, "cache", cache))
        self.compute = self.enterContext(patch.object(services, "_compute"))

    def test_cache_separates_location_and_requested_hours(self):
        first = {"used_fallback": False, "forecast": [1]}
        other_hours = {"used_fallback": False, "forecast": [2]}
        other_location = {"used_fallback": False, "forecast": [3]}
        self.compute.side_effect = [first, other_hours, other_location]

        self.assertEqual(services.get_forecast(42, 12), first)
        self.assertEqual(services.get_forecast(42, 24), other_hours)
        self.assertEqual(services.get_forecast(43, 12), other_location)
        self.assertEqual(services.get_forecast(42, 12), first)
        self.assertEqual(
            self.compute.call_args_list, [call(42, 12), call(42, 24), call(43, 12)]
        )

    def test_expired_result_is_recomputed_at_ttl_boundary(self):
        first = {"used_fallback": False, "forecast": [1]}
        refreshed = {"used_fallback": False, "forecast": [2]}
        self.compute.side_effect = [first, refreshed]

        self.assertEqual(services.get_forecast(42, 24), first)
        self.now = CACHE_TTL_SECONDS - 1
        self.assertEqual(services.get_forecast(42, 24), first)
        self.now = CACHE_TTL_SECONDS
        self.assertEqual(services.get_forecast(42, 24), refreshed)
        self.assertEqual(self.compute.call_args_list, [call(42, 24), call(42, 24)])

    def test_fallback_is_retried_and_recovered_result_is_cached(self):
        fallback = {"used_fallback": True, "forecast": [1]}
        recovered = {"used_fallback": False, "forecast": [2]}
        self.compute.side_effect = [fallback, recovered]

        self.assertEqual(services.get_forecast(42, 24), fallback)
        self.assertEqual(services.get_forecast(42, 24), recovered)
        self.assertEqual(services.get_forecast(42, 24), recovered)
        self.assertEqual(self.compute.call_args_list, [call(42, 24), call(42, 24)])
