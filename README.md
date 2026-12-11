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

Observation histories: 12, 24, 48 and 168 hours, ending at each station's latest valid observation. Pacific Time (UTC-7) as labelled by current BC Hydro PCT feeds. Gaps are not filled. Rainfall totals are suppressed when coverage is incomplete or the counter resets. Automatic refresh while the app is open; shared cache TTLs of 15 minutes (hydro), one hour (weather), six hours (tides).

## Limitations
Automated provisional measurements and forecasts may be inaccurate or delayed. The app labels source failures and stale observations; thresholds are not warnings. Courtenay weather is a point forecast, not a watershed-wide precipitation forecast. The seven-day forecast and continuous tide predictions are subject to source coverage. Current integrations require live smoke testing on Streamlit; synthetic parser regression tests do not verify live endpoints. No operational flood decisions should rely on this dashboard alone.

Review the applicable CHS licence (https://www.tides.gc.ca/en/licence-agreement), BC Hydro terms and Open-Meteo terms before public deployment. 

## Version 2: optional observation archive

The app still reads current BC Hydro feeds. It can also merge timestamped readings from monthly CSV files on the separate `data-history` branch (`history/<station>/YYYY-MM.csv`). The most recent valid reading wins for duplicate timestamps. Missing intervals are not fabricated.

The hourly GitHub Actions workflow and collector are installed but **disabled by default**. BC Hydro's site terms restrict republication of its materials. Confirm that storing and republishing these numerical readings in a public archive is permitted before enabling the workflow. See https://www.bchydro.com/siteinfo/legal.html.

After permission is confirmed, set the repository Actions variable `HYDRO_ARCHIVE_PERMISSION` to `confirmed` (Settings > Secrets and variables > Actions > Variables), then manually run **Archive station readings** from Actions. Verify a successful run and the CSVs on the data-history branch. The scheduled job runs at minute 23 hourly, subject to GitHub scheduling and outages. A complete seven-day rolling rainfall total requires 673 valid consecutive 15-minute readings with no reset. A four-day feed plus three additional days may suffice, but only if coverage is continuous. Older readings are retained for potential future long-range charts. No collection or public archive is active until authorized and verified.

Weather forecast uses Courtenay only; trace precipitation is shown as less than 1 mm. Water elevations retain precision because flood reference comparisons depend on centimetres.
