# How the readings work

[Dashboard](https://comoxvalleywater.streamlit.app/) · [Project overview](../README.md)

## Timing and availability

River and reservoir charts show 72 hours. BC Hydro timestamps are converted from their explicitly labelled source offsets to current BC Pacific Time (UTC−7). The Dove Creek feed supplies UTC directly. Gaps are shown as gaps and each measurement has its own timestamp. The app reuses station data for 15 minutes, weather forecasts for one hour and tide predictions for six hours.

The overview links to each gauge's 72-hour chart. The four cards use the observation times printed on them. The Courtenay River flow estimate and its percentage breakdown use the most recent common timestamp within the past 72 hours. The banner time is the latest observation at any station.

For missing station measurements, an in-memory fallback reuses the last successful series for that field while its latest accepted observation is at most 24 hours old. A “Saved” label identifies these readings. A fresh response replaces that field, and the original gap and rain checks still apply. The cache is cleared on restart and does not enable the public archive. [Community Cloud hibernates inactive apps](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app).

## Gauge levels and tides

Water elevations retain three decimal places so differences of a few centimetres are visible. The reference lines help compare levels over time. Flooding can occur below a reference line.

The bridge chart marks the times of predicted high tides at Comox. Purple values refer to CHS chart datum, independently of the gauge scale. The tide chart spans the last 12 hours and next 72 hours. When tomorrow’s highest tide is also the next high, the third card shows the following high instead.

## Comox Dam precipitation

The Comox Dam station (CMX) supplies a cumulative counter. Daily bars and rolling totals use net movement between exact readings. Repeated one-millimetre dips from the running high are flagged but allowed. A larger decline, a negative net change, a gap longer than two hours or a single increase of 50 mm or more blocks the calculation unless the interruption pattern below explains the jump. A negative reading also fails the check. The 50 mm cutoff is a conservative review rule for this dashboard.

For a suspected interruption, the counter must fall by at least 100 mm to 0–10 mm, then rebound by at least 50 mm to a baseline at least 50 mm below the original one. Two readings immediately before and three immediately after must be on the 15-minute grid and within 1 mm of their respective baselines. This pattern is inferred from the December 11, 2026 CMX readings. The cause is unconfirmed.

The dashboard excludes both movements, adds the net changes on either side, and marks the result with **~**. Rain during the interruption is unknown. Neither a window made up entirely of the interruption nor a window with the low reading at either endpoint gets a total. A rolling card can fall back up to six hours with an explicit “As of” timestamp. The 7-day total can have an earlier timestamp than the 24-hour and 48-hour totals because each window needs its own valid starting reading. If no window passes, the card shows that the total is unavailable. Once a window starts at the new baseline, the earlier interruption no longer applies.

## Historical peak comparisons

The Cruickshank (08HB074), lower Puntledge (08HB006) and Tsolum (08HB011) charts compare the highest available reading in the displayed 72 hours with [Environment Canada’s HYDAT annual instantaneous discharge maxima](https://api.weather.gc.ca/collections/hydrometric-annual-peaks?lang=en). The app fetches these records directly from GeoMet and caches them for six hours.

Each year before the recent peak’s calendar year contributes at most one maximum for the same station. The count skips missing years, includes published estimates and lists ties separately. Dates follow the archive’s station dates. The historical high is the largest of these earlier maxima. The comparison describes recorded observations, which can miss peaks between samples or during gaps. It does not estimate a return period or flood probability. A failed or truncated archive response leaves the live chart available without a comparison.

## Watershed and station choices

- BC Hydro / Water Survey of Canada supplies Browns River (BRN / 08HB025), Cruickshank River (CRU / 08HB074), both Puntledge gauges, Tsolum, and Goose Spit 2 (CGS2 / 08HBX87). Comox Dam Forebay also supplies air temperature. Additional measurements are read from the same cached file as their station's primary reading.
- [Water Survey of Canada GeoMet](https://api.weather.gc.ca/collections/hydrometric-realtime) supplies Dove Creek near the mouth (08HB075). The station selector links to federal historical records for the supported river gauges.
- The Courtenay River estimate adds only lower Puntledge and Tsolum flow readings with an exact time match. It does not adjust for travel time or local runoff below the gauges. The lower Puntledge gauge already includes Browns River.
- Cruickshank is one contributor to Comox Lake. The CVRD study describes historical, back-calculated total lake inflow supplied by BC Hydro, but we did not identify a public live series. The below-diversion gauge is downstream of the diversion dam on the river route, and the public [BC Hydro dam-discharge page](https://www.bchydro.com/energy-in-bc/operations/transmission-reservoir-data/reservoir-discharges/comox-dam.html) describes projected discharge.
- The harbour overview uses the Goose Spit 2 auxiliary gauge (CGS2 / 08HBX87). The station selector also offers the primary gauge (CGS / 08HB087), which Water Survey of Canada lists with an assumed datum. Both are shown in their reported reference systems. The app keeps them separate from CHS 07965 predictions until an appropriate tie to chart datum is documented.
- The schematic uses the [CVRD Courtenay River Fluvial Modelling report](https://www.comoxvalleyrd.ca/sites/default/files/2023-01/Appendix%20D%20TM3B%20Courtenay%20River%20Fluvial%20Modelling%2020210423_compressed.pdf) (Figures 1 and 2) and the [CVRD watershed materials](https://www.comoxvalleyrd.ca/watershed) for the Perseverance Creek branch. Figure 1 and the station table identify Browns River as 08HB025.

## Limitations

Automated provisional measurements and forecasts may be inaccurate or delayed. The app labels source failures and stale observations. Reference lines do not indicate when a warning will be issued. The weather comparison uses two model points, Courtenay and [Lake Beautiful](https://apps.gov.bc.ca/pub/bcgnws/names/2763.html) at the head of the Cruickshank River (49.6872° N, 125.3361° W). Neither represents a watershed average. Forecasts and continuous tide predictions depend on source coverage. No operational flood decisions should rely on this dashboard alone.

Review the [CHS licence](https://www.tides.gc.ca/en/licence-agreement), [BC Hydro terms](https://www.bchydro.com/siteinfo/legal.html) and [Open-Meteo terms](https://open-meteo.com/en/terms) before reusing data or deploying another instance.

## Optional observation archive

The dashboard can merge the live feeds with monthly CSV files in `history/<station>/YYYY-MM.csv` on the separate `data-history` branch. When readings share a timestamp, the last valid value wins. Missing intervals remain empty. A longer archive can provide the starting reading for a seven-day rainfall window. All normal validation rules still apply.

The [archive workflow](../.github/workflows/archive.yml) is disabled by default. Confirm permission to store and redistribute the readings before enabling it. See the [BC Hydro terms](https://www.bchydro.com/siteinfo/legal.html).

After permission is confirmed, set the repository Actions variable `HYDRO_ARCHIVE_PERMISSION` to `confirmed`. Run **Archive station readings** manually and verify the resulting CSVs on `data-history`. The workflow is scheduled for 23 minutes past each hour, subject to GitHub scheduling and source availability. The dashboard runs without the collector.
