"""Independent Comox Valley Water Monitor data adapters."""
from datetime import datetime, timezone, timedelta
import re
import pandas as pd
import requests

# BC adopted permanent UTC-07:00 Pacific Time in March 2026.
PT = timezone(timedelta(hours=-7), name="PCT")
HYDRO = "https://www.bchydro.com/info/res_hydromet/data/"
CHS = "https://api-iwls.dfo-mpo.gc.ca/api/v1"
METEO = "https://api.open-meteo.com/v1/forecast"

STATIONS = {
    "cmx": ("Comox Dam precipitation", "mm", 15),
    "cox": ("Comox Lake reservoir", "m", 5),
    "puc2": ("Puntledge River discharge", "m³/s", 5),
    "tso": ("Tsolum River discharge", "m³/s", 5),
    "crt": ("Courtenay River · 5th Street Bridge", "m", 5),
}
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

def parse_hydro(raw, station):
    """Preserve blank water-level fields; never confuse stage with discharge."""
    if "(PCT)" not in raw:
        raise ValueError("Unexpected feed time-zone label; verify before displaying.")
    rows = []
    for line in raw.splitlines():
        if not re.match(r"^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2}", line):
            continue
        stamp = datetime.strptime(line[:19], "%Y/%m/%d %H:%M:%S").replace(tzinfo=PT)
        value = number(line[37:] if station in ("puc2", "tso") else line[19:37])
        rows.append((stamp, value))
    if not rows:
        raise ValueError("No timestamped observations returned")
    df = pd.DataFrame(rows, columns=["time", "value"]).drop_duplicates("time").sort_values("time")
    if not df.value.notna().any():
        raise ValueError("No valid observations returned")
    return df.reset_index(drop=True)

def hydro(station):
    return parse_hydro(get(HYDRO + station + ".txt").text, station)

def latest(df):
    return df.dropna(subset=["value"]).iloc[-1]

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
