import unittest

import pandas as pd

from backend.services.forecasting import pipeline


class ForecastPipelineTests(unittest.TestCase):
    def test_empty_input_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "no readings"):
            pipeline.build_series(pd.DataFrame())

    def test_hourly_series_keeps_last_reading_and_distinguishes_missing_hours(self):
        readings = pd.DataFrame({
            "LastUpdatedDateAndTime": pd.to_datetime([
                "2026-09-01 02:10", "2026-09-01 02:50", "2026-09-01 06:10",
            ]),
            "LastCount": [1, 4, 9],
        })

        result = pipeline.build_series(readings)

        index = pd.date_range("2026-09-01 02:00", periods=5, freq="h", name="timestamp")
        expected = pd.Series([4.0, 0.0, 0.0, float("nan"), 9.0], index=index, name="LastCount")
        pd.testing.assert_series_equal(result, expected)
        pd.testing.assert_index_equal(
            pipeline.future_index(result, 2),
            pd.date_range("2026-09-01 07:00", periods=2, freq="h"),
        )

    def test_postprocess_zeroes_closed_hours_and_orders_bounds(self):
        index = pd.date_range("2026-09-01 04:00", periods=3, freq="h")

        result = pipeline.postprocess(index, [20, -1, 4], [15, -3, 7], [24, -2, 2])

        expected = pd.DataFrame({
            "median": [0.0, 0.0, 4.0],
            "lower": [0.0, 0.0, 4.0],
            "upper": [0.0, 0.0, 4.0],
        }, index=index)
        pd.testing.assert_frame_equal(result, expected)
