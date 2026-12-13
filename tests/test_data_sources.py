import unittest
from datetime import datetime, timedelta

import pandas as pd

from data_sources import (
    PT,
    RainGauge,
    add_plot_gaps,
    available_measurement,
    change_since,
    comparable_discharge,
    field_series,
    parse_hydro,
    parse_hydro_fields,
    rain_recent_valid,
    rain_series,
    rain_total,
    rain_total_info,
    reading_age,
)


class DataTests(unittest.TestCase):
    def test_measurements_keep_their_own_latest_timestamp(self):
        raw = (
            "(PCT)\n"
            "2026/12/10 23:10:00                        217.907                              \n"
            "2026/12/10 23:00:00                        216.773               8.4            \n"
            "2026/12/10 22:50:00         122.293            217.000                         \n"
            "2026/12/10 23:00:00         122.300                                           \n"
        )
        frame = parse_hydro_fields(raw, "pud2")
        self.assertTrue(frame.time.is_monotonic_increasing)
        self.assertEqual(len(frame), 3)
        self.assertEqual(frame.iloc[1].water_temperature, 8.4)
        self.assertAlmostEqual(frame.iloc[1].level, 122.300)
        self.assertEqual(frame.iloc[1].discharge, 216.773)
        self.assertTrue(pd.isna(frame.iloc[-1].water_temperature))
        snapshot = {"pud2": {field: field_series(frame, field) for field in frame.columns[1:]}}
        now = pd.Timestamp("2026-12-10 23:12", tz=PT)
        self.assertEqual(available_measurement(snapshot, "pud2", now)[1].time.minute, 10)
        self.assertEqual(
            available_measurement(snapshot, "pud2", now, "water_temperature")[1].time.minute, 0
        )
        self.assertEqual(
            available_measurement(snapshot, "pud2", now, "air_temperature"), (None, None)
        )
        self.assertEqual(
            available_measurement(snapshot, "pud2", now - pd.Timedelta(hours=1)), (None, None)
        )

    def test_source_offsets_and_pacific_display(self):
        line = "\n2026/12/10 17:45:00         134.546\n"
        standard = parse_hydro("(PST)" + line, "cox").time.iloc[0]
        daylight = parse_hydro("(PDT)" + line, "cox").time.iloc[0]
        permanent = parse_hydro("(PCT)" + line, "cox").time.iloc[0]
        self.assertEqual(standard.hour, 18)
        self.assertEqual(standard.tz_convert("UTC").hour, 1)
        self.assertEqual(daylight, permanent)
        self.assertEqual(permanent.tz_convert("UTC").hour, 0)
        with self.assertRaises(ValueError):
            parse_hydro("(LOCAL)" + line, "cox")

    def test_combined_flow_requires_both_gauges_at_the_same_instant(self):
        time = pd.date_range("2026-12-10", periods=5, freq="5min", tz=PT)
        puntledge = pd.DataFrame(
            {"time": time[[0, 1, 2, 3]], "value": [100.0, float("nan"), 110.0, 120.0]}
        )
        tsolum = pd.DataFrame({"time": time[[0, 1, 3, 4]], "value": [20.0, 22.0, 30.0, 31.0]})
        combined = comparable_discharge(puntledge, tsolum)
        self.assertEqual(combined.value.tolist(), [120.0, 150.0])
        self.assertEqual(combined.time.tolist(), [time[0], time[3]])

    def test_reading_age_and_change_window(self):
        now = pd.Timestamp("2026-12-10 23:15", tz=PT)
        self.assertEqual(
            reading_age(now - timedelta(minutes=95), now), "Last reading 1 hour 35 minutes ago"
        )
        self.assertEqual(
            reading_age(now - timedelta(hours=25), now), "Last reading yesterday at 10:15 PM PT"
        )
        time = [now - timedelta(hours=1, minutes=3), now]
        frame = pd.DataFrame({"time": time, "value": [9.0, 10.0]})
        self.assertEqual(change_since(frame, latest_row := frame.iloc[-1], 1, 5), (1.0, False))
        self.assertIsNone(change_since(frame, latest_row, 1, 2))

    def test_plot_gaps_preserve_off_grid_readings(self):
        start = pd.Timestamp("2026-12-10 23:00", tz=PT)
        times = [start, start + timedelta(minutes=4), start + timedelta(minutes=14)]
        frame = pd.DataFrame({"time": times, "value": [1.0, 2.0, 3.0]})
        plotted = add_plot_gaps(frame, 5)
        self.assertEqual(plotted.dropna(subset=["value"]).time.tolist(), times)
        self.assertEqual(
            plotted[plotted.value.isna()].time.tolist(), [start + timedelta(minutes=9)]
        )

    def test_blank_stage_discharge(self):
        raw = "(PCT)\n2026/12/10 18:10:00                        253.540\n2026/12/10 17:50:00         21.356            248.000\n"
        df = parse_hydro(raw, "puc2")
        self.assertEqual(df.value.tolist(), [248.0, 253.54])

    def test_rain_column(self):
        raw = "(PCT)\n2026/12/10 17:30:00          919                6.1\n"
        self.assertEqual(parse_hydro(raw, "cmx").value.iloc[0], 919)

    def test_level_column(self):
        raw = "(PCT)\n2026/12/10 17:45:00         134.546\n"
        self.assertAlmostEqual(parse_hydro(raw, "cox").value.iloc[0], 134.546)

    def test_rain_coverage(self):
        times = pd.date_range(datetime(2026, 12, 9, tzinfo=PT), periods=97, freq="15min")
        df = pd.DataFrame({"time": times, "value": range(97)})
        self.assertEqual(rain_total(df, 24), 96)
        self.assertEqual(rain_total_info(df.drop(index=50), 24), (96, True))
        self.assertIsNone(rain_total(df.drop(index=0), 24))
        self.assertIsNone(rain_total(df.drop(index=range(40, 50)), 24))
        self.assertIsNone(rain_total(df, 48))
        self.assertTrue(pd.isna(rain_series(df.drop(index=50)).loc[51, "value"]))

    def test_one_mm_correction(self):
        times = pd.date_range(datetime(2026, 12, 9, tzinfo=PT), periods=97, freq="15min")
        df = pd.DataFrame({"time": times, "value": range(800, 897)})
        df.loc[50, "value"] = 848
        self.assertEqual(rain_total_info(df, 24), (96, True))

    def test_latest_invalid_endpoint(self):
        times = pd.date_range(datetime(2026, 12, 9, tzinfo=PT), periods=98, freq="15min")
        df = pd.DataFrame({"time": times, "value": range(800, 898)})
        df.loc[97, "value"] = 0
        self.assertIsNone(rain_total(df, 24))
        self.assertEqual(rain_recent_valid(df, 24), (96, times[96], False))

    def test_reset(self):
        times = pd.date_range(datetime(2026, 12, 9, tzinfo=PT), periods=97, freq="15min")
        df = pd.DataFrame({"time": times, "value": range(97)})
        df.loc[50, "value"] = 0
        self.assertIsNone(rain_total(df, 24))


class RainGaugeTests(unittest.TestCase):
    def setUp(self):
        # Synthetic readings following the CMX interruption pattern.
        self.t = pd.date_range("2026-12-05 00:00", "2026-12-18 10:00", freq="15min", tz=PT)
        self.dip = pd.Timestamp("2026-12-11 09:30", tz=PT)
        self.end = pd.Timestamp("2026-12-12 15:30", tz=PT)
        self.step = pd.Timedelta(minutes=15)
        v = pd.Series(775.0, index=self.t)
        v.loc["2026-12-09 00:00":"2026-12-09 22:00"] = range(776, 865)
        v.loc["2026-12-09 22:15":"2026-12-10 00:00"] = 865
        v.loc["2026-12-10 00:15":"2026-12-10 13:15"] = range(866, 919)
        v.loc["2026-12-10 13:30":] = 918
        for hour in ("17:30", "20:00", "20:30", "21:15", "23:15"):
            v.loc["2026-12-10 " + hour] = 919
        v.loc["2026-12-11 00:30":] = 919
        v.loc[self.dip] = 7
        v.loc[self.dip + self.step :] = 152
        self.df = v.rename_axis("time").rename("value").reset_index()

    def test_rolling_and_daily_totals_share_interruption_status(self):
        gauge = RainGauge(self.df[self.df.time <= self.end])
        for hours, amount, dips in [(24, 0, ()), (48, 1, (self.dip,)), (168, 144, (self.dip,))]:
            total, stamp = gauge.recent(hours)
            self.assertEqual((total.value, stamp, total.interruptions), (amount, self.end, dips))
        midnight = self.dip.normalize()
        before = gauge.between(midnight - timedelta(days=1), midnight)
        after = gauge.between(midnight, midnight + timedelta(days=1))
        self.assertEqual((before.value, before.flagged, before.interruptions), (53, True, ()))
        self.assertEqual((after.value, after.interruptions), (1, (self.dip,)))
        later = RainGauge(self.df[self.df.time <= self.end + timedelta(hours=2)])
        self.assertEqual(later.recent(48)[0].value, 0)
        self.assertEqual(later.recent(48)[0].interruptions, (self.dip,))

    def test_rolling_boundaries_never_count_refill(self):
        for hours in (24, 48, 168):
            end = self.dip + timedelta(hours=hours)
            frame = self.df[self.df.time <= end]
            self.assertIsNone(rain_total(frame, hours))
            self.assertEqual(rain_recent_valid(frame, hours), (0, end - self.step, True))
            # The original drop can disappear from the feed before the jump.
            self.assertIsNone(rain_total(frame[frame.time >= self.dip], hours))
            next_window = RainGauge(self.df[self.df.time <= end + self.step])
            total, stamp = next_window.recent(hours)
            self.assertEqual((total.value, total.interruptions, stamp), (0, (), end + self.step))
        series = rain_series(self.df)
        self.assertTrue(
            series.loc[series.time.between(self.dip, self.dip + self.step), "value"].isna().all()
        )

    def test_unconfirmed_reset_and_missing_coverage(self):
        gauge = RainGauge(self.df)
        self.assertIsNone(gauge.between(self.dip - self.step, self.dip + self.step).value)
        self.assertIsNone(gauge.between(self.dip.normalize(), self.dip).value)
        for frame in (
            self.df[self.df.time <= self.dip + self.step * 2],
            self.df[self.df.time != self.dip + self.step],
            self.df[
                ~self.df.time.between(self.dip + timedelta(hours=1), self.dip + timedelta(hours=4))
            ],
        ):
            self.assertIsNone(
                RainGauge(frame).between(self.dip.normalize(), frame.time.iloc[-1]).value
            )

    def test_rain_after_reset_and_unexplained_jumps(self):
        frame = self.df.copy()
        frame.loc[frame.time >= self.end, "value"] += 4
        total = RainGauge(frame).between(self.dip.normalize(), self.end)
        self.assertEqual((total.value, total.interruptions), (5, (self.dip,)))
        for values in ([50, 51, 196, 196], [50, 49, 48, 51], [50, 51, 47, 51]):
            counter = pd.DataFrame({"time": self.t[:4], "value": values})
            self.assertIsNone(RainGauge(counter).between(self.t[0], self.t[3]).value)

    def test_repeated_oscillations_do_not_add_rain(self):
        frame = pd.DataFrame(
            {"time": self.t[:9], "value": [918, 919, 918, 919, 918, 919, 918, 919, 920]}
        )
        self.assertEqual(RainGauge(frame).between(self.t[0], self.t[8]).value, 2)
        self.assertEqual(rain_series(frame).value.sum(), 2)


if __name__ == "__main__":
    unittest.main()
