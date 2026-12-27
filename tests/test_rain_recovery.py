import unittest
import pandas as pd
import data_sources as ds

class RecoveredRainTests(unittest.TestCase):
    def frame(self,values):
        return pd.DataFrame({"time":pd.date_range("2026-12-26 19:00",periods=len(values),freq="15min",tz=ds.PT),"value":values})
    def test_two_count_recovery_no_double_counting(self):
        frame=self.frame([303,303,301,302,303,304,304])
        gauge=ds.RainGauge(frame)
        result=gauge.between(frame.time.iloc[0],frame.time.iloc[-1])
        self.assertEqual((result.value,result.flagged),(1,True))
        self.assertEqual(ds.rain_series(frame).value.sum(),1)
        # A window starting or ending within the transient dip must be withheld.
        for i in (2,3):
            self.assertIsNone(gauge.between(frame.time.iloc[i],frame.time.iloc[-1]).value)
            self.assertIsNone(gauge.between(frame.time.iloc[0],frame.time.iloc[i]).value)
    def test_unconfirmed_dip_or_reset_rejected(self):
        for values in ([303,303]+[301]*10+[302,303], [303,303,300,302,303,304],
                       [303,302,300,302,303,304],[303,303,301,310,310,310],
                       [303,303,301,301,301,301]):
            frame=self.frame(values)
            self.assertIsNone(ds.RainGauge(frame).between(frame.time.iloc[0],frame.time.iloc[-1]).value)
        frame=self.frame([303,303,301,302,303,304]).drop(index=3)
        self.assertIsNone(ds.RainGauge(frame).between(frame.time.iloc[0],frame.time.iloc[-1]).value)
    def test_bounded_oscillation_over_several_samples(self):
        f=self.frame([290,289,290,289,289,288,289,288,289,290,291])
        total=ds.RainGauge(f).between(f.time.iloc[0],f.time.iloc[-1])
        self.assertEqual((total.value,total.flagged),(1,True))
        self.assertEqual(ds.rain_series(f).value.sum(),1)
    def test_one_interval_recovery(self):
        frame=self.frame([303,303,301,303,304])
        result=ds.RainGauge(frame).between(frame.time.iloc[0],frame.time.iloc[-1])
        self.assertEqual((result.value,result.flagged),(1,True))
