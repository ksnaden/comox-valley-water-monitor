import unittest
from datetime import timedelta
from unittest.mock import patch

import pandas as pd

import data_sources as ds
from watershed_map import watershed_svg


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.now = pd.Timestamp("2026-12-12 16:00", tz=ds.PT)

    def series(self, **values):
        return pd.DataFrame(
            {"time": [pd.Timestamp(t, tz=ds.PT) for t in values], "value": list(values.values())}
        )

    def test_next_high_and_tomorrows_high_are_distinct(self):
        # Morning high has passed. The smaller evening high is still the next event.
        events = self.series(
            **{
                "2026-12-12 02:03": 0.99,
                "2026-12-12 09:40": 4.985,
                "2026-12-12 15:19": 3.77,
                "2026-12-12 18:57": 4.108,
                "2026-12-13 02:37": 1.15,
                "2026-12-13 10:13": 4.976,
                "2026-12-13 16:00": 3.5,
                "2026-12-13 20:00": 4.0,
                "2026-12-14 03:00": 1.3,
            }
        )
        classified = ds.classify_tides(pd.concat([events, events]))
        cards = ds.tide_cards(classified, self.now)
        self.assertEqual([row.value for _, row in cards], [4.108, 1.15, 4.976])
        later = ds.tide_cards(classified, self.now + timedelta(hours=5))
        self.assertEqual(later[0][1].value, 4.976)
        self.assertEqual(later[2][0], "Following high")
        self.assertEqual(later[2][1].value, 4.0)

    def test_no_extremes_across_prediction_outage(self):
        events = self.series(
            **{
                "2026-12-12 02:00": 1.0,
                "2026-12-12 18:00": 5.0,
                "2026-12-12 22:00": 2.0,
            }
        )
        self.assertFalse(ds.classify_tides(events).high.any())

    def test_matching_time_and_shares(self):
        snapshot = {
            "puc2": {
                "discharge": self.series(**{"2026-12-12 15:00": 120.0, "2026-12-12 15:05": 130.0})
            },
            "tso": {
                "discharge": self.series(**{"2026-12-12 15:00": 30.0, "2026-12-12 15:10": 40.0})
            },
            "brn": {"discharge": self.series(**{"2026-12-12 15:00": 10.0})},
        }
        row = ds.matched_flow(snapshot, self.now)
        self.assertEqual((row.value, row.puntledge, row.tsolum), (150.0, 120.0, 30.0))
        self.assertIsNone(ds.matched_flow(snapshot, self.now + timedelta(days=4)))
        snapshot["tso"]["discharge"] = snapshot["tso"]["discharge"].iloc[1:]
        self.assertIsNone(ds.matched_flow(snapshot, self.now))

    def test_cached_reading_label_expiry_and_recovery(self):
        cache = ds.ReadingCache()
        raw = {"cox": {"level": self.series(**{"2026-12-12 15:30": 134.5})}}
        cache.recover(raw, self.now)
        outage = {"cox": {"level": self.series(**{"2026-12-12 15:50": float("nan")})}}
        fallback = cache.recover(outage, self.now)
        _, row = ds.available_measurement(fallback, "cox", self.now)
        self.assertTrue(row.attrs["cached"])
        self.assertEqual(row.value, 134.5)
        self.assertIn("Saved", watershed_svg(fallback, self.now, str))
        self.assertNotIn("cached", cache.recover(raw, self.now)["cox"]["level"].attrs)
        self.assertFalse(cache.recover({"cox": {}}, self.now + timedelta(days=1))["cox"])

    def test_partial_outage_does_not_overwrite_live_fields(self):
        cache = ds.ReadingCache()
        old = self.series(**{"2026-12-12 15:00": 2.5})
        new = self.series(**{"2026-12-12 15:45": 3.0})
        cache.recover({"dove": {"level": old, "discharge": old}}, self.now)
        fields = cache.recover({"dove": {"level": new}}, self.now)["dove"]
        self.assertIs(fields["level"], new)
        self.assertTrue(fields["discharge"].attrs["cached"])
        self.assertEqual(ds.age_label(old.time.iloc[0], self.now), "")
        self.assertEqual(
            ds.age_label(old.time.iloc[0], self.now + timedelta(minutes=45)), "1h 45m old"
        )


class PeakHistoryTests(unittest.TestCase):
    def entry(self, day, peak, **edits):
        row = {
            "STATION_NUMBER": "08HB011",
            "DATA_TYPE_EN": "Discharge",
            "PEAK_CODE_EN": "Maximum",
            "DATE": day,
            "PEAK": peak,
        }
        row.update(edits)
        return {"properties": row}

    def setUp(self):
        self.window = pd.DataFrame(
            {
                "time": pd.date_range("2026-12-10", periods=3, freq="5min", tz=ds.PT),
                "value": [255.0, float("nan"), 80.0],
            }
        )

    def test_station_year_and_measurement_filters(self):
        data = {
            "features": [
                self.entry("2014-12-09T12:25", 327.0, SYMBOL_EN="Estimated"),
                self.entry("2014-12-10T00:00", 200.0),
                self.entry("2021-01-01", 500.0, STATION_NUMBER="08HB006"),
                self.entry("2022-01-01", 4.0, DATA_TYPE_EN="Water Level"),
                self.entry("2023-01-01", 0.0, PEAK_CODE_EN="Minimum"),
                self.entry("2024-01-01", None),
                self.entry("2025-01-01", 255.0),
                self.entry("2026-01-01", 500.0),
            ]
        }
        history = ds.annual_discharge_peaks(data, "08HB011")
        stats = ds.compare_peak(self.window, history)
        self.assertEqual(stats["recent"], 255.0)
        self.assertEqual((stats["years"], stats["higher"], stats["ties"]), (2, 1, 1))
        self.assertEqual(stats["highest"], (pd.Timestamp("2014-12-09").date(), 327.0, True))

    def test_no_observation_or_no_comparable_year(self):
        self.assertIsNone(ds.compare_peak(self.window, []))
        history = [(pd.Timestamp("2026-12-01").date(), 20.0, False)]
        self.assertIsNone(ds.compare_peak(self.window, history))
        self.assertIsNone(ds.compare_peak(self.window.assign(value=float("nan")), history))

    def test_incomplete_history_does_not_produce_rank(self):
        for extra in [{"numberMatched": 2}, {"links": [{"rel": "next"}]}]:
            with self.assertRaises(ValueError):
                ds.annual_discharge_peaks(
                    {"features": [self.entry("2025-01-01", 200.0)], **extra}, "08HB011"
                )

    def test_missing_archive_only_affects_its_station(self):
        def fetch(url, params, **kwargs):
            if params["STATION_NUMBER"] == "08HB006":
                raise ds.requests.Timeout()
            response = unittest.mock.Mock()
            row = self.entry("2025-01-01", 86.800003, STATION_NUMBER=params["STATION_NUMBER"])
            response.json.return_value = {"features": [row]}
            return response

        with patch.object(ds, "get", side_effect=fetch):
            histories = ds.peak_histories()
        self.assertEqual(histories["puc2"], [])
        self.assertEqual(histories["tso"][0][1], 86.8)
        self.assertEqual(len(histories["cru"]), 1)
