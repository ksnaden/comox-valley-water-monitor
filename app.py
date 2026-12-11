"""Cumberland Matters · Comox Valley Water Monitor."""
from datetime import datetime, timedelta
from pathlib import Path
from html import escape
import base64
import math
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import data_sources as ds
from watershed_map import watershed_svg

WATER_BLUE = "#187ca4"
WATER_FILL = "rgba(24,124,164,.15)"
CHART_TIME = "%{x|%b %d, %-I:%M %p} PT"

st.set_page_config(page_title="Comox Valley Water Monitor", page_icon="🌊", layout="wide")
# Use the original local photograph, with a plain navy fallback.
hero_css = ""
for photo, mime in [(Path(__file__).parent/"assets"/"comox-lake.png", "image/png"),
                    (Path(__file__).parent/"assets"/"comox-lake.jpg", "image/jpeg")]:
    if photo.is_file():
        encoded = base64.b64encode(photo.read_bytes()).decode("ascii")
        hero_css = (".water-header { min-height:172px; display:flex; flex-direction:column; "
                    "justify-content:center; background-image:linear-gradient(90deg, "
                    "rgba(12,38,54,.87), rgba(12,38,54,.24)),url(data:"
                    +mime+";base64,"+encoded+"); background-size:cover; "
                    "background-position:center 23%; }")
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
[data-testid="stCaptionContainer"],[data-testid="stCaptionContainer"] p,[data-testid="stCaptionContainer"] span {color:#50646d !important;opacity:1 !important;line-height:1.35;}
[class*="st-key-panel_"] [data-testid="stVerticalBlock"] {gap:.3rem;}
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {gap:.55rem;}
[class*="st-key-panel_"] [data-testid="stVerticalBlockBorderWrapper"] {padding:.55rem;}
[class*="st-key-panel_"] [data-testid="stMarkdownContainer"] p {margin-bottom:.15rem;}
[class*="st-key-panel_"] [data-testid="stMetric"] {gap:.12rem;}
[class*="st-key-panel_"] [data-testid="stMetricValue"] {line-height:1.12;}
.trend-pill {margin:1px 0;padding:3px 8px;}
.panel-heading {display:flex;align-items:center;justify-content:space-between;gap:5px 10px;flex-wrap:wrap;}
.panel-heading .station-title {display:flex;align-items:center;gap:6px;flex:1 1 auto;}
.panel-heading .station-time {font-size:.72rem;font-weight:500;color:#e5f1f6;letter-spacing:0;text-transform:none;white-space:nowrap;}
.station-metrics {display:flex;flex-direction:column;gap:5px;padding:3px 0 1px;}
.station-metrics .metric-main {font-size:clamp(1.65rem,3.25vw,2.65rem);font-weight:750;line-height:1.18;color:#086b98;margin:0 0 4px;}
.station-metrics .trend-pill {margin:0;padding:5px 9px;line-height:1.3;min-height:1.3em;}
.station-metrics.compact {min-height:100px;}
.rain-metrics {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;margin:4px 0;}
.rain-card {background:#deeff3;border:1px solid #c5dce5;border-radius:7px;padding:8px 5px;text-align:center;min-width:0;}
.rain-card .rain-label {font-size:.78rem;font-weight:700;color:#10394b;}
.rain-card .rain-value {font-size:clamp(1rem,1.8vw,1.45rem);font-weight:750;line-height:1.25;color:#086b98;margin:3px 0;}
.rain-card .rain-value.unavailable {font-size:.82rem;overflow-wrap:anywhere;}
.rain-card .rain-asof {font-size:.7rem;line-height:1.3;color:#435d69;margin-top:4px;}
@media(max-width:640px){.station-metrics.compact{min-height:0;}.panel-heading .station-time{font-size:.68rem;}}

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
.weather-metrics {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:3px 0;}
.weather-card {background:#deeff3;border-radius:7px;padding:8px 6px;text-align:center;min-width:0;}
.weather-card .weather-label {font-size:.8rem;font-weight:700;line-height:1.3;color:#10394b;}
.weather-card .weather-value {font-size:clamp(1.12rem,2.3vw,1.85rem);font-weight:750;line-height:1.25;color:#086b98;margin:2px 0;overflow-wrap:anywhere;}
.weather-card .weather-detail {font-size:.75rem;line-height:1.25;color:#435d69;}
.weather-days {width:100%;border-collapse:collapse;font-size:.88rem;line-height:1.3;color:#10394b;}
.weather-days caption {text-align:left;font-weight:700;padding:4px 0;color:#10394b;}
.weather-days th,.weather-days td {padding:5px 6px;border-bottom:1px solid #dce7ec;vertical-align:middle;}
.weather-days th {text-align:left;font-weight:650;}
.weather-days thead {background:#f2f7fa;}
.weather-days td:nth-child(n+3),.weather-days thead th:nth-child(n+3) {text-align:right;}
.watershed-map svg {display:block;width:min(100%,420px);height:auto;margin:0 auto;}
.watershed-map .waterways {fill:none;stroke:#187ca4;stroke-width:2.5;stroke-linejoin:round;marker-end:url(#flow-tip);}
.watershed-map .gauge {fill:white;stroke:#187ca4;stroke-width:2.4;}
.watershed-map .dam {fill:#10394b;stroke:#10394b;stroke-width:2;}
.watershed-map .lake {fill:#deeff3;stroke:#187ca4;stroke-width:1.5;}
.watershed-map .name {fill:#10394b;font-size:12px;font-weight:700;}
.watershed-map .reading {fill:#086b98;font-size:12px;font-weight:700;}
.watershed-map .detail {fill:#435d69;font-size:11px;}
.watershed-map a {text-decoration:none;cursor:pointer;}
.watershed-map a:focus .name,.watershed-map a:hover .name {text-decoration:underline;}
.panel-heading[id] {scroll-margin-top:4rem;}
@media(max-width:520px){
    .weather-metrics {gap:5px;}
    .weather-card .weather-label {font-size:.72rem;overflow-wrap:anywhere;}
    .weather-days {font-size:.76rem;}
    .weather-days th,.weather-days td {padding:5px 3px;}
}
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
def observations(_now, stations):
    return ds.watershed_observations(_now, stations)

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
    return t.strftime("%b %d · ") + t.strftime("%I:%M %p PT").lstrip("0")

def num(value, digits=1, unit=""):
    return "Unavailable" if value is None or pd.isna(value) else f"{value:,.{digits}f} {unit}".strip()

def chart(df, unit, key, refs=(), bars=False, interval=None, markers=False, tide_points=None, height=165, daily=False, color=WATER_BLUE, x_window=None, latest_dot=False):
    data = df.copy()
    if interval and len(data):
        data = ds.add_plot_gaps(data, interval)
    x = data.time.dt.tz_localize(None)
    kwargs = dict(x=x, y=data.value, hovertemplate=CHART_TIME+"<br>%{y:.3f} "+unit+"<extra></extra>")
    elevation=key in ("cox","crt")
    valid=data.dropna(subset=["value"])
    # Elevation charts use a local baseline, rather than forcing a zero-metre axis.
    # Each shaded segment ends at an actual gap; no data are interpolated.
    bounds=None
    if elevation and len(valid):
        extrema=valid.value.tolist()+[v for v,_ in refs]
        low,high=min(extrema),max(extrema)
        span=max(high-low,0.1)
        step=0.5 if span>=1 else 0.1
        baseline=math.floor((low-span*.06)/step)*step
        bounds=[baseline,high+max(span*.10,step*.20)]
    else:
        baseline=min(0,float(valid.value.min())) if len(valid) else 0
    if bars:
        fig=go.Figure(go.Bar(**kwargs,marker_color=color))
    elif markers:
        fig=go.Figure(go.Scatter(**kwargs,mode="markers",marker=dict(color=color,size=7)))
    else:
        fig=go.Figure()
        fillcolor=WATER_FILL
        groups=data.value.isna().cumsum()
        for _,segment in data[data.value.notna()].groupby(groups):
            sx=segment.time.dt.tz_localize(None)
            if len(segment)>1:
                fig.add_trace(go.Scatter(x=sx,y=[baseline]*len(segment),mode="lines",
                    line=dict(width=0),hoverinfo="skip",showlegend=False))
                fig.add_trace(go.Scatter(x=sx,y=segment.value,mode="lines",
                    line=dict(color=color,width=2.2),fill="tonexty",fillcolor=fillcolor,
                    connectgaps=False,hovertemplate=kwargs["hovertemplate"]))
            else:
                fig.add_trace(go.Scatter(x=sx,y=segment.value,mode="markers",
                    marker=dict(color=color,size=5),hovertemplate=kwargs["hovertemplate"]))
    show_elevation_label = key == "cox" and latest_dot and not valid.empty
    if latest_dot and not valid.empty:
        last = valid.iloc[-1]
        fig.add_trace(go.Scatter(x=[last.time.tz_localize(None)],y=[last.value],
            mode="markers",marker=dict(color=color,size=8,line=dict(color="#ffffff",width=1)),
            hovertemplate=CHART_TIME+"<br>%{y:.3f} "+unit+"<extra>Latest observation</extra>"))
        if show_elevation_label:
            fig.add_annotation(
                xref="paper", x=1, yref="y", y=last.value, xanchor="left", xshift=5,
                text=f"<b>{num(last.value, 3, unit)}</b>", showarrow=False,
                font=dict(color="#086b98", size=12),
            )
    if tide_points is not None and len(tide_points):
        fig.add_trace(go.Scatter(x=tide_points.time.dt.tz_localize(None), y=tide_points.value,
            mode="markers", marker=dict(color="#10394b",size=6),
            hovertemplate=CHART_TIME+"<br>%{y:.3f} m<extra>High / low tide</extra>"))
    # Center each Tsolum label on its own line so nearby lines cannot be mistaken for it.
    tsolum_positions = {"2-year": (0.02, "left"), "5-year": (0.5, "center"), "10-year": (0.98, "right")}
    for level, label in refs:
        if key == "tso" and label in tsolum_positions:
            label_x, anchor = tsolum_positions[label]
            fig.add_hline(y=level, line_dash="dash", line_color="#b46e28")
            fig.add_annotation(
                text=label, xref="paper", x=label_x, yref="y", y=level,
                xanchor=anchor, yanchor="middle", showarrow=False,
                bgcolor="#f2f7fa", borderpad=1, font=dict(color="#85530b", size=11),
            )
        else:
            fig.add_hline(
                y=level, line_dash="dash", line_color="#b46e28",
                annotation_text=label, annotation_position="top left",
            )
    fig.update_layout(height=height, margin=dict(l=4,r=72 if show_elevation_label else 12,t=18,b=4),
                      yaxis_title=None if key in ds.PRIMARY else unit,
                      xaxis=dict(type="date", tickformat="%b %d" if daily else "%-I:%M %p\n%b %d"),
                      showlegend=False, hovermode="closest", template="plotly_white", yaxis=dict(rangemode="normal", fixedrange=False),
                      font=dict(color="#10394b"), paper_bgcolor="white", plot_bgcolor="#f2f7fa")
    if bounds is not None:
        fig.update_yaxes(range=bounds)
    if x_window is not None:
        fig.update_xaxes(
            range=[pd.Timestamp(v).tz_localize(None) for v in x_window],
            dtick=12 * 60 * 60 * 1000, tickformat="%-I %p\n%b %d",
        )
    st.plotly_chart(fig, use_container_width=True, key=key, config={"displaylogo":False,"displayModeBar":False})

def station_notice(row,now):
    if row is None:
        st.warning("Readings temporarily unavailable.")
        return
    age=(now-row.time).total_seconds()/60
    if age > 90:
        st.warning(ds.reading_age(row.time, now) + ".")

def heading(label, bridge=False, observed=None, anchor=None):
    icon = ('<svg class="bridge-icon" viewBox="0 0 48 25" aria-hidden="true" fill="none" stroke="#9dd9c8" stroke-width="1.7" stroke-linejoin="round">'
            '<path d="M2 20H46M4 18L11 5H37L44 18M4 18H44M11 5L18 18L24 5L30 18L37 5M11 5V18M24 5V18M37 5V18M2 23H46"/></svg>') if bridge else ""
    when=""
    if observed is not None:
        date=observed.strftime("%b %d")
        clock=observed.strftime("%I:%M %p").lstrip("0")
        when=f'<span class="station-time">Observed {date} · {clock} PT</span>'
    anchor_html = f' id="{escape(anchor, quote=True)}"' if anchor else ""
    st.markdown(f'<div class="panel-heading"{anchor_html}><span class="station-title">{icon}{label}</span>{when}</div>',unsafe_allow_html=True)

def pill(label, reference=False):
    st.markdown(f'<div class="trend-pill{" ref" if reference else ""}">{label}</div>',unsafe_allow_html=True)

def arrow(label, confluence=False):
    if confluence:
        svg=f'<svg viewBox="0 0 600 30" preserveAspectRatio="none" aria-hidden="true"><path d="M150 1V10H300" stroke="{WATER_BLUE}" stroke-width="2" fill="none" vector-effect="non-scaling-stroke"/><path d="M450 1V10H300V22" stroke="{WATER_BLUE}" stroke-width="2" fill="none" vector-effect="non-scaling-stroke"/><path d="M295 21L300 29L305 21Z" fill="{WATER_BLUE}"/></svg>'
        st.markdown(f'<div class="flow-diagram">{svg}</div><div class="flow-arrow">{label}</div>',unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="flow-arrow">↓ &nbsp;{label}</div>',unsafe_allow_html=True)

def change_label(df, row, interval, unit, period=24):
    duration = "1 hour" if period == 1 else f"{period} hours"
    change = ds.change_since(df, row, period, interval)
    if change is None:
        return f"{period}-hour change unavailable"
    delta, exact = change
    if not exact:
        duration = "about " + duration
    display_unit="cm" if unit=="m" else unit
    magnitude=abs(delta)*(100 if unit=="m" else 1)
    if magnitude<0.05:
        return f"No change in {duration}"
    direction = "Up" if delta > 0 else "Down"
    amount = "less than 1" if magnitude < 0.5 else f"{magnitude:,.0f}"
    return f"{direction} {amount} {display_unit} in {duration}"

def readings(snapshot, code, now, refs=(), compact=False, shared_end=None):
    names={"cox":"Comox Lake reservoir","puc2":"Puntledge River at Courtenay",
           "tso":"Tsolum River near Courtenay","crt":"Courtenay River · 5th Street Bridge"}
    name,unit,interval=ds.STATIONS[code]
    anchors = {"cox": "comox-lake", "puc2": "puntledge", "tso": "tsolum", "crt": "courtenay-bridge"}
    with st.container(border=True,key="panel_"+code):
        df, row = ds.available_measurement(snapshot, code, now)
        heading(names[code], bridge=code=="crt", observed=row.time if row is not None else None,
                anchor=anchors[code])
        station_notice(row,now)
        if df is None: return
        chart_end=shared_end if shared_end is not None else row.time
        chart_start=chart_end-pd.Timedelta(hours=hours)
        data=df[(df.time>=chart_start)&(df.time<=chart_end)].copy()
        trend=change_label(df,row,interval,unit)
        reference=False
        if code=="cox":
            diff=(135.33-row.value)*100
            note=f"{abs(diff):.1f} cm {'below' if diff>=0 else 'above'} free spill"
            reference=True
        elif code=="crt":
            diff=(4.185-row.value)*100
            note=f"{abs(diff):.1f} cm {'below' if diff>=0 else 'above'} 10-year level"
            reference=True
        elif code=="tso":
            crossed=[(v,n) for v,n in refs if row.value>=v]
            if crossed:
                v,n=max(crossed)
                note=f"At or above {n} return flow ({v:g} m³/s)"
                reference=True
            else:
                note="Below 2-year return flow (185.2 m³/s)"
        else:
            peak=data.value.max()
            if pd.notna(peak) and peak>0 and row.value<=peak:
                decline=(1-row.value/peak)*100
                peak_label = f"the 72-hour peak ({peak:,.0f} m³/s)"
                note = f"{decline:.0f}% below {peak_label}" if decline >= .5 else f"At {peak_label}"
            else:
                note="72-hour peak unavailable"
        def metrics():
            cls=" compact" if compact else ""
            style=" ref" if reference else ""
            value=num(row.value,3 if unit=="m" else 1,unit)
            st.markdown(f'<div class="station-metrics{cls}"><div class="metric-main">{value}</div><div class="trend-pill{style}">{note}</div><div class="trend-pill">{trend}</div></div>',unsafe_allow_html=True)
        def graph():
            if code == "cox":
                label = f"**Reservoir elevation ({unit})** · Recorded observations"
            elif code == "crt":
                label = f"**River level ({unit})**"
            else:
                label = f"**Discharge ({unit})**"
            st.caption(label + " · Past 72 hours")
            chart(data,unit,code,refs=refs,interval=interval,x_window=(chart_start,chart_end),latest_dot=True)
        if compact:
            metrics()
            graph()
        else:
            left,right=st.columns([1,2])
            with left: metrics()
            with right: graph()
        if code=="cox":
            st.caption("Free spill is uncontrolled overflow, not a flood threshold.")
        elif code=="crt":
            st.caption("10-year level = 10% annual chance of reaching or exceeding it. Flooding can occur at lower levels.")
        elif code=="tso":
            st.caption("Return flows are reference levels, not flood warnings.")

def rain_panel(snapshot, now):
    with st.container(border=True,key="panel_rain"):
        df,row=ds.available_measurement(snapshot,"cmx",now)
        heading("Precipitation at Comox Dam",observed=row.time if row is not None else None)
        station_notice(row,now)
        if df is None: return
        l,r=st.columns([1,2])
        with l:
            cards = []
            has_older_total = False
            has_flagged_total = False
            for duration, label in [(24, "24h"), (48, "48h"), (168, "7d")]:
                value, asof, flagged = ds.rain_recent_valid(df, duration)
                available = value is not None and pd.notna(value)
                has_flagged_total = has_flagged_total or (available and flagged)
                when = ""
                if available and asof is not None and asof < row.time:
                    date = asof.strftime("%b %d")
                    clock = asof.strftime("%I:%M %p PT").lstrip("0")
                    when = f'<div class="rain-asof">As of {date}<br>{clock}</div>'
                    has_older_total = True
                state = "" if available else " unavailable"
                cards.append(
                    f'<div class="rain-card"><div class="rain-label">{label}</div>'
                    f'<div class="rain-value{state}">{escape(precip(value))}</div>{when}</div>'
                )
            st.html('<div class="rain-metrics">' + "".join(cards) + '</div>')
            notes = []
            if has_older_total:
                notes.append("An “As of” time means a newer total couldn’t be verified.")
            if has_flagged_total:
                notes.append("Some totals use readings with brief gaps or small gauge adjustments.")
            if notes:
                st.caption(" ".join(notes))
        with r:
            days = []
            missing_days = []
            observed = df.dropna(subset=["value"]).sort_values("time")
            window_start = row.time - pd.Timedelta(days=7)
            first = max(observed.time.iloc[0], window_start)
            latest_day = row.time.floor("D")
            last_day_with_elapsed_time = (row.time - pd.Timedelta(nanoseconds=1)).floor("D")
            for day in pd.date_range(window_start.floor("D"), last_day_with_elapsed_time, freq="D"):
                day_end = day + pd.Timedelta(days=1)
                start = max(day, first)
                end = min(day_end, row.time)
                value, flagged = ds.rain_between(df, start, end)
                if value is None and day == latest_day:
                    recent = observed[(observed.time >= max(start, end - pd.Timedelta(hours=6))) & (observed.time < end)]
                    for earlier in recent.time.sort_values(ascending=False):
                        value, flagged = ds.rain_between(df, start, earlier)
                        if value is not None:
                            end = earlier
                            break
                plot_day = day.tz_localize(None)
                if value is None:
                    missing_days.append(plot_day)
                else:
                    partial = start != day or end != day_end
                    status = "Partial through " + stamp(end) if partial else "Complete"
                    if flagged:
                        status += " · provisional"
                    days.append((plot_day, value, status))
            st.caption("Daily precipitation (mm)")
            fig = go.Figure()
            chart_notes = []
            if days:
                daily_df = pd.DataFrame(days, columns=["time", "value", "coverage"])
                partial_days = daily_df.coverage.str.startswith("Partial")
                fig.add_bar(
                    x=daily_df.time, y=daily_df.value,
                    marker_color=["#42a4bb" if partial else WATER_BLUE for partial in partial_days],
                    text=daily_df.value.map(lambda value: f"{value:.0f}"), textposition="outside",
                    customdata=daily_df.coverage,
                    hovertemplate="%{x|%b %d}: %{y:.0f} mm (%{customdata})<extra></extra>",
                )
                if partial_days.any():
                    chart_notes.append("Lighter bars show part of a day.")
            if missing_days:
                fig.add_scatter(
                    x=missing_days, y=[0] * len(missing_days), mode="markers",
                    marker=dict(symbol="x", size=8, color="#50646d"),
                    cliponaxis=False, hovertemplate="%{x|%b %d}: daily total unavailable<extra></extra>",
                )
                chart_notes.append("× means the daily total is unavailable.")
            fig.update_layout(
                height=155, margin=dict(l=4,r=8,t=22,b=4), template="plotly_white",
                xaxis=dict(tickformat="%b %d"), yaxis=dict(rangemode="tozero"),
                showlegend=False, paper_bgcolor="white", plot_bgcolor="#f2f7fa",
            )
            if not days:
                fig.update_yaxes(range=[0, 1], showticklabels=False)
            st.plotly_chart(fig, use_container_width=True, key="rain_daily", config={"displayModeBar":False})
            if chart_notes:
                st.caption(" ".join(chart_notes))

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
        (current, df), _ = weather("Courtenay")
        code = current.get("weather_code")
        wind = current.get("wind_speed_10m")
        summary = [
            ("Now · " + weather_icon(code) + " " + condition(code),
             num(current.get("temperature_2m"), 0, "°C"), "Wind " + num(wind, 0, "km/h") if pd.notna(wind) else ""),
            ("Next 24h precipitation", precip(forecast_sum(df, now, 24)), ""),
            ("Next 48h precipitation", precip(forecast_sum(df, now, 48)), ""),
        ]
        cards = []
        for label, value, detail in summary:
            detail_html = f'<div class="weather-detail">{escape(detail)}</div>' if detail else ""
            cards.append(
                f'<div class="weather-card"><div class="weather-label">{escape(label)}</div>'
                f'<div class="weather-value">{escape(value)}</div>{detail_html}</div>'
            )
        st.html('<div class="weather-metrics">' + "".join(cards) + '</div>')

        rows = []
        # Precipitation is accumulated over the preceding hour; assign midnight
        # precipitation to the previous local day. Temperatures are instantaneous.
        forecast_start = 1 if now.hour >= 18 else 0
        forecast_end = pd.Timestamp(now).normalize() + pd.Timedelta(days=forecast_start + 3)
        for offset in range(forecast_start, forecast_start + 3):
            day = now.date() + timedelta(days=offset)
            local = df[df.time.dt.date == day]
            rain = df[(df.time - pd.Timedelta(hours=1)).dt.date == day]
            total = rain.precipitation.sum() if len(rain) == 24 and rain.precipitation.notna().all() else None
            codes = pd.concat([local.weather_code, rain.weather_code]).dropna()
            code = int(codes.max()) if len(codes) else None
            date_label = "Today" if offset == 0 else day.strftime("%a %b %d")
            conditions = weather_icon(code) + " " + condition(code)
            temperatures = local.temperature_2m.dropna()
            high_low = f"{temperatures.max():.0f}° / {temperatures.min():.0f}°" if len(temperatures) else "—"
            rows.append(
                f'<tr><th scope="row">{date_label}</th><td>{escape(conditions)}</td>'
                f'<td>{high_low}</td><td>{escape(precip(total))}</td></tr>'
            )
        st.html(
            '<table class="weather-days"><caption>Three-day outlook</caption>'
            '<thead><tr><th scope="col">Day</th><th scope="col">Conditions</th>'
            '<th scope="col">High / low (°C)</th><th scope="col">Precipitation</th></tr></thead>'
            '<tbody>' + "".join(rows) + '</tbody></table>'
        )
        st.caption(f"Open-Meteo forecast · Conditions at {stamp(current['time'])}. Daily totals include snow as water.")
        future = df[(df.time > now) & (df.time <= forecast_end)].copy()
        with st.expander("Hourly precipitation forecast"):
            chart(future.rename(columns={"precipitation":"value"}), "mm/h", "weather_courtenay", bars=True)
            if future.freezing_level_height.notna().any():
                low = num(future.freezing_level_height.min(), 0, "m")
                high = num(future.freezing_level_height.max(), 0, "m")
                st.caption(f"Freezing level over the outlook period: {low} to {high} above sea level.")
    except Exception:
        st.warning("Weather forecast temporarily unavailable.")

def watershed_overview(snapshot, now):
    with st.container(border=True, key="panel_watershed"):
        heading("Watershed overview")
        network, summary = st.columns([3, 2])
        with network:
            st.markdown(watershed_svg(snapshot, now, stamp), unsafe_allow_html=True)
        with summary:
            st.caption("Downstream flow follows the blue lines. Arrows next to readings show the 24-hour change.")
            puntledge, _ = ds.available_measurement(snapshot, "puc2", now)
            tsolum, _ = ds.available_measurement(snapshot, "tso", now)
            matched = None
            if puntledge is not None and tsolum is not None:
                start = now - pd.Timedelta(hours=hours)
                matched = ds.comparable_discharge(puntledge[puntledge.time >= start], tsolum[tsolum.time >= start])
            st.markdown("**Estimated discharge entering the Courtenay River**")
            if matched is not None and not matched.empty:
                row = matched.iloc[-1]
                st.metric("Puntledge + Tsolum", num(row.value, 0, "m³/s"), label_visibility="collapsed")
                st.caption("Both gauges at " + stamp(row.time))
                station_notice(row, now)
            else:
                st.caption("No matching Puntledge and Tsolum readings in the past 72 hours.")
            st.caption("The estimate adds readings from the same time. Browns River is already included in the lower Puntledge reading. Travel time and runoff below the gauges can affect the flow at the confluence.")
            st.caption("[Watershed and gauge locations · CVRD flood mapping](https://www.comoxvalleyrd.ca/sites/default/files/2023-01/Appendix%20D%20TM3B%20Courtenay%20River%20Fluvial%20Modelling%2020210423_compressed.pdf#page=6)")

def cruickshank_panel(snapshot, now):
    with st.container(border=True, key="panel_cru"):
        frame, row = ds.available_measurement(snapshot, "cru", now)
        heading("Cruickshank River · upper watershed", observed=row.time if row is not None else None,
                anchor="cruickshank")
        station_notice(row, now)
        if row is not None:
            left, right = st.columns([1, 2])
            with left:
                st.metric("Discharge", num(row.value, 1, "m³/s"))
                pill(change_label(frame, row, 5, "m³/s", period=1))
                pill(change_label(frame, row, 5, "m³/s"))
            with right:
                end = row.time
                start = end - pd.Timedelta(hours=hours)
                st.caption("**Discharge (m³/s)** · Past 72 hours")
                chart(frame[frame.time >= start], "m³/s", "cru", interval=5,
                      x_window=(start, end), latest_dot=True)
        st.caption("Cruickshank is one of several rivers and creeks that feed Comox Lake.")

def discharge_comparison(snapshot, now, end):
    series = [
        ("puc2", "Lower Puntledge", "#187ca4", "solid"),
        ("tso", "Tsolum River", "#28517b", "solid"),
        ("brn", "Browns River", "#267c73", "dot"),
        ("pud2", "Puntledge below diversion", "#755b94", "dash"),
    ]
    with st.container(border=True, key="panel_comparison"):
        heading("River discharge comparison", anchor="discharge-comparison")
        st.caption("**Discharge (m³/s)** · Past 72 hours")
        start = end - pd.Timedelta(hours=hours)
        fig = go.Figure()
        missing = []
        for code, name, color, dash in series:
            frame, row = ds.available_measurement(snapshot, code, now)
            if row is None or row.time < start:
                missing.append(name)
                continue
            window = frame[(frame.time >= start) & (frame.time <= end)]
            window = ds.add_plot_gaps(window, 5)
            fig.add_scatter(
                x=window.time.dt.tz_localize(None), y=window.value, name=name,
                mode="lines+markers" if window.value.count() == 1 else "lines",
                line=dict(color=color, dash=dash, width=2), connectgaps=False,
                hovertemplate=CHART_TIME + "<br>%{y:,.1f} m³/s<extra>%{fullData.name}</extra>",
            )
        if fig.data:
            fig.update_layout(
                height=245, margin=dict(l=4, r=12, t=8, b=4), template="plotly_white",
                xaxis=dict(tickformat="%-I %p\n%b %d", dtick=12 * 60 * 60 * 1000,
                           range=[start.tz_localize(None), end.tz_localize(None)]),
                yaxis=dict(rangemode="tozero"), legend=dict(orientation="h"),
                paper_bgcolor="white", plot_bgcolor="#f2f7fa", font=dict(color="#10394b"),
            )
            st.plotly_chart(fig, use_container_width=True, key="discharge_comparison",
                            config={"displayModeBar": False})
        if missing:
            st.caption("Unavailable in this window: " + ", ".join(missing) + ".")
        st.caption(
            "Below diversion measures flow in the river channel after water is diverted to the powerhouse. "
            "[BC Hydro publishes projected dam discharge](https://www.bchydro.com/energy-in-bc/operations/transmission-reservoir-data/reservoir-discharges/comox-dam.html)."
        )

def station_history(snapshot, now):
    stations = {
        "brn": "Browns River", "dove": "Dove Creek", "pud2": "Puntledge below diversion",
        "cru": "Cruickshank River", "puc2": "Lower Puntledge", "tso": "Tsolum River",
        "cmx": "Comox Dam Forebay", "cgs": "Goose Spit · primary (08HB087)",
        "cgs2": "Goose Spit 2 · auxiliary (08HBX87)",
    }
    fields = {
        "discharge": "Discharge", "level": "Water level", "air_temperature": "Air temperature",
        "water_temperature": "Water temperature",
    }
    historical_ids = {
        "brn": "08HB025", "dove": "08HB075", "pud2": "08HB084",
        "cru": "08HB074", "puc2": "08HB006", "tso": "08HB011", "cgs": "08HB087",
    }
    st.html('<div id="station-history"></div>')
    with st.expander("More station readings"):
        left, right = st.columns(2)
        with left:
            code = st.selectbox("Station", list(stations), format_func=stations.get, key="detail_station")
        measurements = ("level", "discharge") if code == "dove" else tuple(ds.HYDRO_FIELDS[code])
        choices = [field for field in measurements if field in fields]
        with right:
            field = st.selectbox(
                "Measurement", choices, index=choices.index("discharge") if "discharge" in choices else 0,
                format_func=fields.get, key=f"detail_measurement_{code}",
            )
        frame, row = ds.available_measurement(snapshot, code, now, field)
        if row is None:
            station_notice(row, now)
            return
        unit = ds.MEASUREMENT_UNITS[field]
        st.metric(fields[field], num(row.value, 3 if unit == "m" else 1, unit))
        st.caption(f"Observed {stamp(row.time)} · {ds.reading_age(row.time, now).lower()}")
        if code in ("cgs", "cgs2"):
            st.caption("Height above this gauge’s zero. Its relationship to the tide chart’s zero is unverified.")
        elif field == "level":
            st.caption("Heights use this gauge’s reference level.")
        end = row.time
        start = end - pd.Timedelta(hours=hours)
        interval = 60 if field == "water_temperature" else 15 if code == "cmx" else 5
        chart(frame[frame.time >= start], unit, "station_detail", interval=interval,
              x_window=(start, end), latest_dot=True)
        if code in historical_ids:
            st.caption(f"[Historical daily records · Water Survey of Canada](https://wateroffice.ec.gc.ca/report/historical_e.html?stn={historical_ids[code]})")

def harbour_observations(snapshot, now):
    with st.container(border=True, key="panel_goose"):
        frame, row = ds.available_measurement(snapshot, "cgs2", now)
        heading("Comox Harbour · observed water level", observed=row.time if row is not None else None,
                anchor="goose-spit")
        station_notice(row, now)
        if row is not None:
            left, right = st.columns([1, 2])
            with left:
                st.metric("Goose Spit 2 · auxiliary gauge", num(row.value, 3, "m"))
            with right:
                end = row.time
                start = end - pd.Timedelta(hours=hours)
                st.caption("**Water level at the gauge (m)** · Past 72 hours")
                chart(frame[frame.time >= start], "m", "cgs2", interval=5,
                      x_window=(start, end), latest_dot=True)
        st.caption("BC Hydro / Water Survey of Canada · 08HBX87. Heights are measured from the gauge’s zero. Its relationship to the tide chart’s zero is unverified.")

@st.fragment(run_every="15m")
def dashboard():
    now=datetime.now(ds.PT)
    snapshot = observations(now, ds.WATERSHED_STATIONS)
    # Keep the banner inside the refreshing fragment so the timestamp updates
    # with the observations. Forecast and tide times must not set this label.
    observation_times=[]
    for station in snapshot:
        _, row = ds.available_measurement(snapshot, station, now)
        if row is not None:
            observation_times.append(row.time)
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
    watershed_overview(snapshot, now)
    rain_panel(snapshot, now)
    cruickshank_panel(snapshot, now)
    readings(snapshot, "cox", now, [(135.33,"Free spill · 135.330 m")])
    ends=[]
    for code in ("puc2", "tso", "brn", "pud2"):
        _, row = ds.available_measurement(snapshot, code, now)
        if row is not None:
            ends.append(row.time)
    shared_end=max(ends) if ends else pd.Timestamp(now)
    discharge_comparison(snapshot, now, shared_end)
    st.markdown('<div class="flow-split"><div>↓ &nbsp; Lower Puntledge watershed</div><div>Tsolum watershed</div></div>',unsafe_allow_html=True)
    left,right=st.columns(2)
    with left:
        readings(snapshot, "puc2", now, compact=True, shared_end=shared_end)
    with right:
        readings(snapshot, "tso", now, [(185.2,"2-year"),(235.5,"5-year"),(262.0,"10-year")], compact=True, shared_end=shared_end)
    arrow("Confluence",confluence=True)
    readings(snapshot, "crt", now, [(4.185,"10-year · 4.185 m")])
    arrow("Downstream to the estuary")
    harbour_observations(snapshot, now)
    with st.container(border=True,key="panel_tides"):
        heading("Comox Harbour · predicted tides")
        try:
            hilo,continuous,fetched=tides(now.date().isoformat())
            end=pd.Timestamp(now).normalize()+pd.Timedelta(days=4)
            # Identify highs relative to the neighboring predicted extremes.
            classified=hilo.copy()
            classified["high"]=(classified.value>classified.value.shift(1))&(classified.value>classified.value.shift(-1))
            classified["low"]=(classified.value<classified.value.shift(1))&(classified.value<classified.value.shift(-1))
            st.caption("Highest predicted tide by day")
            highs=classified[(classified.time>=now)&(classified.time<end)&classified.high]
            dates=list(dict.fromkeys(highs.time.dt.date))[:3]
            if dates:
                end=pd.Timestamp(dates[-1],tz=ds.PT)+pd.Timedelta(days=1)
            future=hilo[(hilo.time>=now)&(hilo.time<end)].copy()
            next_low = classified[(classified.time >= now) & classified.low]
            if dates and not highs.empty:
                next_high = highs.iloc[0]
                first_day = highs[highs.time.dt.date == dates[0]]
                if next_high.time != first_day.loc[first_day.value.idxmax()].time:
                    st.caption(f"Next high tide · {stamp(next_high.time)} · {num(next_high.value, 3, 'm')}")
            if not next_low.empty:
                low = next_low.iloc[0]
                st.caption(f"Next low tide · {stamp(low.time)} · {num(low.value, 3, 'm')}")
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
                chart(continuous[(continuous.time>=now)&(continuous.time<end)],"m","tide",refs=[(4.77,"MHHW · 4.77 m")],tide_points=future,interval=15)
            else:
                st.info("Continuous predictions unavailable; showing predicted high/low points only.")
                chart(future,"m","tide_hilo",refs=[(4.77,"MHHW · 4.77 m")],markers=True)
        except Exception:
            st.warning("Tide predictions temporarily unavailable.")
        st.caption("Mean Higher High Water: 4.77 m (CHS station 07965; chart datum), a tidal reference, not a flood threshold. High tides can slow drainage into the estuary. Actual levels may differ due to weather and storm surge. Not for navigation.")
    station_history(snapshot, now)
    with st.container(border=True,key="panel_weather"):
        heading("Courtenay · weather outlook")
        weather_panel(now)
    with st.container(border=True,key="panel_sources"):
        heading("Official sources")
        st.markdown("**Alerts and emergency updates** · [CVRD emergency updates](https://www.comoxvalleyrd.ca/eoc) · [Environment Canada weather alerts](https://weather.gc.ca/warnings/index_e.html?prov=bc) · [BC River Forecast Centre](https://bcrfc.env.gov.bc.ca/warnings/)")
        st.markdown("**Data sources** · [BC Hydro hydrometric data](https://www.bchydro.com/info/res_hydromet/) · [Water Survey of Canada · Dove Creek](https://wateroffice.ec.gc.ca/report/real_time_e.html?stn=08HB075) · [CHS Comox 07965](https://tides.gc.ca/en/stations/07965) · [Open-Meteo forecasts](https://open-meteo.com/)")
        st.caption(f"Last checked {stamp(now)}. Auto-refreshes every 15 minutes while open.")
        st.caption("River and reservoir charts show 72 hours. Breaks in the lines mean readings are missing. The banner shows the newest available station observation; individual readings may be older. Independent monitoring, not an official warning or forecast. All times Pacific (UTC−7). Provisional observations may be revised; return levels are not safety thresholds. Check official notices for decisions. Not affiliated with the data providers.")
        st.markdown("[Cumberland Matters](https://www.cumberlandmatters.com/)")

dashboard()

