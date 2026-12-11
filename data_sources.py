"""Independent Comox Valley Water Monitor data adapters."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import re
import pandas as pd
import requests

# BC adopted permanent UTC-07:00 Pacific Time in March 2026.
PT = timezone(timedelta(hours=-7), name="PCT")
HYDRO = "https://www.bchydro.com/info/res_hydromet/data/"
CHS = "https://api-iwls.dfo-mpo.gc.ca/api/v1"
METEO = "https://api.open-meteo.com/v1/forecast"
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
    "cmx": "precipitation", "cox": "level", "crt": "level", "cgs": "level", "cgs2": "level",
    "puc2": "discharge", "tso": "discharge", "brn": "discharge", "cru": "discharge",
    "pud2": "discharge", "dove": "discharge",
}
SOURCE_ZONES = {
    "PCT": PT,
    "PDT": timezone(timedelta(hours=-7)),
    "PST": timezone(timedelta(hours=-8)),
    "UTC": timezone.utc,
}
HYDRO_DATE = re.compile(r"^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}")
HYDRO_ZONE = re.compile(r"\((PCT|PDT|PST|UTC)\)")
LOCATIONS = {
    "Courtenay": (49.684, -124.990),
}

def get(url, params=None):
    response = requests.get(url, params=params, timeout=18,
                            headers={"User-Agent": "CumberlandMatters-WaterMonitor/1.0"})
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

    payload = get(DOVE_FLOW, {
        "STATION_NUMBER": "08HB075", "datetime": f"{utc_iso(start)}/{utc_iso(end)}",
        "limit": 2000,
    }).json()
    records = [item["properties"] for item in payload.get("features", [])]
    if not records:
        return {}
    data = pd.DataFrame({
        "time": pd.to_datetime([row["DATETIME"] for row in records], utc=True).tz_convert(PT),
        "level": pd.to_numeric([row.get("LEVEL") for row in records], errors="coerce"),
        "discharge": pd.to_numeric([row.get("DISCHARGE") for row in records], errors="coerce"),
    }).groupby("time", as_index=False).first()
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
    frame = snapshot.get(station, {}).get(field or PRIMARY[station])
    if frame is None:
        return None, None
    frame = frame[frame.time <= now + timedelta(minutes=5)]
    valid = frame.dropna(subset=["value"])
    return (frame, valid.iloc[-1]) if not valid.empty else (None, None)

def reading_age(observed, now):
    age_minutes = round((now - observed).total_seconds() / 60)
    if age_minutes >= 24 * 60:
        date = "yesterday" if (now.date() - observed.date()).days == 1 else observed.strftime("%b %d")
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

def comparable_discharge(puntledge, tsolum):
    """Sum live discharge only where both gauges reported at exactly the same instant."""
    valid_puntledge = puntledge.dropna(subset=["value"])
    valid_tsolum = tsolum.dropna(subset=["value"])
    pairs = valid_puntledge.merge(valid_tsolum, on="time", validate="one_to_one").sort_values("time")
    return pairs[["time"]].assign(value=pairs.value_x + pairs.value_y)

def change_since(frame, row, hours, interval):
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
    return pd.concat([frame, pd.DataFrame({"time": missing, "value": float("nan")})],
                     ignore_index=True).sort_values("time")

def rain_between(df, start, end):
    """Difference of a cumulative counter between exact observed endpoints.
    Missing interior readings do not erase accumulated precipitation.
    Allow limited one-mm counter corrections; flag gaps and corrections.
    """
    observed = df.dropna(subset=["value"]).sort_values("time")
    values = observed[(observed.time >= start) & (observed.time <= end)]
    if len(values) < 2 or values.time.iloc[0] != start or values.time.iloc[-1] != end:
        return None, False
    changes = values.value.diff().dropna()
    # The public gauge is reported at whole-mm resolution and can fluctuate
    # downward by one count. Preserve the net counter change, not a sum of
    # positive increments (which would overcount). Treat larger decreases as
    # ambiguous resets and suppress the total.
    corrections = (changes < 0).any()
    if (changes < -1).any() or -changes[changes < 0].sum() > 2:
        return None, True
    gaps = (values.time.diff().dropna() != pd.Timedelta(minutes=15)).any()
    # With a long outage a reset could be hidden; do not silently bridge it.
    if (values.time.diff().dropna() > pd.Timedelta(hours=2)).any():
        return None, True
    net = float(values.value.iloc[-1] - values.value.iloc[0])
    return (net if net >= 0 else None), bool(gaps or corrections)

def rain_total_info(df, hours):
    end = latest(df).time
    return rain_between(df, end - pd.Timedelta(hours=hours), end)

def rain_total(df, hours):
    return rain_total_info(df, hours)[0]

def rain_series(df):
    """Convert a cumulative counter to 15-minute increments without bridging missing readings."""
    result = df.copy()
    result["value"] = df.value.diff()
    good = (df.time.diff() == pd.Timedelta(minutes=15)) & (result.value >= 0)
    result.loc[~good, "value"] = float("nan")
    return result

def forecast(location):
    lat, lon = LOCATIONS[location]
    params = {
        "latitude": lat, "longitude": lon, "timezone": "GMT",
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
    def iso(stamp):
        return stamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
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
ARCHIVE = "https://raw.githubusercontent.com/ksnaden/comox-valley-water-monitor/data-history/history/"

def combine_observations(*frames):
    combined = pd.concat([f.dropna(subset=["value"]) for f in frames if f is not None], ignore_index=True)
    return combined.drop_duplicates("time", keep="last").sort_values("time").reset_index(drop=True)

def archived_observations(station, days=9):
    from io import StringIO
    now = datetime.now(PT)
    months = sorted({(now-timedelta(days=i)).strftime("%Y-%m") for i in range(days+1)})
    frames = []
    for month in months:
        response = requests.get(f"{ARCHIVE}{station}/{month}.csv", timeout=5)
        if response.status_code == 404:
            continue
        response.raise_for_status()
        df = pd.read_csv(StringIO(response.text))
        df["time"] = pd.to_datetime(df.time, utc=True).dt.tz_convert(PT)
        df["value"] = pd.to_numeric(df.value, errors="coerce")
        frames.append(df[["time","value"]])
    return combine_observations(*frames) if frames else None


def rain_recent_valid(df, hours, max_age_hours=6):
    """Return a measured rolling total at the most recent usable endpoint."""
    end = latest(df).time
    candidates = df.dropna(subset=["value"])
    candidates = candidates[candidates.time >= end-pd.Timedelta(hours=max_age_hours)]
    for stamp in candidates.time.sort_values(ascending=False):
        value, provisional = rain_between(df, stamp-pd.Timedelta(hours=hours), stamp)
        if value is not None:
            return value, stamp, provisional
    return None, None, True

