# Comox Valley Water Monitor

**[Open the live dashboard](https://comoxvalleywater.streamlit.app/)** · [How the readings work](docs/methodology.md) · [Version 1.0.0](https://github.com/ksnaden/comox-valley-water-monitor/releases/tag/v1.0.0)

Follow water through the Comox Valley, from the upper watershed and Comox Lake to the Courtenay River and Comox Harbour. An independent project by Kevin Snaden of [Cumberland Matters](https://www.cumberlandmatters.com/).

## What you can see

- **At a glance** — Check Comox Lake elevation, the water level at 5th Street Bridge, estimated river flow and the next predicted high tide.
- **Watershed overview** — Select a gauge on the diagram to jump to its chart. Compare 72 hours of river and lake observations and see how recent peaks compare with past years.
- **Rainfall and weather** — See how much precipitation the Comox Dam gauge recorded over 24 hours, 48 hours and seven days. Compare the forecasts for Courtenay and the upper watershed.
- **Harbour and tides** — See the observed Goose Spit water level and the tide predictions for Comox. The two use different height references.

Select a photo to see a larger view of the area. The photographs show local landmarks at different times and may be taken away from the gauge. Use the time beside each reading to check how recent it is.

**For official alerts**, check [CVRD emergency updates](https://www.comoxvalleyrd.ca/eoc), [Environment Canada weather alerts](https://weather.gc.ca/index_e.html?alertTableFilterProv=BC&center=49.684%2C-124.990&layers=alert&zoom=3) and [BC River Forecast Centre advisories](https://bcrfc.env.gov.bc.ca/warnings/). This dashboard provides local context only. It does not issue flood warnings or provide navigation guidance.

## Reading the dashboard

Times are Pacific. Each station shows its own observation time. The banner shows the newest reading across stations. The dashboard checks for new observations every 15 minutes while open. Sources can lag and providers may revise readings.

| What you see | What it means |
| --- | --- |
| A break in a line | Readings are missing for that interval. |
| Saved | The latest request lacked this measurement. The dashboard is showing the last available series, up to 24 hours old. |
| As of | A more recent rainfall window failed a check. The timestamp shows when the displayed window ends. |
| ~ on a rainfall total | The gauge appears to have reset briefly. The estimate omits the interruption. |
| × on the daily rainfall chart | A total could not be calculated. A measured dry day shows 0. |

## Data sources

| Source | Contribution |
| --- | --- |
| [BC Hydro hydrometric network](https://www.bchydro.com/info/res_hydromet/) | Reservoir, river and harbour gauges, Comox Dam precipitation and temperature |
| [Water Survey of Canada](https://api.weather.gc.ca/collections/hydrometric-realtime) and [HYDAT](https://api.weather.gc.ca/collections/hydrometric-annual-peaks?lang=en) | Dove Creek observations and historical annual peak flows |
| [Canadian Hydrographic Service](https://www.tides.gc.ca/en/web-services-offered-canadian-hydrographic-service) | Predicted tides for Comox, station 07965 |
| [Open-Meteo](https://open-meteo.com/en/docs) | Modelled weather, precipitation and freezing levels |

The [methodology guide](docs/methodology.md) explains the station choices, calculations, data checks, limitations and optional archive.

## Run locally

From the repository folder, use Python 3.11 or 3.12 in a virtual environment. The dashboard requires no API keys.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests
python -m streamlit run app.py
```

Streamlit Community Cloud runs [app.py](app.py) from `main`. [data_sources.py](data_sources.py) handles the feeds and calculations, [watershed_map.py](watershed_map.py) draws the diagram and [dashboard.css](assets/dashboard.css) styles the dashboard. The optional collector runs separately and requires permission before use.

### Shareable infographic
The download link at the bottom of the live dashboard renders a PNG using the same observation snapshot and cached tide/weather forecasts. River and reservoir trends cover the past 72 hours; local, labelled vertical scales expand automatically and nearby reference lines appear when relevant. Rainfall uses the shared checked rolling and daily calculations; a tilde denotes an approximate (provisional) total. The header shows both the generation time and latest observation; amber tide cards indicate heights above the 4.77 m mean higher high water reference, not a flood warning. The approved original Comox Lake photo is reused from `assets/comox-lake.webp`.

Generate independently with `python infographic.py --output water_conditions.png` (retrieves current data). The renderer does not fetch data when called from the dashboard. Forecasts or readings that cannot be verified remain unavailable.
