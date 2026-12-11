"""Cumberland Matters · Comox Valley Water Monitor."""
from datetime import datetime, timedelta
from pathlib import Path
import base64
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import data_sources as ds

st.set_page_config(page_title="Comox Valley Water Monitor", page_icon="🌊", layout="wide")
# Use the original local photograph, with a plain navy fallback.
hero_css = ""
for photo, mime in [(Path(__file__).parent/"assets"/"comox-lake.png", "image/png"),
                    (Path(__file__).parent/"assets"/"comox-lake.jpg", "image/jpeg")]:
    if photo.is_file():
        encoded = base64.b64encode(photo.read_bytes()).decode("ascii")
        hero_css = (".water-header { min-height:135px; display:flex; flex-direction:column; "
                    "justify-content:center; background-image:linear-gradient(90deg, "
                    "rgba(12,38,54,.91), rgba(12,38,54,.35)),url(data:"
                    +mime+";base64,"+encoded+"); background-size:cover; "
                    "background-position:center 42%; }")
        break
st.markdown("""
<style>
.block-container {max-width:1120px;padding-top:3.8rem;padding-bottom:1rem;}
.stApp {background:#edf3f6;}
[data-testid="stVerticalBlockBorderWrapper"], [class*="st-key-panel_"] {background:#fff;border:1px solid #b5c7cf;border-radius:12px;}
[data-testid="stMetricValue"] {color:#086b98;font-weight:750;font-size:clamp(1.65rem,3vw,2.65rem);}
[data-testid="stMetricLabel"] {font-size:.84rem;}
.panel-heading {background:#10394b;color:white;padding:5px 10px;border-radius:5px;font-weight:750;font-size:.89rem;letter-spacing:.02em;text-transform:uppercase;line-height:1.3;}
.flow-arrow {text-align:center;color:#17789a;font-size:.85rem;font-weight:650;margin:-3px 0;}
.flow-split {display:grid;grid-template-columns:1fr 1fr;text-align:center;color:#17789a;font-size:.82rem;}
.trend-pill {padding:7px 10px;background:#deeff3;border-radius:8px;color:#155d78;font-weight:650;font-size:.89rem;margin:5px 0;}
.trend-pill.ref {background:#fff0d3;color:#85530b;}
.water-header .brand {border-bottom:3px solid #e5c15a;width:fit-content;padding-bottom:4px;}
.water-header .byline {font-size:.72rem;letter-spacing:.06em;margin-top:3px;}
@media(max-width:640px){.water-header{padding:16px}.flow-arrow{font-size:.78rem;}.panel-heading{font-size:.85rem;}}
.water-header {background:#10394b;color:white;border-radius:10px;padding:15px 21px;margin-bottom:0;}
.water-header h1 {color:white;font-size:clamp(1.5rem,3.6vw,2.35rem);margin:0;padding:.15rem 0;line-height:1.2;}
.water-header p {margin:0;color:#e4edf3;}
.water-header .brand {font-size:1.22rem;letter-spacing:.075em;font-weight:800;color:#fff;}
.water-header .brand a {color:#fff;text-decoration:none;}
.water-header .brand a:hover {text-decoration:underline;}
.water-header {margin-bottom:4px;}
[data-testid="stCaptionContainer"],[data-testid="stCaptionContainer"] p {color:#50646d !important;line-height:1.35;}
[class*="st-key-panel_"] [data-testid="stVerticalBlock"] {gap:.3rem;}
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {gap:.55rem;}
[class*="st-key-panel_"] [data-testid="stVerticalBlockBorderWrapper"] {padding:.55rem;}
[class*="st-key-panel_"] [data-testid="stMarkdownContainer"] p {margin-bottom:.15rem;}
[class*="st-key-panel_"] [data-testid="stMetric"] {gap:.12rem;}
[class*="st-key-panel_"] [data-testid="stMetricValue"] {line-height:1.12;}
.trend-pill {margin:1px 0;padding:3px 8px;}
.panel-heading {display:flex;align-items:center;gap:8px;}
.bridge-icon {width:32px;height:20px;flex:none;}
.flow-diagram {margin:-5px 0;color:#176f8a;}
.flow-diagram svg {display:block;width:100%;height:26px;}
.tributary-metrics {min-height:112px;}
.tributary-metrics .metric-main {font-size:clamp(1.5rem,3vw,2.5rem);font-weight:750;line-height:1.2;color:#086b98;margin:2px 0 7px;}
.tributary-metrics .metric-detail {font-size:.82rem;color:#50646d;margin-top:5px;}
.tide-card {background:#deeff3;border-radius:7px;padding:6px 5px;text-align:center;}
.tide-card .tide-height {font-size:clamp(1.25rem,2.7vw,2.1rem);font-weight:750;color:#086b98;line-height:1.15;}
.tide-card .tide-day {font-size:.85rem;font-weight:700;color:#10394b;}
.tide-card .tide-time {font-size:.85rem;color:#435d69;}
@media(max-width:640px){.tributary-metrics{min-height:0;}.flow-diagram svg{height:22px;}.water-header .brand{font-size:1rem;}}
.water-header {position:relative;}
.water-header .hero-top {display:flex;align-items:flex-start;justify-content:space-between;gap:12px;}
.water-header .update-stamp {background:rgba(9,47,64,.91);padding:8px 13px;border-radius:8px;text-align:center;flex-shrink:0;line-height:1.4;}
.water-header .update-date {font-weight:800;font-size:1rem;letter-spacing:.035em;}
.water-header .update-time {font-size:.75rem;letter-spacing:.025em;color:#fff;}
.water-header .byline {font-size:.72rem;line-height:1.35;}
@media(max-width:520px){.water-header .hero-top{flex-wrap:wrap;gap:8px;}.water-header .update-stamp{text-align:left;padding:5px 9px;}.water-header .update-date{font-size:.82rem;}.water-header .update-time{font-size:.69rem;}.water-header .byline{font-size:.67rem;}}
""" + hero_css + """
</style>
""", unsafe_allow_html=True)
hours = 72  # Fixed rolling history; no observation-history control.

@st.cache_data(ttl=900, show_spinner=False)
def observations(station):
    live = ds.hydro(station)
    try:
        archive = ds.archived_observations(station)
    except Exception:
        archive = None
    return ds.combine_observations(archive, live) if archive is not None else live

@st.cache_data(ttl=3600, show_spinner=False)
def weather(location):
    return ds.forecast(location), datetime.now(ds.PT)

@st.cache_data(ttl=21600, show_spinner=False)
def tides(day):
    today = datetime.fromisoformat(day).replace(tzinfo=ds.PT)
    start = today - timedelta(days=1)
    end = today + timedelta(days=4)
    station = ds.tide_station()
    # Request each day separately to stay within API time-range limits.
    hilo = ds.tide_series(station, "wlp-hilo", start, end)
    try:
        pieces = [ds.tide_series(station, "wlp", start+timedelta(days=i), start+timedelta(days=i+1)) for i in range(5)]
        continuous = pd.concat(pieces).drop_duplicates("time").sort_values("time")
    except Exception:
        continuous = None
    return hilo, continuous, datetime.now(ds.PT)

def stamp(t):
    return t.strftime("%b %d · %H:%M PT")

def num(value, digits=1, unit=""):
    return "Unavailable" if value is None or pd.isna(value) else f"{value:,.{digits}f} {unit}".strip()

def chart(df, unit, key, refs=(), bars=False, interval=None, markers=False, tide_points=None, height=165, daily=False, color="#187ca4", x_window=None, latest_dot=False):
    data = df.copy()
    if interval and len(data):
        data = data.set_index("time").reindex(pd.date_range(data.time.min(), data.time.max(), freq=f"{interval}min")).rename_axis("time").reset_index()
    x = data.time.dt.tz_localize(None)
    kwargs = dict(x=x, y=data.value, hovertemplate="%{x|%b %d %H:%M} PT<br>%{y:.3f} "+unit+"<extra></extra>")
    fig = go.Figure(go.Bar(**kwargs, marker_color=color) if bars else
                    go.Scatter(**kwargs, mode="markers" if markers else "lines", connectgaps=False,
                               line=dict(color=color, width=2.2), marker=dict(color=color, size=7), fill="tozeroy" if not markers and unit=="m³/s" else None, fillcolor="rgba(24,124,164,.08)"))
    if latest_dot and data.value.notna().any():
        last=data.dropna(subset=["value"]).iloc[-1]
        fig.add_trace(go.Scatter(x=[last.time.tz_localize(None)],y=[last.value],
            mode="markers",marker=dict(color=color,size=8,line=dict(color="#ffffff",width=1)),
            hovertemplate="%{x|%b %d %H:%M} PT<br>%{y:.3f} "+unit+"<extra>Latest observation</extra>"))
    if tide_points is not None and len(tide_points):
        fig.add_trace(go.Scatter(x=tide_points.time.dt.tz_localize(None), y=tide_points.value,
            mode="markers", marker=dict(color="#10394b",size=6),
            hovertemplate="%{x|%b %d %H:%M} PT<br>%{y:.3f} m<extra>High / low tide</extra>"))
    for level, label in refs:
        fig.add_hline(y=level, line_dash="dash", line_color="#b46e28", annotation_text=label, annotation_position="top left")
    fig.update_layout(height=height, margin=dict(l=4,r=12,t=18,b=4), yaxis_title=unit,
                      xaxis=dict(tickformat="%b %d" if daily else "%b %d<br>%H:%M"),
                      showlegend=False, hovermode="closest", template="plotly_white", yaxis=dict(rangemode="normal", fixedrange=False),
                      font=dict(color="#10394b"), paper_bgcolor="white", plot_bgcolor="#f2f7fa")
    if x_window is not None:
        fig.update_xaxes(range=[pd.Timestamp(v).tz_localize(None) for v in x_window],dtick=12*60*60*1000)
    st.plotly_chart(fig, use_container_width=True, key=key, config={"displaylogo":False,"displayModeBar":False})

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

def heading(label, bridge=False):
    icon = ('<svg class="bridge-icon" viewBox="0 0 48 25" aria-hidden="true" fill="none" stroke="#9dd9c8" stroke-width="1.7" stroke-linejoin="round">'
            '<path d="M2 20H46M4 18L11 5H37L44 18M4 18H44M11 5L18 18L24 5L30 18L37 5M11 5V18M24 5V18M37 5V18M2 23H46"/></svg>') if bridge else ""
    st.markdown(f'<div class="panel-heading">{icon}{label}</div>', unsafe_allow_html=True)

def pill(label, reference=False):
    st.markdown(f'<div class="trend-pill{" ref" if reference else ""}">{label}</div>',unsafe_allow_html=True)

def arrow(label, confluence=False):
    if confluence:
        svg='<svg viewBox="0 0 600 30" preserveAspectRatio="none" aria-hidden="true"><path d="M150 1V10H300" stroke="#187ca4" stroke-width="2" fill="none" vector-effect="non-scaling-stroke"/><path d="M450 1V10H300V22" stroke="#188278" stroke-width="2" fill="none" vector-effect="non-scaling-stroke"/><path d="M295 21L300 29L305 21Z" fill="#176f8a"/></svg>'
        st.markdown(f'<div class="flow-diagram">{svg}</div><div class="flow-arrow">{label}</div>',unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="flow-arrow">↓ &nbsp;{label}</div>',unsafe_allow_html=True)

def readings(code, now, refs=(), compact=False, shared_end=None):
    names={"cox":"Comox Lake reservoir","puc2":"Puntledge River at Courtenay",
           "tso":"Tsolum River near Courtenay","crt":"Courtenay River · 5th Street Bridge"}
    name,unit,interval=ds.STATIONS[code]
    with st.container(border=True,key="panel_"+code):
        heading(names[code], bridge=code=="crt")
        df,row=load_station(code,now)
        if df is None:
            return
        chart_end=shared_end if shared_end is not None else row.time
        chart_start=chart_end-pd.Timedelta(hours=hours)
        data=df[(df.time>=chart_start)&(df.time<=chart_end)].copy()
        def metrics():
            st.metric("Latest reading",num(row.value,3 if unit=="m" else 1,unit))
            earlier=df[(df.time<=row.time-pd.Timedelta(hours=1))&(df.time>=row.time-pd.Timedelta(hours=1,minutes=interval))]
            if len(earlier) and earlier.value.notna().any():
                change=row.value-ds.latest(earlier).value
                direction="Rising" if change>0 else "Falling" if change<0 else "Steady"
                pill(f"{direction} · {change*100:+.1f} cm / ~1h" if unit=="m" else f"{direction} · {change:+.1f} m³/s / ~1h")
            if code=="cox":
                diff=(135.33-row.value)*100
                pill(f"{abs(diff):.1f} cm {'below' if diff>=0 else 'above'} free spill",True)
                before=df[(df.time<=row.time-pd.Timedelta(hours=24))&(df.time>=row.time-pd.Timedelta(hours=24,minutes=interval))]
                if len(before) and before.value.notna().any():
                    pill(f"{(row.value-ds.latest(before).value)*100:+.1f} cm / ~24h")
            elif code=="crt":
                diff=(4.185-row.value)*100
                pill(f"{abs(diff):.1f} cm {'below' if diff>=0 else 'above'} 10-year level",True)
            elif code=="tso":
                crossed=[(v,n) for v,n in refs if row.value>=v]
                if crossed:
                    v,n=max(crossed)
                    pill(f"At or above {n} return flow ({v:g} m³/s)",True)
            if code=="puc2" and data.value.max()>0:
                decline=(1-row.value/data.value.max())*100
                pill(f"{decline:.0f}% below 72h peak")
            st.caption(f"72h peak: {num(data.value.max(),3 if unit=='m' else 1,unit)}")
        def graph():
            st.caption("Past 72 hours · "+unit)
            chart(data,unit,code,refs=refs,interval=interval,color="#188278" if code=="tso" else "#187ca4",x_window=(chart_start,chart_end),latest_dot=True)
        if compact:
            older=df[(df.time<=row.time-pd.Timedelta(hours=1))&(df.time>=row.time-pd.Timedelta(hours=1,minutes=interval))]
            trend="One-hour change unavailable"
            if len(older) and older.value.notna().any():
                change=row.value-ds.latest(older).value
                direction="Rising" if change>0 else "Falling" if change<0 else "Steady"
                trend=f"{direction} · {change:+.1f} m³/s / ~1h"
            peak=data.value.max()
            if code=="tso":
                crossed=[(v,n) for v,n in refs if row.value>=v]
                note=f"At or above {max(crossed)[1]} return flow" if crossed else "Below 2-year return flow"
                style=" ref" if crossed else ""
            else:
                note=f"{(1-row.value/peak)*100:.0f}% below 72h peak" if pd.notna(peak) and peak>0 and row.value<=peak else "72h peak unavailable"
                style=""
            st.markdown(f'<div class="tributary-metrics"><div class="metric-main">{num(row.value,1,unit)}</div><div class="trend-pill">{trend}</div><div class="trend-pill{style}">{note}</div><div class="metric-detail">72h peak: {num(peak,1,unit)}</div></div>',unsafe_allow_html=True)
            graph()
        else:
            l,r=st.columns([1,2])
            with l: metrics()
            with r: graph()
        if code=="cox":
            st.caption("Free spill is uncontrolled overflow, not a downstream flood threshold.")
        elif code=="crt":
            st.caption("10-year return level = 10% annual chance of reaching or exceeding it. Flooding can occur at lower levels.")
        elif code=="tso":
            st.caption("Return flows are statistical reference values, not warnings.")

def rain_panel(now):
    with st.container(border=True,key="panel_rain"):
        heading("Precipitation at Comox Dam")
        df,row=load_station("cmx",now)
        if df is None: return
        l,r=st.columns([1,2])
        with l:
            value,asof,flag=ds.rain_recent_valid(df,24)
            st.metric("Past 24 hours (rolling)",precip(value))
            if asof is not None and asof!=row.time:
                st.caption("Total through "+stamp(asof)+"; newer counter readings need validation.")
            any_flags=flag
            for n,label in [(48,"48 hours"),(168,"7 days")]:
                value,asof,flag=ds.rain_recent_valid(df,n)
                any_flags=any_flags or flag
                suffix=" · through "+stamp(asof) if asof is not None and asof!=row.time else ""
                st.caption(f"{label}: {precip(value)}"+suffix)
            coverage=(row.time-df.time.min()).total_seconds()/86400
            st.caption(f"Available record: {coverage:.1f} days.")
            if any_flags:
                st.caption("Provisional totals: short gaps or small counter corrections may occur. Larger resets are excluded.")
        with r:
            days=[]
            observed=df.dropna(subset=["value"]).sort_values("time")
            first=max(observed.time.iloc[0],row.time-pd.Timedelta(days=7))
            for day in pd.date_range(first.floor("D"),row.time.floor("D"),freq="D"):
                start=max(day,first)
                end=min(day+pd.Timedelta(days=1),row.time)
                value,gaps=ds.rain_between(df,start,end)
                if value is None and day==row.time.floor("D"):
                    recent=observed[(observed.time>=max(start,end-pd.Timedelta(hours=6)))&(observed.time<end)]
                    for earlier in recent.time.sort_values(ascending=False):
                        value,gaps=ds.rain_between(df,start,earlier)
                        if value is not None:
                            end=earlier
                            break
                if value is not None:
                    partial=start!=day or end!=day+pd.Timedelta(days=1)
                    status=("Partial through "+stamp(end) if partial else "Complete")+(" · provisional" if gaps else "")
                    days.append((day,value,status))
            st.caption("Daily precipitation totals (mm) · available days")
            if days:
                daily_df=pd.DataFrame(days,columns=["time","value","coverage"])
                fig=go.Figure(go.Bar(x=daily_df.time.dt.tz_localize(None),y=daily_df.value,
                    marker_color=["#42a4bb" if x.startswith("Partial") else "#187ca4" for x in daily_df.coverage],
                    text=daily_df.value.map(lambda x:f"{x:.0f}"),textposition="outside",
                    customdata=daily_df.coverage,hovertemplate="%{x|%b %d}: %{y:.0f} mm (%{customdata})<extra></extra>"))
                fig.update_layout(height=155,margin=dict(l=4,r=8,t=22,b=4),template="plotly_white",
                    xaxis=dict(tickformat="%b %d"),yaxis=dict(rangemode="tozero"),paper_bgcolor="white",plot_bgcolor="#f2f7fa")
                st.plotly_chart(fig,use_container_width=True,key="rain_daily",config={"displayModeBar":False})
                st.caption("Lighter bars are partial days. Totals use observed cumulative endpoints; missing boundaries or long gaps are omitted.")
            else: st.caption("No complete contiguous daily segments available.")
        with st.expander("Detailed rainfall history & data quality"):
            raw=df.dropna(subset=["value"]).copy()
            raw["change_mm"]=raw.value.diff()
            changes=raw[raw.change_mm<0].tail(10)
            if len(changes):
                st.caption("Recent downward counter changes (not negative rainfall):")
                st.dataframe(changes[["time","value","change_mm"]],hide_index=True,use_container_width=True)
            st.caption("Latest raw counter: "+num(row.value,0,"mm")+" at "+stamp(row.time))
            chart(window(ds.rain_series(df),row),"mm / 15 min","rain",bars=True,interval=15)
            selected=window(df,row).copy()
            valid=selected.dropna(subset=["value"])
            total,gaps=ds.rain_between(df,valid.time.iloc[0],valid.time.iloc[-1]) if len(valid)>1 else (None,False)
            if total is not None:
                selected["value"]=selected.value-valid.value.iloc[0]
                chart(selected,"mm","rain_cumulative",interval=15)
            else:
                st.caption("Cumulative chart unavailable due to missing readings or a counter reset.")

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

def precip(value):
    if value is None or pd.isna(value):
        return "Unavailable"
    return "<1 mm" if 0 < value < 1 else f"{value:.0f} mm"

def weather_icon(code):
    if code==0: return "☀️"
    if code in (1,2): return "⛅"
    if code==3: return "☁️"
    if code in (45,48): return "🌫️"
    if code in (51,53,55,56,57,61,63,65,66,67,80,81,82): return "🌧️"
    if code in (71,73,75,77,85,86): return "❄️"
    if code in (95,96,99): return "⛈️"
    return "—"

def weather_panel(now):
    try:
        (current, df), fetched = weather("Courtenay")
        st.caption(f"Open-Meteo modelled conditions: {stamp(current['time'])} · retrieved {stamp(fetched)}")
        a,b,c = st.columns(3)
        code = current.get("weather_code")
        a.metric(weather_icon(code)+" "+condition(code), num(current.get("temperature_2m"),0,"°C"))
        b.metric("Next 24h precipitation", precip(forecast_sum(df,now,24)))
        c.metric("Next 48h precipitation", precip(forecast_sum(df,now,48)))
        st.caption(f"Recent modelled precipitation: {precip(current.get('precipitation'))} · wind: {num(current.get('wind_speed_10m'),0,'km/h')}")
        st.markdown("**Three-day outlook**")
        # Precipitation is accumulated over the preceding hour; assign midnight
        # precipitation to the previous local day. Temperatures are instantaneous.
        forecast_start = 1 if now.hour >= 18 else 0
        forecast_end = pd.Timestamp(now).normalize()+pd.Timedelta(days=forecast_start+3)
        for offset in range(forecast_start,forecast_start+3):
            day = now.date()+timedelta(days=offset)
            local = df[df.time.dt.date==day]
            rain = df[(df.time-pd.Timedelta(hours=1)).dt.date==day]
            total = rain.precipitation.sum() if len(rain)==24 and rain.precipitation.notna().all() else None
            codes = pd.concat([local.weather_code,rain.weather_code]).dropna()
            code = int(codes.max()) if len(codes) else None
            x,y,z,w=st.columns([1.3,1.3,1.5,1])
            x.markdown("**"+("Today" if offset==0 else day.strftime("%a %b %d"))+"**")
            y.write(weather_icon(code)+" "+condition(code))
            z.write(f"{num(local.temperature_2m.max(),0,'°C')} / {num(local.temperature_2m.min(),0,'°C')}" if len(local) else "Unavailable")
            w.write(precip(total))
        st.caption("Daily high / low and total precipitation (including snow water equivalent). Today includes earlier modelled hours.")
        future = df[(df.time>now)&(df.time<=forecast_end)].copy()
        with st.expander("Hourly precipitation forecast"):
            chart(future.rename(columns={"precipitation":"value"}), "mm/h", "weather_courtenay", bars=True)
        if future.freezing_level_height.notna().any():
            st.caption("Forecast freezing level: "+num(future.freezing_level_height.min(),0,"m")+" to "+num(future.freezing_level_height.max(),0,"m")+" above sea level (3 days).")
    except Exception:
        st.warning("Weather forecast temporarily unavailable.")

@st.fragment(run_every="15m")
def dashboard():
    now=datetime.now(ds.PT)
    # Keep the banner inside the refreshing fragment so the timestamp updates
    # with the observations. Forecast and tide times must not set this label.
    observation_times=[]
    for station in ds.STATIONS:
        try:
            observed=ds.latest(observations(station)).time
            if pd.notna(observed) and observed <= now+timedelta(minutes=5):
                observation_times.append(observed)
        except Exception:
            pass
    if observation_times:
        latest_obs=max(observation_times)
        date_label=latest_obs.strftime("%b %d, %Y").upper()
        time_label="DATA THROUGH "+latest_obs.strftime("%I:%M %p PT").lstrip("0")
    else:
        date_label=now.strftime("%b %d, %Y").upper()
        time_label="OBSERVATIONS UNAVAILABLE"
    st.markdown(f"""
<div class="water-header">
<div class="hero-top">
<div>
<div class="brand"><a href="https://www.cumberlandmatters.com/" target="_blank" rel="noopener">CUMBERLAND MATTERS</a></div>
<p class="byline">INDEPENDENT LOCAL WRITING BY KEVIN SNADEN</p>
</div>
<div class="update-stamp">
<div class="update-date">{date_label}</div>
<div class="update-time">{time_label}</div>
</div>
</div>
<h1>Comox Valley Water Monitor</h1>
<p>Rainfall · Reservoir · Tributaries · Courtenay River · Harbour</p>
</div>
""", unsafe_allow_html=True)
    rain_panel(now)
    readings("cox",now,[(135.33,"Free spill · 135.330 m")])
    st.markdown('<div class="flow-split"><div>↓ &nbsp; Reservoir outflow</div><div>Separate watershed</div></div>',unsafe_allow_html=True)
    ends=[]
    for code in ("puc2","tso"):
        try: ends.append(ds.latest(observations(code)).time)
        except Exception: pass
    shared_end=max(ends) if ends else pd.Timestamp(now)
    left,right=st.columns(2)
    with left:
        readings("puc2",now,compact=True,shared_end=shared_end)
    with right:
        readings("tso",now,[(185.2,"2-year"),(235.5,"5-year"),(262.0,"10-year")],compact=True,shared_end=shared_end)
    arrow("Confluence",confluence=True)
    readings("crt",now,[(4.185,"10-year · 4.185 m")])
    arrow("Downstream to the estuary")
    with st.container(border=True,key="panel_tides"):
        heading("Comox Harbour · predicted tides")
        try:
            hilo,continuous,fetched=tides(now.date().isoformat())
            end=pd.Timestamp(now).normalize()+pd.Timedelta(days=4)
            # Classify peaks and troughs relative to neighboring predicted extremes.
            classified=hilo.copy()
            classified["high"]=(classified.value>classified.value.shift(1))&(classified.value>classified.value.shift(-1))
            classified["low"]=(classified.value<classified.value.shift(1))&(classified.value<classified.value.shift(-1))
            upcoming_labels=[]
            for kind in ("high","low"):
                upcoming=classified[(classified.time>=now)&classified[kind]]
                if len(upcoming):
                    first=upcoming.iloc[0]
                    upcoming_labels.append(f"Next {kind}: {num(first.value,3,'m')} · {stamp(first.time)}")
                else:
                    upcoming_labels.append(f"Next {kind}: unavailable")
            st.caption(" | ".join(upcoming_labels))
            st.caption("Highest upcoming tide · next three dates")
            highs=classified[(classified.time>=now)&(classified.time<end)&classified.high]
            dates=list(dict.fromkeys(highs.time.dt.date))[:3]
            if dates:
                end=pd.Timestamp(dates[-1],tz=ds.PT)+pd.Timedelta(days=1)
            future=hilo[(hilo.time>=now)&(hilo.time<end)].copy()
            for col,day in zip(st.columns(3),dates):
                options=highs[highs.time.dt.date==day]
                with col:
                    if len(options):
                        high=options.loc[options.value.idxmax()]
                        day_label=day.strftime("%a %b %d")
                        time_label=high.time.strftime("%I:%M %p PT").lstrip("0")
                        height_label=num(high.value,3,"m")
                        st.markdown(f'<div class="tide-card"><div class="tide-day">{day_label}</div><div class="tide-time">{time_label}</div><div class="tide-height">{height_label}</div></div>',unsafe_allow_html=True)
                    else:
                        st.metric(day.strftime("%a %b %d"),"—")
            st.caption(f"CHS 07965 · retrieved {stamp(fetched)} · heights above chart datum.")
            if continuous is not None:
                chart(continuous[(continuous.time>=now)&(continuous.time<end)],"m","tide",refs=[(4.77,"MHHW · 4.77 m")],tide_points=future)
            else:
                st.info("Continuous predictions unavailable; showing predicted high/low points only.")
                chart(future,"m","tide_hilo",refs=[(4.77,"MHHW · 4.77 m")],markers=True)
            with st.expander("All predicted high and low tides"):
                st.dataframe(future.assign(Time=future.time.dt.strftime("%a %b %d %H:%M PT")).rename(columns={"value":"Predicted height (m)"})[["Time","Predicted height (m)"]],hide_index=True,use_container_width=True)
        except Exception:
            st.warning("Tide predictions temporarily unavailable.")
        st.caption("Mean Higher High Water: 4.77 m (CHS station 07965; chart datum), a tidal reference, not a flood threshold. High tides can slow drainage into the estuary. Actual levels may differ due to weather and storm surge. Not for navigation.")
    with st.container(border=True,key="panel_weather"):
        heading("Courtenay · weather outlook")
        weather_panel(now)
        st.caption("Modelled forecast, not measured precipitation.")
    with st.container(border=True,key="panel_sources"):
        heading("Official sources")
        st.markdown("**Alerts and emergency updates** · [CVRD emergency updates](https://www.comoxvalleyrd.ca/eoc) · [Environment Canada weather alerts](https://weather.gc.ca/warnings/index_e.html?prov=bc) · [BC River Forecast Centre](https://bcrfc.env.gov.bc.ca/warnings/)")
        st.markdown("**Data sources** · [BC Hydro hydrometric data](https://www.bchydro.com/info/res_hydromet/) · [CHS Comox 07965](https://tides.gc.ca/en/stations/07965) · [Open-Meteo forecasts](https://open-meteo.com/)")
        st.caption("Auto-refreshes every 15 minutes while open. River and reservoir charts show 72 hours. The banner shows the newest available station observation; individual readings may be older. Independent monitoring, not an official warning or forecast. All times Pacific (UTC−7). Provisional observations may be revised; return levels are not safety thresholds. Check official notices for decisions. Not affiliated with the data providers.")
        st.markdown("[Cumberland Matters](https://www.cumberlandmatters.com/)")

dashboard()
