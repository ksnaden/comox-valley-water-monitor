"""Source adapters and calculations for the Comox Valley Water Monitor.

Observation snapshots are keyed by station, then measurement. Each series has
Pacific timestamps in time and readings in value. Keep missing values intact
so the display and the rainfall checks can distinguish gaps from real zeros.
"""

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from math import isfinite
from threading import Lock

import pandas as pd
import requests

# BC adopted permanent UTC-07:00 Pacific Time in March 2026.
PT = timezone(timedelta(hours=-7), name="PCT")
HISTORY_HOURS = 72
FREE_SPILL_M = 135.330
MHHW_M = 4.77  # Comox tidal reference, not a flood threshold
BRIDGE_TEN_YEAR_M = 4.185
TSOLUM_RETURN_FLOWS = ((185.2, '2-year'), (235.5, '5-year'), (262.0, '10-year'))
HYDRO = "https://www.bchydro.com/info/res_hydromet/data/"
CHS = "https://api-iwls.dfo-mpo.gc.ca/api/v1"
METEO = "https://api.open-meteo.com/v1/forecast"
ANNUAL_PEAKS = "https://api.weather.gc.ca/collections/hydrometric-annual-peaks/items"
PEAK_STATIONS = {"tso": "08HB011", "puc2": "08HB006", "cru": "08HB074"}
DOVE_FLOW = "https://api.weather.gc.ca/collections/hydrometric-realtime/items"

# These primary series also define the existing archive's on-disk format.
STATIONS = {
    "cmx": ("Comox Dam precipitation", "mm", 15),
    "cox": ("Comox Lake reservoir", "m", 5),
    "puc2": ("Puntledge River discharge", "m³/s", 5),
    "tso": ("Tsolum River discharge", "m³/s", 5),
    "crt": ("Courtenay River · 5th Street Bridge", "m", 5),
}
MEASUREMENT_UNITS = {
    "precipitation": "mm",
    "level": "m",
    "discharge": "m³/s",
    "air_temperature": "°C",
    "water_temperature": "°C",
}
RIVER_FIELDS = {"level": slice(19, 37), "discharge": slice(37, 54)}
LEVEL_FIELD = {"level": slice(19, 37)}
# BC Hydro pads empty fields; the widths differ between the climate and river layouts.
HYDRO_FIELDS = {
    "cmx": {"precipitation": slice(19, 37), "air_temperature": slice(37, None)},
    "cox": LEVEL_FIELD,
    "crt": LEVEL_FIELD,
    "cgs": LEVEL_FIELD,
    "cgs2": LEVEL_FIELD,
    "puc2": RIVER_FIELDS,
    "tso": RIVER_FIELDS,
    "brn": RIVER_FIELDS,
    "cru": RIVER_FIELDS,
    "pud2": {**RIVER_FIELDS, "water_temperature": slice(54, None)},
}
WATERSHED_STATIONS = (*HYDRO_FIELDS, "dove")
PRIMARY = {
    "cmx": "precipitation",
    "cox": "level",
    "crt": "level",
    "cgs": "level",
    "cgs2": "level",
    "puc2": "discharge",
    "tso": "discharge",
    "brn": "discharge",
    "cru": "discharge",
    "pud2": "discharge",
    "dove": "discharge",
}
SOURCE_ZONES = {
    "PCT": PT,
    "PDT": timezone(timedelta(hours=-7)),
    "PST": timezone(timedelta(hours=-8)),
    "UTC": UTC,
}
HYDRO_DATE = re.compile(r"^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}")
HYDRO_ZONE = re.compile(r"\((PCT|PDT|PST|UTC)\)")
LOCATIONS = {
    "Courtenay": (49.684, -124.990),
    "Lake Beautiful": (49.6872, -125.3361),  # BC Geographical Names 2763
}


def get(url, params=None, *, timeout=18):
    response = requests.get(
        url,
        params=params,
        timeout=timeout,
        headers={"User-Agent": "CumberlandMatters-WaterMonitor/1.0"},
    )
    response.raise_for_status()
    return response


def number(raw):
    try:
        value = float(raw.strip())
        return value if -999 < value < 1e8 else float("nan")
    except ValueError:
        return float("nan")


def parse_hydro_fields(raw, station):
    """Read fixed-width fields and keep the first valid reading for each timestamp and field."""
    fields = HYDRO_FIELDS[station]
    zone = HYDRO_ZONE.search(raw)
    if zone is None:
        raise ValueError("Unexpected feed time-zone label; verify before displaying.")
    source_tz = SOURCE_ZONES[zone[1]]
    rows = []
    for line in raw.splitlines():
        if not HYDRO_DATE.match(line):
            continue
        stamp = datetime.strptime(line[:19], "%Y/%m/%d %H:%M:%S")
        stamp = stamp.replace(tzinfo=source_tz).astimezone(PT)
        rows.append((stamp, *(number(line[span]) for span in fields.values())))
    if not rows:
        raise ValueError("No timestamped observations returned")
    return pd.DataFrame(rows, columns=["time", *fields]).groupby("time", as_index=False).first()


def field_series(frame, field):
    return frame[["time", field]].rename(columns={field: "value"})


def parse_hydro(raw, station):
    """Keep the legacy primary series used by the archive collector."""
    series = field_series(parse_hydro_fields(raw, station), PRIMARY[station])
    if series.value.isna().all():
        raise ValueError("No valid observations returned")
    return series


def hydro(station):
    return parse_hydro(get(HYDRO + station + ".txt").text, station)


def dove_observations(start, end):
    """Read the federal gauge's UTC observations for the same window as the BC Hydro charts."""

    def utc_iso(stamp):
        return pd.Timestamp(stamp).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")

    payload = get(
        DOVE_FLOW,
        {
            "STATION_NUMBER": "08HB075",
            "datetime": f"{utc_iso(start)}/{utc_iso(end)}",
            "limit": 2000,
        },
    ).json()
    records = [item["properties"] for item in payload.get("features", [])]
    if not records:
        return {}
    data = (
        pd.DataFrame(
            {
                "time": pd.to_datetime([row["DATETIME"] for row in records], utc=True).tz_convert(
                    PT
                ),
                "level": pd.to_numeric([row.get("LEVEL") for row in records], errors="coerce"),
                "discharge": pd.to_numeric(
                    [row.get("DISCHARGE") for row in records], errors="coerce"
                ),
            }
        )
        .groupby("time", as_index=False)
        .first()
    )
    return {key: field_series(data, key) for key in ("level", "discharge")}


def watershed_observations(now, stations=WATERSHED_STATIONS):
    """Fetch each monitored site once; retain archived primary observations if the live feed fails."""

    def load(station):
        if station == "dove":
            try:
                return dove_observations(now - timedelta(days=4), now)
            except (requests.RequestException, ValueError, KeyError, TypeError):
                return {}
        try:
            raw = get(HYDRO + station + ".txt").text
            frame = parse_hydro_fields(raw, station)
            fields = {field: field_series(frame, field) for field in HYDRO_FIELDS[station]}
        except (requests.RequestException, ValueError):
            fields = {}
        if station in STATIONS:
            try:
                archive = archived_observations(station)
            except (requests.RequestException, ValueError, KeyError, AttributeError):
                archive = None
            if archive is not None:
                primary = PRIMARY[station]
                fields[primary] = combine_observations(archive, fields.get(primary))
        return fields

    with ThreadPoolExecutor(max_workers=5) as workers:
        return dict(zip(stations, workers.map(load, stations)))


def latest(df):
    return df.dropna(subset=["value"]).iloc[-1]


def available_measurement(snapshot, station, now, field=None):
    """Select the latest valid value for one field, allowing five minutes of clock skew."""
    frame = snapshot.get(station, {}).get(field or PRIMARY[station])
    if frame is None:
        return None, None
    frame = frame[frame.time <= now + timedelta(minutes=5)]
    valid = frame.dropna(subset=["value"])
    return (frame, valid.iloc[-1]) if not valid.empty else (None, None)


def reading_age(observed, now):
    age_minutes = round((now - observed).total_seconds() / 60)
    if age_minutes >= 24 * 60:
        date = (
            "yesterday" if (now.date() - observed.date()).days == 1 else observed.strftime("%b %d")
        )
        clock = observed.strftime("%I:%M %p PT").lstrip("0")
        return f"Last reading {date} at {clock}"
    if age_minutes <= 0:
        return "Latest reading just now"
    hours, minutes = divmod(age_minutes, 60)
    parts = []
    if hours:
        parts.append(f"{hours} {'hour' if hours == 1 else 'hours'}")
    if minutes:
        parts.append(f"{minutes} {'minute' if minutes == 1 else 'minutes'}")
    return "Last reading " + " ".join(parts) + " ago"


def annual_discharge_peaks(payload, station):
    """One instantaneous maximum per year, using the date reported by HYDAT."""
    features = payload["features"]
    if payload.get("numberMatched", len(features)) != len(features) or any(
        link.get("rel") == "next" for link in payload.get("links", [])
    ):
        raise ValueError("Incomplete annual peak history")
    years = {}
    for feature in features:
        row = feature["properties"]
        if (
            row["STATION_NUMBER"] != station
            or row["DATA_TYPE_EN"] != "Discharge"
            or row["PEAK_CODE_EN"] != "Maximum"
        ):
            continue
        if row.get("PEAK") is None or not row.get("DATE"):
            continue
        value = float(row["PEAK"])
        if not isfinite(value) or value < 0:
            continue
        day = datetime.fromisoformat(row["DATE"]).date()
        # Remove float32 representation noise at the precision of the live feed.
        value = round(value, 3)
        if day.year not in years or value > years[day.year][1]:
            years[day.year] = (day, value, row.get("SYMBOL_EN") == "Estimated")
    return sorted(years.values())


def peak_histories():
    """Keep unavailable archives independent of the live data and of each other."""

    def fetch(station):
        try:
            payload = get(
                ANNUAL_PEAKS, {"STATION_NUMBER": station, "limit": 1000, "f": "json"}, timeout=6
            ).json()
            return annual_discharge_peaks(payload, station)
        except (
            requests.RequestException,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            OverflowError,
        ):
            return []

    with ThreadPoolExecutor(max_workers=len(PEAK_STATIONS)) as pool:
        return dict(zip(PEAK_STATIONS, pool.map(fetch, PEAK_STATIONS.values())))


def compare_peak(window, history):
    """Compare the chart's maximum observation with earlier calendar years only."""
    valid = window.dropna(subset=["value"])
    if valid.empty:
        return None
    recent = valid.loc[valid.value.idxmax()]
    prior = [entry for entry in history if entry[0].year < recent.time.year]
    if not prior or not isfinite(recent.value) or recent.value < 0:
        return None
    value = round(float(recent.value), 3)
    return {
        "recent": value,
        "date": recent.time.date(),
        "years": len(prior),
        "higher": sum(p[1] > value for p in prior),
        "ties": sum(p[1] == value for p in prior),
        "highest": max(prior, key=lambda p: p[1]),
    }


def comparable_discharge(puntledge, tsolum):
    """Sum live discharge only where both gauges reported at exactly the same instant."""
    valid_puntledge = puntledge.dropna(subset=["value"])
    valid_tsolum = tsolum.dropna(subset=["value"])
    pairs = valid_puntledge.merge(valid_tsolum, on="time", validate="one_to_one").sort_values(
        "time"
    )
    return pairs.assign(value=pairs.value_x + pairs.value_y).rename(
        columns={"value_x": "puntledge", "value_y": "tsolum"}
    )


def change_since(frame, row, hours, interval):
    """Return the difference and an exact-match flag, looking back at most one extra interval."""
    target = row.time - pd.Timedelta(hours=hours)
    before = frame[(frame.time <= target) & (frame.time >= target - pd.Timedelta(minutes=interval))]
    valid = before.dropna(subset=["value"])
    if valid.empty:
        return None
    previous = valid.iloc[-1]
    return row.value - previous.value, previous.time == target


def add_plot_gaps(frame, interval):
    """Keep off-grid source readings and insert a visible break across missed intervals."""
    step = pd.Timedelta(minutes=interval)
    times = frame.time.shift() + step
    missing = times[frame.time > times]
    if missing.empty:
        return frame
    return pd.concat(
        [frame, pd.DataFrame({"time": missing, "value": float("nan")})], ignore_index=True
    ).sort_values("time")


RAIN_STEP = pd.Timedelta(minutes=15)
# Review threshold for a single counter jump, not a meteorological limit.
RAIN_JUMP_MM = 50


def recovered_rain_fluctuations(counter):
    """Identify a bounded 2-mm excursion that returns to its prior baseline.

    Require an observed baseline at least twice in the preceding 45 minutes,
    uninterrupted 15-minute samples, no depression greater than 2 mm, and
    exact recovery within two hours. Do not normalize permanent drops, larger
    resets, missing data, or jumps over the baseline. Keep original readings.
    """
    adjusted = {}
    v = counter.sort_index()
    times = v.index
    values = v.to_numpy()
    for i in range(1, len(v) - 1):
        base = values[i - 1]
        if not (base >= 2 and 0 < base - values[i] <= 2):
            continue
        if not any(
            values[k] == base and times[i - 1] - times[k] <= 3 * RAIN_STEP
            and all(times[m] - times[m - 1] == RAIN_STEP for m in range(k + 1, i))
            for k in range(max(0, i - 4), i - 1)
        ):
            continue
        lowest = values[i]
        # At most eight 15-minute samples from the start of the dip to recovery.
        for j in range(i + 1, min(i + 9, len(v))):
            if times[j] - times[j - 1] != RAIN_STEP or times[i] - times[i - 1] != RAIN_STEP:
                break
            if values[j] < base - 2 or values[j] > base:
                break
            lowest = min(lowest, values[j])
            if values[j] == base:
                if base - lowest == 2:
                    adjusted.update({times[k]: base for k in range(i, j)})
                break
    return adjusted


@dataclass(frozen=True)
class RainTotal:
    value: float | None = None
    flagged: bool = False
    interruptions: tuple = ()


class RainGauge:
    """Check the entire CMX counter before slicing daily or rolling windows."""

    def __init__(self, frame):
        self.counter = frame.dropna(subset=["value"]).set_index("time").value.sort_index()
        v = self.counter
        # A near-empty reading between two distinct, stable baselines. Require
        # two readings before the dip and three after, all on the 15-minute grid.
        low = (
            v.between(0, 10)
            & (v.shift(1) - v >= 100)
            & (v.shift(-1) - v >= RAIN_JUMP_MM)
            & (v.shift(1) - v.shift(-1) >= RAIN_JUMP_MM)
            & ((v.shift(2) - v.shift(1)).abs() <= 1)
            & ((v.shift(-2) - v.shift(-1)).abs() <= 1)
            & ((v.shift(-3) - v.shift(-1)).abs() <= 1)
        )
        regular = v.index.to_series().diff().eq(RAIN_STEP)
        for offset in (1, 0, -1, -2, -3):
            low &= regular.shift(offset, fill_value=False)
        self.interruptions = v.index[low]
        self.recovered = recovered_rain_fluctuations(v)

    def between(self, start, end):
        """Require observed endpoints and validate each continuous part of the counter separately."""
        v = self.counter
        if start >= end or start not in v.index or end not in v.index:
            return RainTotal()
        if (start in self.interruptions or end in self.interruptions
            or start in self.recovered or end in self.recovered):
            return RainTotal(None, True)
        dips = tuple(t for t in self.interruptions if start < t < end)
        # Neither movement through the dip represents measured rain. Use only
        # net changes between actual endpoints on each side of the interruption.
        starts = [start] + [t + RAIN_STEP for t in dips]
        ends = [t - RAIN_STEP for t in dips] + [end]
        total = 0.0
        measured = False
        flagged = bool(dips)
        for left, right in zip(starts, ends):
            if left == right:
                continue
            values = v.loc[left:right].copy()
            # Use the original endpoints. Normalizing only the confirmed,
            # interior dip avoids rejecting a recovered fluctuation or counting
            # its rebound as rainfall. Boundaries inside the dip are invalid.
            corrections = {t: base for t, base in self.recovered.items() if left < t < right}
            if corrections:
                values.loc[list(corrections)] = list(corrections.values())
                flagged = True
            intervals = values.index.to_series().diff().dropna()
            changes = values.diff().dropna()
            net = float(values.iloc[-1] - values.iloc[0])
            # Repeated one-count oscillations are fine. Reject a staircase
            # down, an unexplained upward jump, or a gap hiding a reset.
            if (
                net < 0
                or (values < 0).any()
                or (values.cummax() - values > 1).any()
                or (changes >= RAIN_JUMP_MM).any()
                or (intervals > pd.Timedelta(hours=2)).any()
            ):
                return RainTotal(None, True)
            measured = True
            flagged |= bool((intervals != RAIN_STEP).any() or (changes < 0).any())
            total += net
        if not measured:
            return RainTotal(None, True)
        return RainTotal(total, flagged, dips)

    def recent(self, hours, max_age_hours=6):
        """Search backwards from the latest sample without shortening the requested window."""
        times = self.counter.index
        if not times.empty:
            cutoff = times[-1] - pd.Timedelta(hours=max_age_hours)
            for stamp in reversed(times[times >= cutoff]):
                result = self.between(stamp - pd.Timedelta(hours=hours), stamp)
                if result.value is not None:
                    return result, stamp
        return RainTotal(None, True), None


def rain_report(frame, row):
    """Shared checked rolling totals and daily coverage for the website and PNG."""
    gauge = RainGauge(frame)
    observed = frame.dropna(subset=["value"]).sort_values("time")
    window_start = row.time - pd.Timedelta(days=7)
    first = max(observed.time.iloc[0], window_start)
    last = (row.time - pd.Timedelta(nanoseconds=1)).floor("D")
    days = []
    for day in pd.date_range(window_start.floor("D"), last, freq="D"):
        day_end = day + pd.Timedelta(days=1)
        start, end = max(day, first), min(day_end, row.time)
        result = gauge.between(start, end)
        if result.value is None and day == row.time.floor("D"):
            recent = observed[(observed.time >= max(start, end - pd.Timedelta(hours=6))) & (observed.time < end)]
            for earlier in recent.time.sort_values(ascending=False):
                result = gauge.between(start, earlier)
                if result.value is not None:
                    end = earlier
                    break
        days.append((day, start, end, result))
    return [gauge.recent(hours) for hours in (24, 48, 168)], days


def rain_between(df, start, end):
    result = RainGauge(df).between(start, end)
    return result.value, result.flagged


def rain_total_info(df, hours):
    result, _ = RainGauge(df).recent(hours, max_age_hours=0)
    return result.value, result.flagged


def rain_total(df, hours):
    return rain_total_info(df, hours)[0]


def rain_recent_valid(df, hours, max_age_hours=6):
    result, stamp = RainGauge(df).recent(hours, max_age_hours)
    return result.value, stamp, result.flagged


def rain_series(df):
    """Show adjacent, plausible increases, ignoring confirmed gauge rebounds."""
    result = df.copy()
    counter = df.dropna(subset=["value"]).set_index("time").value
    adjusted = recovered_rain_fluctuations(counter)
    normal = df.value.copy()
    if adjusted:
        mask = df.time.isin(adjusted)
        normal.loc[mask] = df.loc[mask, "time"].map(adjusted)
    changes = normal.diff()
    # Rebase at unexplained discontinuities without counting those steps.
    invalid = (
        (df.time.diff() != RAIN_STEP) | changes.isna() | (changes < -1) | (changes >= RAIN_JUMP_MM)
    )
    high = normal.groupby(invalid.cumsum()).cummax()
    result["value"] = high.diff().mask(invalid | (changes < 0))
    return result


def forecast(location):
    """Convert both the current model estimate and the hourly outlook from UTC to Pacific time."""
    lat, lon = LOCATIONS[location]
    params = {
        "latitude": lat,
        "longitude": lon,
        "timezone": "GMT",
        "forecast_days": 8,
        "past_days": 1,
        "current": "temperature_2m,precipitation,weather_code,wind_speed_10m,wind_direction_10m",
        "hourly": "temperature_2m,precipitation,rain,snowfall,freezing_level_height,wind_speed_10m,weather_code",
    }
    data = get(METEO, params).json()
    hourly = pd.DataFrame(data["hourly"])
    hourly["time"] = pd.to_datetime(hourly.time, utc=True).dt.tz_convert(PT)
    current = data["current"]
    current["time"] = pd.to_datetime(current["time"], utc=True).tz_convert(PT)
    return current, hourly


def tide_station():
    stations = get(CHS + "/stations", {"code": "07965"}).json()
    match = next((s for s in stations if str(s.get("code")).zfill(5) == "07965"), None)
    if match is None:
        raise ValueError("Comox station 07965 not returned")
    return match["id"]


def tide_series(station_id, code, start, end):
    """Request a CHS prediction series and preserve its original height reference."""

    def iso(stamp):
        return stamp.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    params = {"time-series-code": code, "from": iso(start), "to": iso(end)}
    if code == "wlp":
        params["resolution"] = "FIFTEEN_MINUTES"
    records = get(f"{CHS}/stations/{station_id}/data", params).json()
    if not records:
        raise ValueError(f"No {code} predictions returned")
    df = pd.DataFrame(records)
    df["time"] = pd.to_datetime(df["eventDate"], utc=True).dt.tz_convert(PT)
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return df[["time", "value"]].drop_duplicates("time").dropna().sort_values("time")


# Optional archive branch: only publish after confirming redistribution permission.
ARCHIVE = (
    "https://raw.githubusercontent.com/ksnaden/comox-valley-water-monitor/data-history/history/"
)


def combine_observations(*frames):
    """Merge oldest source first so the last valid reading wins at each timestamp."""
    combined = pd.concat(
        [f.dropna(subset=["value"]) for f in frames if f is not None], ignore_index=True
    )
    return combined.drop_duplicates("time", keep="last").sort_values("time").reset_index(drop=True)


def archived_observations(station, days=9):
    from io import StringIO

    now = datetime.now(PT)
    months = sorted({(now - timedelta(days=i)).strftime("%Y-%m") for i in range(days + 1)})
    frames = []
    for month in months:
        response = requests.get(f"{ARCHIVE}{station}/{month}.csv", timeout=5)
        if response.status_code == 404:
            continue
        response.raise_for_status()
        df = pd.read_csv(StringIO(response.text))
        df["time"] = pd.to_datetime(df.time, utc=True).dt.tz_convert(PT)
        df["value"] = pd.to_numeric(df.value, errors="coerce")
        frames.append(df[["time", "value"]])
    return combine_observations(*frames) if frames else None


class ReadingCache:
    """Keep one accepted series per field in memory during brief source failures."""

    def __init__(self):
        self.frames = {}
        self.lock = Lock()

    def recover(self, snapshot, now):
        """Reuse a missing field for up to 24 hours from its observation time, without filling gaps."""
        result = {code: dict(fields) for code, fields in snapshot.items()}
        cutoff = now - timedelta(hours=24)
        with self.lock:
            for code, fields in result.items():
                for field in HYDRO_FIELDS.get(code, ("level", "discharge")):
                    key = code, field
                    frame, row = available_measurement(snapshot, code, now, field)
                    if row is not None:
                        if row.time >= cutoff:
                            self.frames[key] = frame.copy()
                        else:
                            self.frames.pop(key, None)
                        continue
                    previous = self.frames.get(key)
                    if previous is not None:
                        if latest(previous).time < cutoff:
                            del self.frames[key]
                        else:
                            fields[field] = previous.copy()
                            fields[field].attrs["cached"] = True
        return result


def age_label(observed, now, cached=False):
    minutes = max(0, round((now - observed).total_seconds() / 60))
    if minutes <= 90 and not cached:
        return ""
    days, minutes = divmod(minutes, 1440)
    hours, minutes = divmod(minutes, 60)
    age = f"{days}d {hours}h" if days else (f"{hours}h " if hours else "") + f"{minutes}m"
    return ("Saved · " if cached else "") + age + " old"


def matched_flow(snapshot, now):
    """Use only lower Puntledge and Tsolum. The lower gauge already includes Browns River."""
    gauges = [available_measurement(snapshot, code, now)[0] for code in ("puc2", "tso")]
    if any(frame is None for frame in gauges):
        return None
    start = now - timedelta(hours=HISTORY_HOURS)
    pairs = comparable_discharge(*(frame[frame.time >= start] for frame in gauges))
    if pairs.empty:
        return None
    row = pairs.iloc[-1].copy()
    row.attrs["cached"] = any(frame.attrs.get("cached", False) for frame in gauges)
    return row


def classify_tides(hilo):
    """Require a neighbouring prediction on each side, including across midnight."""
    events = hilo.dropna().drop_duplicates("time").sort_values("time").reset_index(drop=True)
    previous, following = events.value.shift(), events.value.shift(-1)
    adjacent = events.time.diff().le(pd.Timedelta(hours=12))
    supported = adjacent & adjacent.shift(-1, fill_value=False)
    events["high"] = supported & (events.value > previous) & (events.value > following)
    events["low"] = supported & (events.value < previous) & (events.value < following)
    return events


def tide_cards(events, now):
    future = events[events.time >= now]
    highs = future[future.high]
    lows = future[future.low]
    tomorrow = highs[highs.time.dt.date == now.date() + timedelta(days=1)]
    high = highs.iloc[0] if len(highs) else None
    low = lows.iloc[0] if len(lows) else None
    top = tomorrow.loc[tomorrow.value.idxmax()] if len(tomorrow) else None
    third = "Tomorrow’s highest"
    if top is not None and high is not None and top.time == high.time:
        third = "Following high"
        top = highs.iloc[1] if len(highs) > 1 else None
    return [("Next high", high), ("Next low", low), (third, top)]



def level_difference(value, reference, label):
    """Readable distance from a reference, without rounding a small difference to zero metres."""
    diff = reference - value
    distance = abs(diff)
    pretty = f"{distance:.2f} m" if distance >= 1 else f"{distance * 100:.1f} cm"
    return f"{pretty} {'below' if diff >= 0 else 'above'} {label}"


def daily_rain_label(value, flagged=False):
    """Do not clutter a bar chart with labels on dry days; retain labels for small positive totals."""
    if value is None or pd.isna(value) or value == 0:
        return ""
    return ("~" if flagged else "") + ("<1" if 0 < value < 1 else f"{value:.0f}")
