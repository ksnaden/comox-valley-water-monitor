"""Original transit-style view of the documented Courtenay River connections."""

from html import escape

import data_sources as ds


def watershed_svg(snapshot, now, stamp):
    """Link gauges to dashboard sections. Branches show connections, not distance or travel time."""

    def delay(row, x, y, anchor):
        if row is None:
            return ""
        age = ds.age_label(row.time, now, row.attrs.get("cached", False))
        if not age:
            return ""
        return (
            f'<text style="paint-order:stroke;stroke:white;stroke-width:3px" x="{x}" y="{y}" text-anchor="{anchor}" fill="#925404" '
            f'font-size="10" font-weight="700">{escape(age)}</text>'
        )

    def gauge(code, name, x, y, label_x, label_y, anchor, target):
        _, latest = ds.available_measurement(snapshot, code, now)
        unit = ds.MEASUREMENT_UNITS[ds.PRIMARY[code]]
        if latest is None:
            reading, description = "Unavailable", "Latest reading unavailable"
        else:
            digits = 3 if unit == "m" else 1
            reading = f"{latest.value:,.{digits}f} {unit}"
            delta = ds.change_since(snapshot[code][ds.PRIMARY[code]], latest, 24, 5)
            description = f"{reading} · {stamp(latest.time)} · {ds.reading_age(latest.time, now)}"
            if delta is not None:
                change, _ = delta
                flat = abs(change) < (0.001 if unit == "m" else 0.1)
                reading += "  ↔" if flat else "  ↑" if change > 0 else "  ↓"
                description += (
                    " · "
                    + ("stable" if flat else "rising" if change > 0 else "falling")
                    + " over 24 hours"
                )
        return (
            f'<a href="#{target}" aria-label="{escape(name + ": " + description, quote=True)}">'
            f"<title>{escape(name + ': ' + description)}</title>"
            f'<circle class="gauge" cx="{x}" cy="{y}" r="4.8"/>'
            f'<text class="name" x="{label_x}" y="{label_y}" text-anchor="{anchor}">{escape(name)}</text>'
            f'<text class="reading" x="{label_x}" y="{label_y + 14}" text-anchor="{anchor}">{escape(reading)}</text>'
            + delay(latest, label_x, label_y + 26, anchor)
            + "</a>"
        )

    gauges = (
        ("cru", "Cruickshank River", 43, 47, 12, 14, "start", "cruickshank"),
        ("dove", "Dove Creek", 234, 128, 245, 95, "start", "dove"),
        ("pud2", "Below diversion", 118, 207, 130, 185, "start", "pud2"),
        ("brn", "Browns River", 248, 254, 239, 224, "end", "brn"),
        ("tso", "Tsolum River", 286, 298, 278, 273, "end", "tsolum"),
        ("puc2", "Lower Puntledge", 118, 308, 108, 303, "end", "puntledge"),
        ("crt", "5th Street Bridge", 200, 377, 211, 374, "start", "courtenay-bridge"),
        ("cgs2", "Goose Spit 2", 200, 430, 211, 422, "start", "goose-spit"),
    )
    _, reservoir = ds.available_measurement(snapshot, "cox", now)
    reservoir_value = "Unavailable"
    if reservoir is not None:
        reservoir_value = f"{reservoir.value:.3f} m"
        trend = ds.change_since(snapshot["cox"]["level"], reservoir, 24, 5)
        if trend is not None:
            delta, _ = trend
            reservoir_value += "  ↔" if abs(delta) < 0.001 else "  ↑" if delta > 0 else "  ↓"
    return (
        '<div class="watershed-map">'
        '<svg viewBox="0 0 360 453" role="group" aria-label="Courtenay River watershed schematic" '
        'xmlns="http://www.w3.org/2000/svg">'
        '<defs><marker id="flow-tip" markerWidth="7" markerHeight="7" refX="5.5" refY="3.5" '
        'orient="auto" markerUnits="userSpaceOnUse"><path d="M0 0L7 3.5L0 7Z" fill="#187ca4"/></marker></defs>'
        '<g class="waterways">'
        '<path d="M43 48V62L108 79"/><path d="M12 130H86.5V119"/>'
        '<path d="M118 114V207M118 207V308L118 321L194 339"/>'
        '<path d="M118 166H26V269L114 283" stroke-dasharray="4 3"/>'
        '<path d="M248 254H182L122 264"/>'
        '<path d="M234 128H272L286 145"/><path d="M286 133V313L206 339"/>'
        '<path d="M200 339V375M200 378V427"/></g>'
        '<text class="name" x="6" y="145" textLength="99" lengthAdjust="spacingAndGlyphs">Perseverance Creek</text>'
        '<text class="name" x="130" y="139">Comox Lake Dam</text>'
        '<text class="name" x="130" y="168">Diversion dam</text>'
        '<text class="detail" x="34" y="183">Penstock</text>'
        '<text class="detail" x="33" y="261">Powerhouse</text>'
        '<text class="detail" x="188" y="359" text-anchor="end">Courtenay River</text>'
        '<text class="name" x="188" y="430" text-anchor="end">Comox Harbour</text>'
        '<path d="M112 133H124M112 139H124M112 162H124M112 168H124" class="dam"/>'
        '<rect x="22" y="265" width="8" height="8" class="dam"/>'
        '<a href="#comox-lake" aria-label="Comox Lake reservoir history">'
        '<rect x="62" y="79" width="112" height="38" rx="12" class="lake"/>'
        '<text class="name" x="118" y="94" text-anchor="middle">Comox Lake</text>'
        f'<text class="reading" x="118" y="109" text-anchor="middle">{escape(reservoir_value)}</text>'
        + delay(reservoir, 118, 75, "middle")
        + "</a>"
        + "".join(gauge(*spec) for spec in gauges)
        + "</svg></div>"
    )
