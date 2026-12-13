"""Local reference photos for the dashboard. Only send a large image when requested."""

import base64
from contextlib import contextmanager
from html import escape
from pathlib import Path

import streamlit as st

PHOTO_DIR = Path(__file__).parent / "assets" / "stations"

# A photo can show a nearby landmark. Keep its caption separate from the gauge name.
# The last field positions the square preview along the original landscape frame.
PHOTOS = {
    "cru": ("cruickshank", "Cruickshank River", 52),
    "cox": ("spillway", "Comox Dam spillway", 58),
    "pud2": ("nymph-falls", "Nymph Falls on the Puntledge River", 49),
    "brn": ("browns-river", "Browns River", 55),
    "puc2": ("puntledge-park", "Lower Puntledge River at Puntledge Park", 53),
    "dove": ("dove-creek", "Dove Creek", 50),
    "tso": ("tsolum-river", "Tsolum River", 24),
    "crt": ("5th-street-bridge", "5th Street Bridge over the Courtenay River", 41),
    "cgs2": ("goose-spit", "Goose Spit, Comox Harbour", 60),
    "tides": ("comox-harbour", "Comox Harbour marina", 48),
}


def thumbnail_styles():
    """Keep photos in the page stylesheet so the 15-minute refresh only updates readings."""
    rules = []
    for code, (name, _, position) in PHOTOS.items():
        thumb = PHOTO_DIR / "thumbs" / f"{name}.webp"
        if thumb.is_file():
            data = base64.b64encode(thumb.read_bytes()).decode("ascii")
            rules.append(
                f".st-key-sitephoto_{code} button {{"
                f"--photo: url(data:image/webp;base64,{data}); --position:{position}%;}}"
            )
    return "\n".join(rules)


@st.dialog("Site photo", width="large")
def show_photo(code):
    name, caption, _ = PHOTOS[code]
    data = base64.b64encode((PHOTO_DIR / f"{name}.webp").read_bytes()).decode("ascii")
    st.html(
        f'<img src="data:image/webp;base64,{data}" alt="{escape(caption)}" '
        'style="width:100%;max-height:65vh;object-fit:contain;border-radius:8px">'
    )
    st.write(f"**{caption}**")
    st.caption("Reference photo taken separately from the displayed readings.")


@contextmanager
def beside_photo(code):
    """Keep the reading usable even if an image is absent from a deployment."""
    name, caption, _ = PHOTOS[code]
    filename = f"{name}.webp"
    if not (PHOTO_DIR / filename).is_file() or not (PHOTO_DIR / "thumbs" / filename).is_file():
        yield
        return
    label = {"pud2": "Nymph Falls", "puc2": "Puntledge Park", "tides": "Marina"}.get(
        code, "Site photo"
    )
    with st.container(horizontal=True, vertical_alignment="center", key=f"photo_row_{code}"):
        if st.button(f"{label} ↗", key=f"sitephoto_{code}", help=f"Enlarge photo · {caption}"):
            show_photo(code)
        with st.container():
            yield
