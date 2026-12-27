"""Cumberland Matters · Comox Valley Water Monitor."""

import base64
import logging
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from html import escape
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import data_sources as ds
from station_photos import beside_photo, thumbnail_styles
from watershed_map import watershed_svg

# The reference lines and the summaries must use the same values and units.
FREE_SPILL_M = ds.FREE_SPILL_M
BRIDGE_TEN_YEAR_M = ds.BRIDGE_TEN_YEAR_M
TSOLUM_RETURN_FLOWS = ds.TSOLUM_RETURN_FLOWS
WATER_BLUE = "#187ca4"
WATER_FILL = "rgba(24,124,164,.15)"
CHART_TIME = "%{x|%b %d, %-I:%M %p} PT"

st.set_page_config(page_title="Comox Valley Water Monitor", page_icon="🌊", layout="wide")
# Use the original local photograph, with a plain navy fallback.
hero_css = ""
for photo, mime in [
    (Path(__file__).parent / "assets" / "comox-lake.webp", "image/webp"),
    (Path(__file__).parent / "assets" / "comox-lake.png", "image/png"),
    (Path(__file__).parent / "assets" / "comox-lake.jpg", "image/jpeg"),
]:
    if photo.is_file():
        encoded = base64.b64encode(photo.read_bytes()).decode("ascii")
        hero_css = (
            ".water-header { min-height:172px; display:flex; flex-direction:column; "
            "justify-content:center; background-image:linear-gradient(90deg, "
            "rgba(12,38,54,.87), rgba(12,38,54,.24)),url(data:"
            + mime
            + ";base64,"
            + encoded
            + "); background-size:cover; "
            "background-position:center 23%; }"
        )
        break
# Keep the photograph last so it overrides the solid background when available.
stylesheet = (Path(__file__).parent / "assets" / "dashboard.css").read_text(encoding="utf-8")
st.markdown(
    f"<style>\n{stylesheet}{thumbnail_styles()}{hero_css}\n</style>", unsafe_allow_html=True
)


@st.cache_resource
def reading_cache():
    return ds.ReadingCache()


@st.cache_data(ttl=900, show_spinner=False)
def observations(_now, stations):
    """Share one snapshot per station set. The leading underscore keeps the clock out of the cache key."""
    return reading_cache().recover(ds.watershed_observations(_now, stations), _now)


@st.cache_data(ttl=3600, show_spinner=False)
def weather(location):
    return ds.forecast(location)


@st.cache_data(ttl=21600, show_spinner=False)
def tides(day):
    """Overlap prediction windows so high and low events near midnight have neighbours."""
    today = datetime.fromisoformat(day).replace(tzinfo=ds.PT)
    station = ds.tide_station()

    def fetch(bounds):
        start, end = bounds
        return ds.tide_series(
            station, "wlp-hilo", today + timedelta(days=start), today + timedelta(days=end)
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        past = pool.submit(fetch, (-5, 0))
        upcoming = pool.submit(fetch, (-1, 4))
        pieces = [upcoming.result()]
        try:
            pieces.append(past.result())
        except (ValueError, TypeError, KeyError, OSError):
            pass  # A historical outage must not suppress upcoming predictions.
    return ds.classify_tides(pd.concat(pieces)), station, datetime.now(ds.PT)


@st.cache_data(ttl=21600, show_spinner=False)
def tide_curve(station, day):
    today = datetime.fromisoformat(day).replace(tzinfo=ds.PT)

    def fetch(offset):
        start = today + timedelta(days=offset)
        return ds.tide_series(station, "wlp", start, start + timedelta(days=1))

    with ThreadPoolExecutor(max_workers=3) as pool:
        pieces = list(pool.map(fetch, range(-1, 4)))
    return pd.concat(pieces).drop_duplicates("time").sort_values("time")


def stamp(t):
    return t.strftime("%b %d · ") + t.strftime("%I:%M %p PT").lstrip("0")


def num(value, digits=1, unit=""):
    return (
        "Unavailable" if value is None or pd.isna(value) else f"{value:,.{digits}f} {unit}".strip()
    )


@st.cache_data(ttl=21600, show_spinner=False)
def historical_peaks():
    return ds.peak_histories()


def peak_context(code, window):
    if window.value.dropna().empty:
        return
    stats = ds.compare_peak(window, historical_peaks().get(code, []))
    if stats is None:
        st.caption("Historical peak comparison unavailable.")
        return

    def flow(value):
        return f"{value:,.3f}".rstrip("0").rstrip(".") + " m³/s"

    day, highest, estimated = stats["highest"]
    recent_day = stats["date"]
    ties = f" · {stats['ties']} tied" if stats["ties"] else ""
    estimate = " (estimated)" if estimated else ""
    st.html(
        '<div class="peak-history">'
        f"<div><strong>72-hour peak · {flow(stats['recent'])}</strong> · {recent_day:%b} {recent_day.day}</div>"
        f"<div><strong>{stats['higher']} of {stats['years']}</strong> annual peaks were higher{ties}</div>"
        f'<div class="previous">Historical high · {flow(highest)}{estimate} · {day:%b} {day.day}, {day.year}</div>'
        "</div>"
    )


def chart(
    df,
    unit,
    key,
    refs=(),
    bars=False,
    interval=None,
    markers=False,
    tide_points=None,
    x_window=None,
    latest_dot=False,
    tide_highs=None,
    now_line=None,
):
    """Plot Pacific wall time so browser time zones cannot shift the station timestamps."""
    data = df.copy()
    if interval and len(data):
        data = ds.add_plot_gaps(data, interval)
    x = data.time.dt.tz_localize(None)
    kwargs = {
        "x": x,
        "y": data.value,
        "hovertemplate": CHART_TIME + "<br>%{y:.3f} " + unit + "<extra></extra>",
    }
    elevation = key in ("cox", "crt")
    valid = data.dropna(subset=["value"])
    # Elevation charts use a local baseline, rather than forcing a zero-metre axis.
    # Each shaded segment ends at an actual gap; no data are interpolated.
    bounds = None
    if elevation and len(valid):
        extrema = valid.value.tolist() + [v for v, _ in refs]
        low, high = min(extrema), max(extrema)
        span = max(high - low, 0.1)
        step = 0.5 if span >= 1 else 0.1
        baseline = math.floor((low - span * 0.06) / step) * step
        bounds = [baseline, high + max(span * 0.10, step * 0.20)]
    else:
        baseline = min(0, float(valid.value.min())) if len(valid) else 0
    if bars:
        fig = go.Figure(go.Bar(**kwargs, marker_color=WATER_BLUE))
    elif markers:
        fig = go.Figure(
            go.Scatter(**kwargs, mode="markers", marker={"color": WATER_BLUE, "size": 7})
        )
    else:
        fig = go.Figure()
        groups = data.value.isna().cumsum()
        for _, segment in data[data.value.notna()].groupby(groups):
            sx = segment.time.dt.tz_localize(None)
            if len(segment) > 1:
                fig.add_trace(
                    go.Scatter(
                        x=sx,
                        y=[baseline] * len(segment),
                        mode="lines",
                        line={"width": 0},
                        hoverinfo="skip",
                        showlegend=False,
                    )
                )
                fig.add_trace(
                    go.Scatter(
                        x=sx,
                        y=segment.value,
                        mode="lines",
                        line={"color": WATER_BLUE, "width": 2.2},
                        fill="tonexty",
                        fillcolor=WATER_FILL,
                        connectgaps=False,
                        hovertemplate=kwargs["hovertemplate"],
                    )
                )
            else:
                fig.add_trace(
                    go.Scatter(
                        x=sx,
                        y=segment.value,
                        mode="markers",
                        marker={"color": WATER_BLUE, "size": 5},
                        hovertemplate=kwargs["hovertemplate"],
                    )
                )
    digits = 3 if unit == "m" else 1
    if latest_dot and not valid.empty:
        last = valid.iloc[-1]
        fig.add_trace(
            go.Scatter(
                x=[last.time.tz_localize(None)],
                y=[last.value],
                mode="markers",
                marker={"color": WATER_BLUE, "size": 8, "line": {"color": "#ffffff", "width": 1}},
                hovertemplate=CHART_TIME
                + "<br>%{y:.3f} "
                + unit
                + "<extra>Latest observation</extra>",
            )
        )
        fig.add_annotation(
            xref="paper",
            x=1,
            y=last.value,
            xanchor="left",
            xshift=3,
            text=f"<b>{num(last.value, digits)}</b>",
            showarrow=False,
            font={"color": "#086b98", "size": 12},
        )
        peak = valid.loc[valid.value.idxmax()]
        px = peak.time.tz_localize(None)
        fig.add_trace(
            go.Scatter(
                x=[px],
                y=[peak.value],
                mode="markers",
                marker={"symbol": "diamond", "color": "#10394b", "size": 8},
                hovertemplate=CHART_TIME + "<br>%{y:.3f} " + unit + "<extra>Observed peak</extra>",
            )
        )
        fig.add_annotation(
            x=px,
            yref="paper",
            y=1,
            yanchor="bottom",
            yshift=9,
            xanchor="left"
            if peak.time < x_window[0] + (x_window[1] - x_window[0]) / 2
            else "right",
            text=f"Peak {num(peak.value, digits, unit)}",
            showarrow=False,
            font={"size": 11},
        )
    if tide_highs is not None:
        for tide in tide_highs.itertuples():
            if x_window[0] <= tide.time <= x_window[1]:
                tx = tide.time.tz_localize(None)
                fig.add_vline(x=tx, line_dash="dash", line_width=1, line_color="#71649b")
                fig.add_annotation(
                    x=tx,
                    yref="paper",
                    y=0,
                    yanchor="top",
                    text=f"{tide.value:.2f}",
                    showarrow=False,
                    font={"size": 10, "color": "#604c92"},
                    hovertext="Predicted high · " + stamp(tide.time),
                )
    if now_line is not None:
        tx = pd.Timestamp(now_line).tz_localize(None)
        fig.add_vline(x=tx, line_width=2, line_color="#10394b")
        fig.add_annotation(
            x=tx, yref="paper", y=1, yanchor="bottom", text="<b>Now</b>", showarrow=False
        )
    if tide_points is not None and len(tide_points):
        fig.add_trace(
            go.Scatter(
                x=tide_points.time.dt.tz_localize(None),
                y=tide_points.value,
                mode="markers",
                marker={"color": "#10394b", "size": 6},
                hovertemplate=CHART_TIME + "<br>%{y:.3f} m<extra>High / low tide</extra>",
            )
        )
    # Center each Tsolum label on its own line so nearby lines cannot be mistaken for it.
    tsolum_positions = {
        "2-year": (0.02, "left"),
        "5-year": (0.5, "center"),
        "10-year": (0.98, "right"),
    }
    for level, label in refs:
        if key == "tso" and label in tsolum_positions:
            label_x, anchor = tsolum_positions[label]
            fig.add_hline(y=level, line_dash="dash", line_color="#b46e28")
            fig.add_annotation(
                text=label,
                xref="paper",
                x=label_x,
                yref="y",
                y=level,
                xanchor=anchor,
                yanchor="middle",
                showarrow=False,
                bgcolor="#f2f7fa",
                borderpad=1,
                font={"color": "#85530b", "size": 11},
            )
        else:
            fig.add_hline(
                y=level,
                line_dash="dash",
                line_color="#b46e28",
                annotation_text=label,
                annotation_position="top right" if now_line is not None else "top left",
                annotation_font_size=11,
                annotation_bgcolor="rgba(242,247,250,.85)",
            )
    fig.update_layout(
        height=205,
        margin={
            "l": 4,
            "r": (66 if key == "cox" else 54) if latest_dot else 12,
            "t": 35 if latest_dot else 26,
            "b": 4,
        },
        yaxis_title=None if latest_dot or key == "tide" else unit,
        xaxis={"type": "date", "tickformat": "%-I:%M %p\n%b %d"},
        showlegend=False,
        hovermode="closest",
        template="plotly_white",
        yaxis={"rangemode": "normal", "fixedrange": False},
        font={"color": "#10394b"},
        paper_bgcolor="white",
        plot_bgcolor="#f2f7fa",
    )
    if bounds is not None:
        fig.update_yaxes(range=bounds)
    if x_window is not None:
        fig.update_xaxes(
            range=[pd.Timestamp(v).tz_localize(None) for v in x_window],
            tickfont={"size": 10},
            ticklabelstandoff=17 if tide_highs is not None else 0,
            dtick=12 * 60 * 60 * 1000,
            tickformat="%-I %p\n%b %d",
        )
    st.plotly_chart(
        fig,
        theme=None,
        width="stretch",
        key=key,
        config={"displaylogo": False, "displayModeBar": False},
    )
    if key in ds.PEAK_STATIONS:
        peak_context(key, df)


def status(row, now):
    age = ds.age_label(row.time, now, row.attrs.get("cached", False))
    return stamp(row.time) + (f' <span class="age">{age}</span>' if age else "")


def heading(label, bridge=False, row=None, now=None, anchor=None):
    icon = (
        (
            '<svg class="bridge-icon" viewBox="0 0 48 25" aria-hidden="true" fill="none" stroke="#9dd9c8" stroke-width="1.7" stroke-linejoin="round">'
            '<path d="M2 20H46M4 18L11 5H37L44 18M4 18H44M11 5L18 18L24 5L30 18L37 5M11 5V18M24 5V18M37 5V18M2 23H46"/></svg>'
        )
        if bridge
        else ""
    )
    when = (
        f'<span class="station-time">Observed {status(row, now)}</span>' if row is not None else ""
    )
    if now is not None and row is None:
        when = '<span class="station-time">Readings unavailable</span>'
    anchor_html = f' id="{escape(anchor, quote=True)}"' if anchor else ""
    st.markdown(
        f'<div class="panel-heading"{anchor_html}><span class="station-title">{icon}{label}</span>{when}</div>',
        unsafe_allow_html=True,
    )


def pill(label, reference=False):
    st.markdown(
        f'<div class="trend-pill{" ref" if reference else ""}">{label}</div>',
        unsafe_allow_html=True,
    )


def arrow(label, confluence=False):
    if confluence:
        svg = f'<svg viewBox="0 0 600 30" preserveAspectRatio="none" aria-hidden="true"><path d="M150 1V10H300" stroke="{WATER_BLUE}" stroke-width="2" fill="none" vector-effect="non-scaling-stroke"/><path d="M450 1V10H300V22" stroke="{WATER_BLUE}" stroke-width="2" fill="none" vector-effect="non-scaling-stroke"/><path d="M295 21L300 29L305 21Z" fill="{WATER_BLUE}"/></svg>'
        st.markdown(
            f'<div class="flow-diagram">{svg}</div><div class="flow-arrow">{label}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(f'<div class="flow-arrow">↓ &nbsp;{label}</div>', unsafe_allow_html=True)


def change_label(df, row, interval, unit, period=24):
    duration = "1 hour" if period == 1 else f"{period} hours"
    change = ds.change_since(df, row, period, interval)
    if change is None:
        return f"{period}-hour change unavailable"
    delta, exact = change
    if not exact:
        duration = "about " + duration
    display_unit = "cm" if unit == "m" else unit
    magnitude = abs(delta) * (100 if unit == "m" else 1)
    if magnitude < 0.05:
        return f"No change in {duration}"
    direction = "Up" if delta > 0 else "Down"
    amount = "less than 1" if magnitude < 0.5 else f"{magnitude:,.0f}"
    return f"{direction} {amount} {display_unit} in {duration}"


def level_difference(value, reference, label):
    """Express a difference between metre readings in centimetres for the summary cards."""
    diff = (reference - value) * 100
    return f"{abs(diff):.1f} cm {'below' if diff >= 0 else 'above'} {label}"


def readings(snapshot, code, now, refs=(), compact=False, shared_end=None, tide_highs=None):
    """Align the plots to a common window while reporting the actual time of each reading."""
    names = {
        "cox": "Comox Lake reservoir",
        "puc2": "Puntledge River at Courtenay",
        "tso": "Tsolum River near Courtenay",
        "crt": "Courtenay River · 5th Street Bridge",
    }
    _, unit, interval = ds.STATIONS[code]
    anchors = {"cox": "comox-lake", "puc2": "puntledge", "tso": "tsolum", "crt": "courtenay-bridge"}
    with st.container(border=True, key="panel_" + code):
        df, row = ds.available_measurement(snapshot, code, now)
        heading(names[code], bridge=code == "crt", row=row, now=now, anchor=anchors[code])
        if df is None:
            return
        chart_end = shared_end if shared_end is not None else row.time
        chart_start = chart_end - pd.Timedelta(hours=ds.HISTORY_HOURS)
        data = df[(df.time >= chart_start) & (df.time <= chart_end)].copy()
        trend = change_label(df, row, interval, unit)
        reference = False
        if code == "cox":
            note = level_difference(row.value, FREE_SPILL_M, "free spill")
            reference = True
        elif code == "crt":
            note = level_difference(row.value, BRIDGE_TEN_YEAR_M, "10-year level")
            reference = True
        elif code == "tso":
            crossed = [(v, n) for v, n in refs if row.value >= v]
            if crossed:
                v, n = max(crossed)
                note = f"At or above {n} return flow ({v:g} m³/s)"
                reference = True
            else:
                v, n = min(TSOLUM_RETURN_FLOWS)
                note = f"Below {n} return flow ({v:g} m³/s)"
        else:
            peak = data.value.max()
            if pd.notna(peak) and peak > 0 and row.value <= peak:
                decline = (1 - row.value / peak) * 100
                peak_label = f"the 72-hour peak ({peak:,.0f} m³/s)"
                note = (
                    f"{decline:.0f}% below {peak_label}" if decline >= 0.5 else f"At {peak_label}"
                )
            else:
                note = "72-hour peak unavailable"

        def metrics():
            cls = " compact" if compact else ""
            style = " ref" if reference else ""
            value = num(row.value, 3 if unit == "m" else 1, unit)
            with beside_photo(code):
                st.html(
                    f'<div class="station-metrics{cls}"><div class="metric-main">{value}</div>'
                    f'<div class="trend-pill{style}">{note}</div>'
                    f'<div class="trend-pill">{trend}</div></div>'
                )

        def graph():
            if code == "cox":
                label = f"**Reservoir elevation ({unit})** · Recorded observations"
            elif code == "crt":
                label = f"**River level ({unit})**"
            else:
                label = f"**Discharge ({unit})**"
            st.caption(label + " · Past 72 hours")
            chart(
                data,
                unit,
                code,
                refs=refs,
                interval=interval,
                x_window=(chart_start, chart_end),
                latest_dot=True,
                tide_highs=tide_highs,
            )
            if (
                code == "crt"
                and tide_highs is not None
                and tide_highs.time.between(chart_start, chart_end).any()
            ):
                st.caption(
                    "Vertical dashes mark predicted Comox high tides. Purple values are metres above chart datum. The river gauge uses a different zero."
                )

        if compact:
            metrics()
            graph()
        else:
            left, right = st.columns([1, 2])
            with left:
                metrics()
            with right:
                graph()
        if code == "cox":
            st.caption("Free spill is uncontrolled overflow, not a flood threshold.")
        elif code == "crt":
            st.caption(
                "10-year level = 10% annual chance of reaching or exceeding it. Flooding can occur at lower levels."
            )
        elif code == "tso":
            st.caption("Return flows are reference levels, not flood warnings.")


def rain_panel(snapshot, now):
    """Use one checked counter for both rolling windows and Pacific calendar days."""
    with st.container(border=True, key="panel_rain"):
        df, row = ds.available_measurement(snapshot, "cmx", now)
        heading("Precipitation at Comox Dam", row=row, now=now)
        if df is None:
            return
        rolling, daily = ds.rain_report(df, row)
        interruptions = set()
        l, r = st.columns([1, 2])
        with l:
            cards = []
            has_older_total = False
            has_flagged_total = False
            for label, (result, asof) in zip(("24h", "48h", "7d"), rolling):
                value = result.value
                interruptions.update(result.interruptions)
                prefix = "~" if result.flagged and result.value is not None else ""
                available = value is not None and pd.notna(value)
                has_flagged_total = has_flagged_total or (available and result.flagged)
                when = ""
                if available and asof is not None and asof < row.time:
                    date = asof.strftime("%b %d")
                    clock = asof.strftime("%I:%M %p PT").lstrip("0")
                    when = f'<div class="rain-asof">As of {date}<br>{clock}</div>'
                    has_older_total = True
                state = "" if available else " unavailable"
                cards.append(
                    f'<div class="rain-card"><div class="rain-label">{label}</div>'
                    f'<div class="rain-value{state}">{prefix}{escape(precip(value))}</div>{when}</div>'
                )
            st.html('<div class="rain-metrics">' + "".join(cards) + "</div>")
            note_area = st.empty()
        with r:
            days = []
            missing_days = []
            for day, start, end, result in daily:
                day_end = day + pd.Timedelta(days=1)
                value = result.value
                interruptions.update(result.interruptions)
                plot_day = day.tz_localize(None)
                if value is None:
                    missing_days.append(plot_day)
                else:
                    partial = start != day or end != day_end
                    status = "Partial through " + stamp(end) if partial else "Complete"
                    if result.interruptions:
                        status = (
                            status + " · " if partial else ""
                        ) + "Estimated after gauge interruption"
                    elif result.flagged:
                        status += " · provisional"
                    label = ("~" if result.flagged else "") + f"{value:.0f}"
                    days.append((plot_day, value, status, label))
            st.caption("Daily precipitation (mm)")
            fig = go.Figure()
            chart_notes = []
            if days:
                daily_df = pd.DataFrame(days, columns=["time", "value", "coverage", "label"])
                partial_days = daily_df.coverage.str.startswith("Partial")
                fig.add_bar(
                    x=daily_df.time,
                    y=daily_df.value,
                    marker_color=["#42a4bb" if partial else WATER_BLUE for partial in partial_days],
                    text=daily_df.label,
                    textposition="outside",
                    cliponaxis=False,
                    customdata=daily_df.coverage,
                    hovertemplate="%{x|%b %d}: %{text} mm (%{customdata})<extra></extra>",
                )
                if partial_days.any():
                    chart_notes.append("Lighter bars show part of a day.")
            if missing_days:
                fig.add_scatter(
                    x=missing_days,
                    y=[0] * len(missing_days),
                    mode="markers",
                    marker={"symbol": "x", "size": 8, "color": "#50646d"},
                    cliponaxis=False,
                    hovertemplate="%{x|%b %d}: daily total unavailable<extra></extra>",
                )
                chart_notes.append("× means the daily total is unavailable.")
            fig.update_layout(
                height=155,
                margin={"l": 4, "r": 8, "t": 22, "b": 4},
                template="plotly_white",
                xaxis={"tickformat": "%b %d"},
                yaxis={"rangemode": "tozero"},
                showlegend=False,
                paper_bgcolor="white",
                plot_bgcolor="#f2f7fa",
            )
            if not days:
                fig.update_yaxes(range=[0, 1], showticklabels=False)
            st.plotly_chart(
                fig,
                theme=None,
                width="stretch",
                key="rain_daily",
                config={"displayModeBar": False},
            )
            if chart_notes:
                st.caption(" ".join(chart_notes))
        notes = []
        if interruptions:
            dates = ", ".join(dict.fromkeys(f"{t:%b} {t.day}" for t in sorted(interruptions)))
            notes.append(f"Gauge interruption on {dates}; affected totals are estimates.")
        if has_flagged_total or any(result.flagged and result.value is not None for _, _, _, result in daily):
            notes.append("~ Provisional totals: brief gaps or small gauge fluctuations.")
        if has_older_total:
            notes.append("An “As of” time means a newer total couldn’t be verified.")
        if notes:
            note_area.caption(" ".join(notes))


def condition(code):
    if code == 0:
        return "Clear"
    if code in (1, 2, 3):
        return "Partly cloudy" if code < 3 else "Overcast"
    if code in (45, 48):
        return "Fog"
    if code in (51, 53, 55, 56, 57):
        return "Drizzle"
    if code in (61, 63, 65, 66, 67, 80, 81, 82):
        return "Rain or showers"
    if code in (71, 73, 75, 77, 85, 86):
        return "Snow"
    if code in (95, 96, 99):
        return "Thunderstorms"
    return "Conditions unavailable"


def forecast_sum(df, now, n):
    """Sum the hourly forecast for the requested window only when coverage is complete."""
    # Hourly precipitation is the preceding hour's total; start with
    # the next complete forecast hour, excluding the current partial hour.
    start = pd.Timestamp(now).ceil("h")
    end = start + pd.Timedelta(hours=n)
    s = df[(df.time > start) & (df.time <= end)].precipitation
    return s.sum() if len(s) == n and s.notna().all() else None


def precip(value):
    if value is None or pd.isna(value):
        return "Unavailable"
    return "<1 mm" if 0 < value < 1 else f"{value:.0f} mm"


def weather_icon(code):
    if code == 0:
        return "☀️"
    if code in (1, 2):
        return "⛅"
    if code == 3:
        return "☁️"
    if code in (45, 48):
        return "🌫️"
    if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        return "🌧️"
    if code in (71, 73, 75, 77, 85, 86):
        return "❄️"
    if code in (95, 96, 99):
        return "⛈️"
    return "—"


def weather_panel(now):
    try:
        current, df = weather("Courtenay")
        code = current.get("weather_code")
        wind = current.get("wind_speed_10m")
        temperature = num(current.get("temperature_2m"), 0, "°C")
        wind_label = " · Wind " + num(wind, 0, "km/h") if pd.notna(wind) else ""
        st.markdown(
            f"**Courtenay now · {temperature}** &nbsp; {weather_icon(code)} {condition(code)}{wind_label}"
        )
        rows = []
        # Precipitation is accumulated over the preceding hour; assign midnight
        # precipitation to the previous local day. Temperatures are instantaneous.
        forecast_start = 1 if now.hour >= 18 else 0
        forecast_end = pd.Timestamp(now).normalize() + pd.Timedelta(days=forecast_start + 3)
        for offset in range(forecast_start, forecast_start + 3):
            day = now.date() + timedelta(days=offset)
            local = df[df.time.dt.date == day]
            rain = df[(df.time - pd.Timedelta(hours=1)).dt.date == day]
            total = (
                rain.precipitation.sum()
                if len(rain) == 24 and rain.precipitation.notna().all()
                else None
            )
            codes = pd.concat([local.weather_code, rain.weather_code]).dropna()
            code = int(codes.max()) if len(codes) else None
            date_label = "Today" if offset == 0 else day.strftime("%a %b %d")
            conditions = weather_icon(code) + " " + condition(code)
            temperatures = local.temperature_2m.dropna()
            high_low = (
                f"{temperatures.max():.0f}° / {temperatures.min():.0f}°"
                if len(temperatures)
                else "—"
            )
            rows.append(
                f'<tr><th scope="row">{date_label}</th><td>{escape(conditions)}</td>'
                f"<td>{high_low}</td><td>{escape(precip(total))}</td></tr>"
            )
        st.html(
            '<table class="weather-days"><caption>Courtenay · three-day outlook</caption>'
            '<thead><tr><th scope="col">Day</th><th scope="col">Conditions</th>'
            '<th scope="col">High / low (°C)</th><th scope="col">Precipitation</th></tr></thead>'
            "<tbody>" + "".join(rows) + "</tbody></table>"
        )
        st.caption(f"Courtenay conditions at {stamp(current['time'])} · Full-day forecast totals.")
        future = df[(df.time > now) & (df.time <= forecast_end)].copy()
        with st.expander("Hourly precipitation forecast"):
            chart(
                future.rename(columns={"precipitation": "value"}),
                "mm/h",
                "weather_courtenay",
                bars=True,
            )
            if future.freezing_level_height.notna().any():
                low = num(future.freezing_level_height.min(), 0, "m")
                high = num(future.freezing_level_height.max(), 0, "m")
                st.caption(
                    f"Freezing level over the outlook period: {low} to {high} above sea level."
                )
    # A broken outlook must leave all station charts accessible. Keep the error in server logs.
    except Exception:
        logging.getLogger(__name__).exception("Courtenay weather panel failed")
        st.warning("Weather forecast temporarily unavailable.")


def weather_comparison(now):
    rows = []
    for location in ds.LOCATIONS:
        try:
            _, frame = weather(location)
            start = pd.Timestamp(now).ceil("h")
            levels = frame.loc[
                (frame.time > start) & (frame.time <= start + pd.Timedelta(hours=48)),
                "freezing_level_height",
            ]
            freezing = (
                f"{levels.min():,.0f}–{levels.max():,.0f} m"
                if len(levels) == 48 and levels.notna().all()
                else "Unavailable"
            )
            values = [precip(forecast_sum(frame, now, n)) for n in (24, 48)] + [freezing]
        except (ValueError, TypeError, KeyError, OSError):
            values = ["Unavailable"] * 3
        cells = "".join(f"<td>{escape(value)}</td>" for value in values)
        rows.append(f'<tr><th scope="row">{location}</th>{cells}</tr>')
    st.html(
        '<table class="weather-days"><caption>Precipitation and freezing level</caption>'
        "<thead><tr><th>Forecast point</th><th>Next 24h</th><th>Next 48h</th>"
        "<th>Freezing level · 48h</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
    )
    st.caption(
        "Lake Beautiful represents one point in the upper Cruickshank watershed. "
        "Freezing levels are above sea level. Open-Meteo includes snow as water."
    )


def at_a_glance(snapshot, now, matched, high):
    cards = []

    def card(label, anchor, value, details=(), when=""):
        lines = "".join(f"<small>{escape(line)}</small>" for line in details)
        cards.append(
            f'<a href="#{anchor}" target="_self">{label}<strong>{value}</strong>{lines}'
            f'<small class="when">{when}</small></a>'
        )

    for code, label, anchor in [
        ("cox", "Comox Lake", "comox-lake"),
        ("crt", "5th Street Bridge", "courtenay-bridge"),
    ]:
        frame, row = ds.available_measurement(snapshot, code, now)
        if row is None:
            card(label, anchor, "—", ["Reading unavailable"])
            continue
        details = [change_label(frame, row, 5, "m")]
        if code == "cox":
            details.append(level_difference(row.value, FREE_SPILL_M, "free spill"))
        card(label, anchor, num(row.value, 3, "m"), details, status(row, now))
    if matched is not None:
        card(
            "Estimated flow",
            "watershed",
            num(matched.value, 0, "m³/s"),
            ["Lower Puntledge + Tsolum"],
            status(matched, now),
        )
    else:
        card("Estimated flow", "watershed", "—", ["No matching readings"])
    if high is not None:
        card(
            "Next high tide",
            "tides",
            num(high.value, 3, "m"),
            ["Comox Harbour · predicted"],
            stamp(high.time),
        )
    else:
        card("Next high tide", "tides", "—", ["Prediction unavailable"])
    st.markdown('<div class="glance">' + "".join(cards) + "</div>", unsafe_allow_html=True)


def official_alert_links():
    sources = (
        ("Emergency updates", "Comox Valley Regional District", "https://www.comoxvalleyrd.ca/eoc"),
        (
            "Weather alerts",
            "Environment Canada",
            "https://weather.gc.ca/index_e.html?alertTableFilterProv=BC&center=49.684%2C-124.990&layers=alert&zoom=3",
        ),
        ("Flood advisories", "BC River Forecast Centre", "https://bcrfc.env.gov.bc.ca/warnings/"),
    )
    bell = (
        '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="M6 9a6 6 0 0 1 12 0c0 5 2 6 2 8H4c0-2 2-3 2-8ZM10 20a2.5 2.5 0 0 0 4 0"/></svg>'
    )
    external = (
        '<svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="M4 16 16 4M6 4h10v10"/></svg>'
    )
    links = "".join(
        f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">'
        f"<span>{label}<small>{agency}</small></span>{external}</a>"
        for label, agency, url in sources
    )
    st.markdown(
        '<nav class="alert-links" aria-label="Official alerts and emergency updates">'
        f'<div class="alert-title">{bell}Official alerts</div>{links}</nav>',
        unsafe_allow_html=True,
    )


def watershed_overview(snapshot, now, row):
    with st.container(border=True, key="panel_watershed"):
        heading("Watershed overview", anchor="watershed")
        network, summary = st.columns([3, 2])
        with network:
            st.markdown(watershed_svg(snapshot, now, stamp), unsafe_allow_html=True)
        with summary:
            st.markdown("**Estimated flow into the Courtenay River**")
            if row is not None:
                st.metric(
                    "Puntledge + Tsolum", num(row.value, 0, "m³/s"), label_visibility="collapsed"
                )
                st.markdown(f"Both gauges · {status(row, now)}", unsafe_allow_html=True)
                if row.value > 0 and min(row.puntledge, row.tsolum) >= 0:
                    share = round(100 * row.puntledge / row.value)
                    st.html(
                        f'<div class="shares" aria-hidden="true"><span style="width:{share}%"></span></div>'
                        f'<div class="share"><b>Lower Puntledge</b><span>{row.puntledge:,.1f} m³/s · {share}%</span></div>'
                        f'<div class="share"><b>Tsolum</b><span>{row.tsolum:,.1f} m³/s · {100 - share}%</span></div>'
                    )
            else:
                st.caption("No matching Puntledge and Tsolum readings in the past 72 hours.")
            st.caption(
                "Browns River is already included in the lower Puntledge reading. Travel time and runoff below the gauges can affect flow at the confluence."
            )
            st.markdown("**Explore the watershed**")
            st.caption(
                "Select a gauge to see its chart. Blue lines follow the water downstream. Arrows beside readings show the 24-hour change."
            )
            st.caption(
                "[Watershed and gauge locations · CVRD flood mapping](https://www.comoxvalleyrd.ca/sites/default/files/2023-01/Appendix%20D%20TM3B%20Courtenay%20River%20Fluvial%20Modelling%2020210423_compressed.pdf#page=6)"
            )


def cruickshank_panel(snapshot, now, end):
    with st.container(border=True, key="panel_cru"):
        frame, row = ds.available_measurement(snapshot, "cru", now)
        heading("Cruickshank River · upper watershed", row=row, now=now, anchor="cruickshank")
        if row is not None:
            left, right = st.columns([1, 2])
            with left, beside_photo("cru"):
                st.html(
                    '<div class="station-metrics"><small>Discharge</small>'
                    f'<div class="metric-main">{num(row.value, 1, "m³/s")}</div></div>'
                )
                pill(change_label(frame, row, 5, "m³/s"))
            with right:
                start = end - pd.Timedelta(hours=ds.HISTORY_HOURS)
                st.caption("**Discharge (m³/s)** · Past 72 hours")
                chart(
                    frame[frame.time >= start],
                    "m³/s",
                    "cru",
                    interval=5,
                    x_window=(start, end),
                    latest_dot=True,
                )
        st.caption("Cruickshank is one of several rivers and creeks that feed Comox Lake.")


def discharge_comparison(snapshot, now, end):
    """Overlay the gauges on one time axis and retain breaks in each series independently."""
    series = [
        ("pud2", "Puntledge below diversion", "#755b94", "dash"),
        ("brn", "Browns River", "#267c73", "dot"),
        ("puc2", "Lower Puntledge", "#187ca4", "solid"),
        ("tso", "Tsolum River", "#28517b", "solid"),
    ]
    with st.container(border=True, key="panel_comparison"):
        heading("River discharge comparison", anchor="discharge-comparison")
        st.caption("**Discharge (m³/s)** · Past 72 hours")
        start = end - pd.Timedelta(hours=ds.HISTORY_HOURS)
        fig = go.Figure()
        missing = []
        delayed = []
        for code, name, color, dash in series:
            frame, row = ds.available_measurement(snapshot, code, now)
            if row is None or row.time < start:
                missing.append(name)
                continue
            age = ds.age_label(row.time, now, row.attrs.get("cached", False))
            if age:
                delayed.append(f"{name} · {age}")
            window = frame[(frame.time >= start) & (frame.time <= end)]
            window = ds.add_plot_gaps(window, 5)
            fig.add_scatter(
                x=window.time.dt.tz_localize(None),
                y=window.value,
                name=name,
                mode="lines+markers" if window.value.count() == 1 else "lines",
                line={"color": color, "dash": dash, "width": 2},
                connectgaps=False,
                hovertemplate=CHART_TIME + "<br>%{y:,.1f} m³/s<extra>%{fullData.name}</extra>",
            )
        if fig.data:
            fig.update_layout(
                height=280,
                margin={"l": 4, "r": 12, "t": 8, "b": 4},
                template="plotly_white",
                xaxis={
                    "tickformat": "%-I %p\n%b %d",
                    "tickfont": {"size": 10},
                    "dtick": 12 * 60 * 60 * 1000,
                    "range": [start.tz_localize(None), end.tz_localize(None)],
                },
                yaxis={"rangemode": "tozero"},
                # Keep the wrapped legend below both lines of Pacific date and time labels.
                legend={"orientation": "h", "yanchor": "top", "y": -0.32, "traceorder": "normal"},
                paper_bgcolor="white",
                plot_bgcolor="#f2f7fa",
                font={"color": "#10394b"},
            )
            st.plotly_chart(
                fig,
                theme=None,
                width="stretch",
                key="discharge_comparison",
                config={"displayModeBar": False},
            )
        if delayed:
            st.caption(" / ".join(delayed))
        if missing:
            st.caption("Unavailable in this window: " + ", ".join(missing) + ".")
        st.caption(
            "Below diversion measures flow in the river channel after water is diverted to the powerhouse. "
            "[BC Hydro publishes projected dam discharge](https://www.bchydro.com/energy-in-bc/operations/transmission-reservoir-data/reservoir-discharges/comox-dam.html)."
        )


def additional_gauges(snapshot, now, end):
    # A map link and its photo row link both reveal the same full chart.
    start = end - pd.Timedelta(hours=ds.HISTORY_HOURS)
    gauges = [
        ("pud2", "Puntledge below diversion"),
        ("brn", "Browns River"),
        ("dove", "Dove Creek"),
    ]
    with st.container(border=True, key="panel_tributaries"):
        for col, (code, label) in zip(st.columns(len(gauges)), gauges, strict=True):
            _, row = ds.available_measurement(snapshot, code, now)
            value = num(row.value, 1, "m³/s") if row is not None else "Unavailable"
            when = status(row, now) if row is not None else ""
            with col, beside_photo(code):
                st.markdown(
                    f'<a class="gauge-summary" href="#{code}" target="_self">'
                    f"<b>{label}</b><strong>{value}</strong><small>{when}</small>"
                    "<span>View chart ↓</span></a>",
                    unsafe_allow_html=True,
                )
    for code, label in gauges:
        with st.container(key="extra_" + code):
            frame, row = ds.available_measurement(snapshot, code, now)
            heading(label, anchor=code, row=row, now=now)
            if row is not None:
                st.caption(
                    "**Discharge (m³/s)** · Past 72 hours · " + change_label(frame, row, 5, "m³/s")
                )
                chart(
                    frame[frame.time >= start],
                    "m³/s",
                    code,
                    interval=5,
                    x_window=(start, end),
                    latest_dot=True,
                )
            st.markdown(
                '<a href="#watershed" target="_self">↑ Back to watershed</a>',
                unsafe_allow_html=True,
            )


def station_history(snapshot, now, end):
    """Reuse the selected gauge feed so different measurements can have different timestamps."""
    stations = {
        "brn": "Browns River",
        "dove": "Dove Creek",
        "pud2": "Puntledge below diversion",
        "cru": "Cruickshank River",
        "puc2": "Lower Puntledge",
        "tso": "Tsolum River",
        "cmx": "Comox Dam Forebay",
        "cgs": "Goose Spit · primary (08HB087)",
        "cgs2": "Goose Spit 2 · auxiliary (08HBX87)",
    }
    fields = {
        "discharge": "Discharge",
        "level": "Water level",
        "air_temperature": "Air temperature",
        "water_temperature": "Water temperature",
    }
    historical_ids = {
        "brn": "08HB025",
        "dove": "08HB075",
        "pud2": "08HB084",
        **ds.PEAK_STATIONS,
        "cgs": "08HB087",
    }
    st.html('<div id="station-history"></div>')
    with st.expander("More station readings"):
        left, right = st.columns(2)
        with left:
            code = st.selectbox(
                "Station", list(stations), format_func=stations.get, key="detail_station"
            )
        measurements = ("level", "discharge") if code == "dove" else tuple(ds.HYDRO_FIELDS[code])
        choices = [field for field in measurements if field in fields]
        with right:
            field = st.selectbox(
                "Measurement",
                choices,
                index=choices.index("discharge") if "discharge" in choices else 0,
                format_func=fields.get,
                key=f"detail_measurement_{code}",
            )
        frame, row = ds.available_measurement(snapshot, code, now, field)
        if row is None:
            st.caption("Reading unavailable.")
            return
        unit = ds.MEASUREMENT_UNITS[field]
        st.metric(fields[field], num(row.value, 3 if unit == "m" else 1, unit))
        st.markdown("Observed " + status(row, now), unsafe_allow_html=True)
        if code in ("cgs", "cgs2"):
            st.caption(
                "Height above this gauge’s zero. Its relationship to the tide chart’s zero is unverified."
            )
        elif field == "level":
            st.caption("Heights use this gauge’s reference level.")
        start = end - pd.Timedelta(hours=ds.HISTORY_HOURS)
        interval = 60 if field == "water_temperature" else 15 if code == "cmx" else 5
        chart(
            frame[frame.time >= start],
            unit,
            "station_detail",
            interval=interval,
            x_window=(start, end),
            latest_dot=True,
        )
        if code in historical_ids:
            st.caption(
                f"[Historical daily records · Water Survey of Canada](https://wateroffice.ec.gc.ca/report/historical_e.html?stn={historical_ids[code]})"
            )


def harbour_observations(snapshot, now, end):
    """Keep observed gauge heights separate from tide predictions referenced to chart datum."""
    with st.container(border=True, key="panel_goose"):
        frame, row = ds.available_measurement(snapshot, "cgs2", now)
        heading("Comox Harbour · observed water level", row=row, now=now, anchor="goose-spit")
        if row is not None:
            left, right = st.columns([1, 2])
            with left, beside_photo("cgs2"):
                st.html(
                    '<div class="station-metrics"><small>Goose Spit 2 · auxiliary gauge</small>'
                    f'<div class="metric-main">{num(row.value, 3, "m")}</div></div>'
                )
            with right:
                start = end - pd.Timedelta(hours=ds.HISTORY_HOURS)
                st.caption("**Water level at the gauge (m)** · Past 72 hours")
                chart(
                    frame[frame.time >= start],
                    "m",
                    "cgs2",
                    interval=5,
                    x_window=(start, end),
                    latest_dot=True,
                )
        st.caption(
            "BC Hydro / Water Survey of Canada · 08HBX87. Heights are measured from the gauge’s zero. Its relationship to the tide chart’s zero is unverified."
        )


def tide_panel(now, events, cards, station, fetched):
    with st.container(border=True, key="panel_tides"):
        heading("Comox Harbour · predicted tides", anchor="tides")
        if events is None or events.empty:
            st.warning("Tide predictions temporarily unavailable.")
            return
        tiles = []
        for label, event in cards:
            height = num(event.value, 3, "m") if event is not None else "—"
            when = stamp(event.time).replace(" · ", "<br> ") if event is not None else "Unavailable"
            tiles.append(
                f'<div class="tide-card"><div class="tide-day">{label}</div>'
                f'<div class="tide-height">{height}</div><div class="tide-time">{when}</div></div>'
            )
        with beside_photo("tides"):
            st.html('<div class="tide-metrics">' + "".join(tiles) + "</div>")
        st.caption(f"CHS 07965 · Heights above chart datum · Retrieved {stamp(fetched)}")
        start = pd.Timestamp(now) - pd.Timedelta(hours=12)
        end = pd.Timestamp(now) + pd.Timedelta(hours=72)
        points = events[events.time.between(start, end)]
        try:
            curve = tide_curve(station, now.date().isoformat())
            curve = curve[curve.time.between(start, end)]
        except (ValueError, TypeError, KeyError, OSError):
            curve = None
        options = {"refs": [(4.77, "MHHW · 4.77 m")], "x_window": (start, end), "now_line": now}
        if curve is not None and not curve.empty:
            chart(curve, "m", "tide", tide_points=points, interval=15, **options)
        elif not points.empty:
            st.caption("Only high and low tide predictions are available.")
            chart(points, "m", "tide", markers=True, **options)
        st.caption(
            "Mean Higher High Water (MHHW) is a tidal reference. Weather and storm surge can change actual levels. Not for navigation."
        )


@st.cache_data(ttl=900, max_entries=4, show_spinner=False)
def infographic_bytes(now, snapshot, events, city, upper):
    """The PNG uses the same cached observations, tide events and forecasts as the page."""
    from infographic import render_png

    return render_png({"now": now, "obs": snapshot, "tides": events, "city": city, "upper": upper})


def infographic_download(now, snapshot, events):
    with st.container(border=True, key="panel_infographic"):
        heading("Download infographic")
        station_codes = ("cmx", "cru", "cox", "puc2", "tso", "crt")
        selected = {code: snapshot.get(code, {}) for code in station_codes}
        forecasts = []
        for location in ("Courtenay", "Lake Beautiful"):
            try:
                forecasts.append(weather(location))
            except (ValueError, TypeError, KeyError, OSError):
                forecasts.append(None)
        try:
            png = infographic_bytes(now, selected, events, *forecasts)
            st.download_button(
                "Download latest infographic (PNG)",
                data=png,
                file_name=f"Comox_Valley_Water_Conditions_{now:%Y-%m-%d_%H%M}_PT.png",
                mime="image/png",
                key="download_infographic",
                on_click="ignore",
                type="primary",
            )
            st.caption("Shareable image · Includes the same latest available readings as this dashboard.")
        except Exception:
            logging.getLogger(__name__).exception("Infographic generation failed")
            st.warning("Infographic temporarily unavailable. The rest of the dashboard is unaffected.")


@st.fragment(run_every="15m")
def dashboard():
    """Refresh all panels against one clock and one set of station readings."""
    now = datetime.now(ds.PT)
    snapshot = observations(now, ds.WATERSHED_STATIONS)
    # Keep the banner inside the refreshing fragment so the timestamp updates
    # with the observations. Forecast and tide times must not set this label.
    observation_times = []
    for station in snapshot:
        _, row = ds.available_measurement(snapshot, station, now)
        if row is not None:
            observation_times.append(row.time)
    if observation_times:
        latest_obs = max(observation_times)
        date_label = latest_obs.strftime("%b %d, %Y").upper()
        time_label = "LATEST READING " + latest_obs.strftime("%I:%M %p PT").lstrip("0")
    else:
        date_label = now.strftime("%b %d, %Y").upper()
        time_label = "OBSERVATIONS UNAVAILABLE"
    st.markdown(
        f"""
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
""",
        unsafe_allow_html=True,
    )
    try:
        events, station, fetched = tides(now.date().isoformat())
    except (ValueError, KeyError, TypeError, OSError):
        events = station = fetched = None
    matched = ds.matched_flow(snapshot, now)
    cards = ds.tide_cards(events, now) if events is not None else []
    at_a_glance(snapshot, now, matched, cards[0][1] if cards else None)
    official_alert_links()
    watershed_overview(snapshot, now, matched)
    rain_panel(snapshot, now)
    shared_end = max([pd.Timestamp(now).ceil("5min"), *observation_times])
    cruickshank_panel(snapshot, now, shared_end)
    readings(
        snapshot,
        "cox",
        now,
        [(FREE_SPILL_M, f"Free spill · {FREE_SPILL_M:.3f} m")],
        shared_end=shared_end,
    )
    discharge_comparison(snapshot, now, shared_end)
    additional_gauges(snapshot, now, shared_end)
    st.markdown(
        '<div class="flow-split"><div>↓ &nbsp; Lower Puntledge watershed</div><div>Tsolum watershed</div></div>',
        unsafe_allow_html=True,
    )
    left, right = st.columns(2)
    with left:
        readings(snapshot, "puc2", now, compact=True, shared_end=shared_end)
    with right:
        readings(snapshot, "tso", now, TSOLUM_RETURN_FLOWS, compact=True, shared_end=shared_end)
    arrow("Confluence", confluence=True)
    highs = events[events.high] if events is not None else None
    readings(
        snapshot,
        "crt",
        now,
        [(BRIDGE_TEN_YEAR_M, f"10-year · {BRIDGE_TEN_YEAR_M:.3f} m")],
        shared_end=shared_end,
        tide_highs=highs,
    )
    arrow("Downstream to the estuary")
    harbour_observations(snapshot, now, shared_end)
    tide_panel(now, events, cards, station, fetched)
    station_history(snapshot, now, shared_end)
    with st.container(border=True, key="panel_weather"):
        heading("Courtenay and upper watershed · weather outlook")
        weather_comparison(now)
        weather_panel(now)
    with st.container(border=True, key="panel_sources"):
        heading("Official sources")
        st.markdown(
            "**Data sources** · [BC Hydro hydrometric data](https://www.bchydro.com/info/res_hydromet/) · [Water Survey of Canada · Dove Creek](https://wateroffice.ec.gc.ca/report/real_time_e.html?stn=08HB075) · [CHS Comox 07965](https://tides.gc.ca/en/stations/07965) · [Open-Meteo forecasts](https://open-meteo.com/)"
        )
        st.caption(
            "Peak comparisons use the highest reading shown over 72 hours and one annual maximum "
            "per earlier year on file at the same gauge. [Environment Canada’s HYDAT archive]"
            "(https://api.weather.gc.ca/collections/hydrometric-annual-peaks?lang=en) includes some estimates. "
            "These counts do not predict flood probability."
        )
        st.caption(f"Last checked {stamp(now)}. Auto-refreshes every 15 minutes while open.")
        st.caption(
            "River and reservoir charts show 72 hours. Breaks in the lines mean readings are missing. The banner shows the newest station observation. Saved readings come from the last successful update. Independent monitoring, not an official warning or forecast. All times Pacific (UTC−7). Provisional observations may be revised; return levels are not safety thresholds. Check official notices for decisions. Not affiliated with the data providers."
        )
        st.markdown("[Cumberland Matters](https://www.cumberlandmatters.com/)")
    infographic_download(now, snapshot, events)


dashboard()

