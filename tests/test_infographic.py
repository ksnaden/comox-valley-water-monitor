import io
import unittest
from datetime import timedelta
import pandas as pd
from PIL import Image
import data_sources as ds
import infographic as inf

class InfographicTests(unittest.TestCase):
    def setUp(self):
        self.now=pd.Timestamp("2026-12-10 08:10",tz=ds.PT)
        self.start=self.now-timedelta(hours=72)

    def data(self,values):
        return pd.DataFrame({"time":pd.date_range(self.now-timedelta(minutes=5*(len(values)-1)),periods=len(values),freq="5min"),"value":values})

    def test_free_spill_reference_automatically_appears_near_threshold(self):
        ref=[(ds.FREE_SPILL_M,"free spill","#995100")]
        lim,_,visible=inf.chart_extent(self.data([133.542,133.55,133.647]),self.start,self.now,ref,True)
        self.assertFalse(visible)
        self.assertLess(lim[1],ds.FREE_SPILL_M)
        for values in ([135.20,135.23,135.27],[135.24,135.33,135.42]):
            lim,_,visible=inf.chart_extent(self.data(values),self.start,self.now,ref,True)
            self.assertEqual(visible,ref)
            self.assertLessEqual(lim[0],min(values))
            self.assertGreaterEqual(lim[1],max(values))

    def test_tsolum_and_bridge_reference_visibility(self):
        refs=[(level,label,"#995100") for level,label in ds.TSOLUM_RETURN_FLOWS]
        _,_,visible=inf.chart_extent(self.data([20,34,80]),self.start,self.now,refs)
        self.assertFalse(visible)
        lim,_,visible=inf.chart_extent(self.data([20,100,212.738]),self.start,self.now,refs)
        self.assertIn(refs[0],visible)
        self.assertGreaterEqual(lim[1],212.738)
        ref=[(ds.BRIDGE_TEN_YEAR_M,"10-year","#995100")]
        _,_,visible=inf.chart_extent(self.data([1.5,3.7,4.01]),self.start,self.now,ref,True)
        self.assertEqual(visible,ref)

    def test_missing_observations_and_forecasts_still_render_png(self):
        snapshot={"now":self.now,"obs":{},"tides":None,"city":None,"upper":None}
        with Image.open(io.BytesIO(inf.render_png(snapshot))) as im:
            self.assertEqual(im.size,(1600,2510))
            self.assertEqual(im.format,"PNG")
            im.verify()

    def test_compact_display_values(self):
        self.assertEqual(ds.level_difference(133.542,135.330,"free spill"),"1.79 m below free spill")
        self.assertEqual(ds.level_difference(135.25,135.330,"free spill"),"8.0 cm below free spill")
        self.assertEqual(ds.level_difference(135.35,135.330,"free spill"),"2.0 cm above free spill")
        self.assertEqual(ds.daily_rain_label(0,True),"")
        self.assertEqual(ds.daily_rain_label(.2,True),"~<1")
        self.assertEqual(ds.daily_rain_label(50,True),"~50")
