import unittest
from datetime import datetime, timedelta
import pandas as pd
from data_sources import parse_hydro, rain_total, rain_total_info, rain_recent_valid, rain_series, PT

class DataTests(unittest.TestCase):
    def test_blank_stage_discharge(self):
        raw = "(PCT)\n2026/12/10 18:10:00                        253.540\n2026/12/10 17:50:00         21.356            248.000\n"
        df = parse_hydro(raw, "puc2")
        self.assertEqual(df.value.tolist(), [248.0, 253.54])

    def test_rain_column(self):
        raw = "(PCT)\n2026/12/10 17:30:00          919                6.1\n"
        self.assertEqual(parse_hydro(raw, "cmx").value.iloc[0],919)

    def test_level_column(self):
        raw = "(PCT)\n2026/12/10 17:45:00         134.546\n"
        self.assertAlmostEqual(parse_hydro(raw, "cox").value.iloc[0],134.546)

    def test_rain_coverage(self):
        times=pd.date_range(datetime(2026,12,9,tzinfo=PT),periods=97,freq="15min")
        df=pd.DataFrame({"time":times,"value":range(97)})
        self.assertEqual(rain_total(df,24),96)
        self.assertEqual(rain_total_info(df.drop(index=50),24),(96,True))
        self.assertIsNone(rain_total(df.drop(index=0),24))
        self.assertIsNone(rain_total(df.drop(index=range(40,50)),24))
        self.assertIsNone(rain_total(df,48))
        self.assertTrue(pd.isna(rain_series(df.drop(index=50)).loc[51,"value"]))

    def test_one_mm_correction(self):
        times=pd.date_range(datetime(2026,12,9,tzinfo=PT),periods=97,freq="15min")
        df=pd.DataFrame({"time":times,"value":range(800,897)})
        df.loc[50,"value"]=848
        self.assertEqual(rain_total_info(df,24),(96,True))

    def test_latest_invalid_endpoint(self):
        times=pd.date_range(datetime(2026,12,9,tzinfo=PT),periods=98,freq="15min")
        df=pd.DataFrame({"time":times,"value":range(800,898)})
        df.loc[97,"value"]=0
        self.assertIsNone(rain_total(df,24))
        self.assertEqual(rain_recent_valid(df,24),(96,times[96],False))

    def test_reset(self):
        times=pd.date_range(datetime(2026,12,9,tzinfo=PT),periods=97,freq="15min")
        df=pd.DataFrame({"time":times,"value":range(97)})
        df.loc[50,"value"]=0
        self.assertIsNone(rain_total(df,24))

if __name__ == "__main__":
    unittest.main()
