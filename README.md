# Comox Valley Water Monitor

Independent public-interest dashboard by Cumberland Matters. Not an official flood warning, navigation service or hydrological forecast.

## Deploy
In Streamlit Community Cloud, choose **Deploy a public app from GitHub**:
- Repository: `ksnaden/comox-valley-water-monitor`
- Branch: `main`
- Main file: `app.py`
- App URL suggestion: `comox-valley-water` (if available)

No API keys are configured. Free API access is intended for qualifying non-commercial use; check current provider terms before launch or monetization.

## Local development
```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests
streamlit run app.py
```

## Data
- BC Hydro / Water Survey of Canada: https://www.bchydro.com/info/res_hydromet/
- Canadian Hydrographic Service IWLS: https://www.tides.gc.ca/en/web-services-offered-canadian-hydrographic-service ; station 07965, predicted tides relative to chart datum.
- Open-Meteo: https://open-meteo.com/en/docs ; modelled conditions and forecasts, not measured rainfall.
- Emergency notices: https://www.comoxvalleyrd.ca/eoc

River and reservoir charts show 72 hours. BC Hydro timestamps are converted from their explicitly labelled source offsets to current BC Pacific Time (UTC−7). The Dove Creek feed supplies UTC directly. Gaps are shown as gaps and each measurement has its own timestamp. Rainfall continues to use validated rolling totals from the cumulative gauge. Shared cache TTLs are 15 minutes for observations, one hour for weather and six hours for tides.

## Watershed expansion

- BC Hydro / Water Survey of Canada supplies Browns River (BRN / 08HB025), Cruickshank River (CRU / 08HB074), both Puntledge gauges, Tsolum, and Goose Spit 2 (CGS2 / 08HBX87). Comox Dam Forebay also supplies air temperature. Additional measurements are read from the same cached file as their station's primary reading.
- [Water Survey of Canada GeoMet](https://api.weather.gc.ca/collections/hydrometric-realtime) supplies Dove Creek near the mouth (08HB075). The station selector links to federal historical records for the supported river gauges.
- The Courtenay River estimate adds only lower Puntledge and Tsolum flow readings with an exact time match. It does not adjust for travel time or local runoff below the gauges. The lower Puntledge gauge already includes Browns River.
- Cruickshank is one contributor to Comox Lake. The CVRD study describes historical, back-calculated total lake inflow supplied by BC Hydro, but we did not identify a public live series. The below-diversion gauge is downstream of the diversion dam on the river route, and the public [BC Hydro dam-discharge page](https://www.bchydro.com/energy-in-bc/operations/transmission-reservoir-data/reservoir-discharges/comox-dam.html) describes projected discharge.
- The harbour overview uses the Goose Spit 2 auxiliary gauge (CGS2 / 08HBX87). The station selector also offers the primary gauge (CGS / 08HB087), which Water Survey of Canada lists with an assumed datum. Both are shown in their reported reference systems. The app keeps them separate from CHS 07965 predictions until an appropriate tie to chart datum is documented.
- The schematic uses the [CVRD Courtenay River Fluvial Modelling report](https://www.comoxvalleyrd.ca/sites/default/files/2023-01/Appendix%20D%20TM3B%20Courtenay%20River%20Fluvial%20Modelling%2020210423_compressed.pdf) (Figures 1 and 2) and the [CVRD watershed materials](https://www.comoxvalleyrd.ca/watershed) for the Perseverance Creek branch. Figure 1 and the station table identify Browns River as 08HB025.

## Limitations
Automated provisional measurements and forecasts may be inaccurate or delayed. The app labels source failures and stale observations; thresholds are not warnings. Courtenay weather is a point forecast, not a watershed-wide precipitation forecast. The seven-day forecast and continuous tide predictions are subject to source coverage. Current integrations require live smoke testing on Streamlit; synthetic parser regression tests do not verify live endpoints. No operational flood decisions should rely on this dashboard alone.

Review the applicable CHS licence (https://www.tides.gc.ca/en/licence-agreement), BC Hydro terms and Open-Meteo terms before public deployment. 

## Version 2: optional observation archive

The app still reads current BC Hydro feeds. It can also merge timestamped readings from monthly CSV files on the separate `data-history` branch (`history/<station>/YYYY-MM.csv`). The most recent valid reading wins for duplicate timestamps. Missing intervals are not fabricated.

The hourly GitHub Actions workflow and collector are installed but **disabled by default**. BC Hydro's site terms restrict republication of its materials. Confirm that storing and republishing these numerical readings in a public archive is permitted before enabling the workflow. See https://www.bchydro.com/siteinfo/legal.html.

After permission is confirmed, set the repository Actions variable `HYDRO_ARCHIVE_PERMISSION` to `confirmed` (Settings > Secrets and variables > Actions > Variables), then manually run **Archive station readings** from Actions. Verify a successful run and the CSVs on the data-history branch. The scheduled job runs at minute 23 hourly, subject to GitHub scheduling and outages. A complete seven-day rolling rainfall total requires 673 valid consecutive 15-minute readings with no reset. A four-day feed plus three additional days may suffice, but only if coverage is continuous. Older readings are retained for potential future long-range charts. No collection or public archive is active until authorized and verified.

Weather forecast uses Courtenay only; trace precipitation is shown as less than 1 mm. Water elevations retain precision because flood reference comparisons depend on centimetres.
