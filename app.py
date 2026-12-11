"""Cumberland Matters · Comox Valley Water Monitor."""
from datetime import datetime, timedelta
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import data_sources as ds

st.set_page_config(page_title="Comox Valley Water Monitor", page_icon="🌊", layout="wide")
st.markdown("""
<style>
.block-container {max-width: 1120px; padding-top: 2rem;}
.water-header {background:#10394b;color:white;border-radius:12px;padding:24px;margin-bottom:16px;}
.water-header h1 {color:white;font-size:clamp(1.65rem,4vw,2.7rem);margin:0;padding:.3rem 0;}
.water-header p {margin:0;color:#e4edf3;}
.water-header .brand {font-size:.82rem;letter-spacing:.14em;font-weight:700;color:#f0d17e;}
</style>
<div class="water-header">
<div class="brand">CUMBERLAND MATTERS</div>
<h1>Comox Valley Water Monitor</h1>
<p>Rainfall · Reservoir · Rivers · Tides</p>
<p>Independent monitoring of our interconnected water systems.</p>
</div>
""", unsafe_allow_html=True)
st.caption("Independent information, not an official flood warning or forecast. All times Pacific (UTC−7).")
st.markdown("[Official emergency updates](https://www.comoxvalleyrd.ca/eoc) · [Environment Canada weather alerts](https://weather.gc.ca/warnings/index_e.html?prov=bc) · [BC River Forecast Centre](https://bcrfc.env.gov.bc.ca/warnings/)")
period = st.radio("Observation history", ["12 hours", "24 hours", "48 hours", "7 days"], index=1, horizontal=True)
hours = {"12 hours": 12, "24 hours": 24, "48 hours": 48, "7 days": 168}[period]
st.caption("Sources refresh when the dashboard is open. Observation cache: 15 min; weather: 1 hour; tides: 6 hours.")

@st.cache_data(ttl=900, show_spinner=False)
def observations(station):
    return ds.hydro(station)

@st.cache_data(ttl=3600, show_spinner=False)
def weather(location):
    return ds.forecast(location), datetime.now(ds.PT)

@st.cache_data(ttl=21600, show_spinner=False)
def tides(day):
    today = datetime.fromisoformat(day).replace(tzinfo=ds.PT)
    start = today - timedelta(days=1)
    end = today + timedelta(days=8)
    station = ds.tide_station()
    # Request each day separately to stay within API time-range limits.
    hilo = pd.concat([ds.tide_series(station, "wlp-hilo", start, today+timedelta(days=5)),
                      ds.tide_series(station, "wlp-hilo", today+timedelta(days=5), end)]).drop_duplicates("time").sort_values("time")
    try:
        pieces = [ds.tide_series(station, "wlp", start+timedelta(days=i), start+timedelta(days=i+1)) for i in range(9)]
        continuous = pd.concat(pieces).drop_duplicates("time").sort_values("time")
    except Exception:
        continuous = None
    return hilo, continuous, datetime.now(ds.PT)

def stamp(t):
    return t.strftime("%b %d · %H:%M PT")

def num(value, digits=1, unit=""):
    return "Unavailable" if value is None or pd.isna(value) else f"{value:,.{digits}f} {unit}".strip()

def chart(df, unit, key, refs=(), bars=False, interval=None, markers=False):
    data = df.copy()
    if interval and len(data):
        data = data.set_index("time").reindex(pd.date_range(data.time.min(), data.time.max(), freq=f"{interval}min")).rename_axis("time").reset_index()
    x = data.time.dt.tz_localize(None)
    kwargs = dict(x=x, y=data.value, hovertemplate="%{x|%b %d %H:%M} PT<br>%{y:.3f} "+unit+"<extra></extra>")
    fig = go.Figure(go.Bar(**kwargs, marker_color="#2686bd") if bars else
                    go.Scatter(**kwargs, mode="markers" if markers else "lines", connectgaps=False,
                               line=dict(color="#2175a5", width=2.2), marker=dict(color="#2175a5", size=7)))
    for level, label in refs:
        fig.add_hline(y=level, line_dash="dash", line_color="#b46e28", annotation_text=label, annotation_position="top left")
    fig.update_layout(height=275, margin=dict(l=4,r=8,t=28,b=4), yaxis_title=unit,
                      xaxis_title="Pacific Time", xaxis=dict(tickformat="%b %d<br>%H:%M"),
                      showlegend=False, hovermode="closest", template="plotly_white",
                      font=dict(color="#10394b"), paper_bgcolor="white", plot_bgcolor="#f2f7fa")
    st.plotly_chart(fig, use_container_width=True, key=key, config={"displaylogo":False})

def load_station(code, now):
    try:
        df = observations(code)
        row = ds.latest(df)
        st.caption(f"Latest observation: {stamp(row.time)}")
        age = (now-row.time).total_seconds()/60
        if age > 90:
            st.warning(f"Data delayed: latest reading is {age/60:.1f} hours old.")
        elif age < -5:
            st.warning("Observation timestamp is in the future. Check the source clock.")
        return df, row
    except Exception:
        st.warning("Source unavailable or unexpected data format. No reading shown.")
        return None, None

def window(df, row):
    return df[(df.time >= row.time-pd.Timedelta(hours=hours)) & (df.time <= row.time)]

def river(code, now, refs=()):
    name, unit, interval = ds.STATIONS[code]
    st.subheader(name)
    df, row = load_station(code, now)
    if df is None:
        return
    data = window(df, row)
    st.metric("Latest reading", num(row.value, 3 if unit=="m" else 1, unit))
    st.caption(f"Selected period maximum: {num(data.value.max(), 3 if unit=='m' else 1, unit)}")
    if code == "cox":
        difference = (135.33-row.value)*100
        st.metric("Distance from free spill", f"{abs(difference):.1f} cm {'below' if difference>=0 else 'above'}")
        st.caption("135.330 m is the free-spill crest, not a downstream flood threshold.")
    if code == "crt":
        st.caption("4.185 m is the estimated 10-year return level (10% annual exceedance probability), not a safety threshold.")
    if code == "tso":
        st.caption("Reference flows are statistical return levels, not flood warnings.")
    chart(data, unit, code, refs=refs, interval=interval)

def condition(code):
    if code == 0: return "Clear"
    if code in (1,2,3): return "Partly cloudy" if code<3 else "Overcast"
    if code in (45,48): return "Fog"
    if code in (51,53,55,56,57): return "Drizzle"
    if code in (61,63,65,66,67,80,81,82): return "Rain or showers"
    if code in (71,73,75,77,85,86): return "Snow"
    if code in (95,96,99): return "Thunderstorms"
    return "Conditions unavailable"

def forecast_sum(df, now, n):
    # Hourly precipitation is the preceding hour's total; start with
    # the next complete forecast hour, excluding the current partial hour.
    start = pd.Timestamp(now).ceil("h")
    end = start + pd.Timedelta(hours=n)
    s = df[(df.time>start)&(df.time<=end)].precipitation
    return s.sum() if len(s)==n and s.notna().all() else None

def weather_panel(location, now, key):
    st.markdown(f"**{location}**")
    try:
        (current, df), fetched = weather(location)
        st.caption(f"Modelled conditions: {stamp(current['time'])} · retrieved {stamp(fetched)}")
        st.metric(condition(current.get("weather_code")), num(current.get("temperature_2m"),1,"°C"))
        c1,c2 = st.columns(2)
        c1.metric("Next 24h precipitation", num(forecast_sum(df,now,24),1,"mm"))
        c2.metric("Next 48h precipitation", num(forecast_sum(df,now,48),1,"mm"))
        st.caption(f"Modelled recent precipitation: {num(current.get('precipitation'),1,'mm')} · wind: {num(current.get('wind_speed_10m'),1,'km/h')}")
        future = df[(df.time>now)&(df.time<=now+timedelta(days=7))].copy()
        chart(future.rename(columns={"precipitation":"value"}), "mm/h", key, bars=True)
        if "freezing_level_height" in future and future.freezing_level_height.notna().any():
            st.caption("Forecast freezing level range: "+num(future.freezing_level_height.min(),0,"m")+" to "+num(future.freezing_level_height.max(),0,"m")+" above sea level (7 days).")
    except Exception:
        st.warning("Weather forecast temporarily unavailable.")

@st.fragment(run_every="15m")
def dashboard():
    now = datetime.now(ds.PT)
    st.caption(f"Dashboard checked {stamp(now)}. Individual readings may be older.")
    st.subheader("Weather & forecast")
    st.caption("Open-Meteo model output, not a measured rain gauge. Upstream point forecast is not an average across the watershed.")
    left,right=st.columns(2)
    with left:
        weather_panel("Cumberland",now,"weather_cumberland")
    with right:
        weather_panel("Cruickshank River near mouth",now,"weather_upstream")
    st.caption("Forecast totals cover complete hourly intervals, beginning at the next hour. Total precipitation includes rain and snow water equivalent.")
    st.divider()
    st.subheader("Measured precipitation · Comox Dam")
    df,row=load_station("cmx",now)
    if df is not None:
        cols=st.columns(3)
        for col,n,label in zip(cols,[24,48,168],["24 hours","48 hours","7 days"]):
            col.metric(label,num(ds.rain_total(df,n),0,"mm"))
        st.caption("Rolling totals end at the latest observation. Missing intervals or counter resets suppress incomplete totals.")
        increments=ds.rain_series(df)
        chart(window(increments,row),"mm / 15 min","rain",bars=True,interval=15)
    st.divider()
    river("cox",now,[(135.33,"Free spill · 135.330 m")])
    st.divider()
    st.caption("↓ Puntledge River (downstream of reservoir) and Tsolum River (separate watershed)")
    left,right=st.columns(2)
    with left:
        river("puc2",now)
    with right:
        river("tso",now,[(185.2,"2-year"),(235.5,"5-year"),(262.0,"10-year")])
    st.divider()
    st.caption("↓ Rivers converge in Courtenay")
    river("crt",now,[(4.185,"10-year · 4.185 m")])
    st.divider()
    st.caption("↓ Comox Harbour / estuary")
    st.subheader("Comox Harbour · predicted tides")
    try:
        hilo,continuous,fetched=tides(now.date().isoformat())
        future=hilo[(hilo.time>=now)&(hilo.time<=now+timedelta(days=7))].copy()
        # Classify peaks and troughs relative to neighboring predicted extremes.
        classified=hilo.copy()
        classified["high"]=(classified.value>classified.value.shift(1))&(classified.value>classified.value.shift(-1))
        classified["low"]=(classified.value<classified.value.shift(1))&(classified.value<classified.value.shift(-1))
        c1,c2=st.columns(2)
        for col,kind in [(c1,"high"),(c2,"low")]:
            upcoming=classified[(classified.time>=now)&classified[kind]]
            if len(upcoming):
                first=upcoming.iloc[0]
                col.metric("Next "+kind+" tide",num(first.value,3,"m"))
                col.caption(stamp(first.time))
            else:
                col.metric("Next "+kind+" tide","Unavailable")
        st.caption(f"CHS station 07965 · retrieved {stamp(fetched)} · metres above chart datum.")
        if continuous is not None:
            chart(continuous[(continuous.time>=now)&(continuous.time<=now+timedelta(days=7))],"m","tide")
        else:
            st.info("Continuous predictions unavailable; showing predicted high/low points only.")
            chart(future,"m","tide_hilo",markers=True)
        st.dataframe(future.assign(Time=future.time.dt.strftime("%a %b %d %H:%M PT")).rename(columns={"value":"Predicted height (m)"})[["Time","Predicted height (m)"]],hide_index=True,use_container_width=True)
    except Exception:
        st.warning("Tide predictions temporarily unavailable.")
    st.caption("Predicted astronomical tides only. Actual water levels can differ due to wind, pressure and storm surge. Not for navigation.")
    st.divider()
    st.markdown("**Sources & limitations**")
    st.markdown("[BC Hydro hydrometric data](https://www.bchydro.com/info/res_hydromet/) · [Canadian Hydrographic Service — Comox 07965](https://tides.gc.ca/en/stations/07965) · [Open-Meteo](https://open-meteo.com/)")
    st.caption("Automated observations are provisional and may be revised. Return levels are reference values, not safety thresholds. Weather forecasts are estimates. Check official notices for decisions. This site is not affiliated with the data providers.")
    st.markdown("[Cumberland Matters](https://www.cumberlandmatters.com/)")

dashboard()
