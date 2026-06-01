from __future__ import annotations

import asyncio
import base64
import io
import locale
import re
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import weasyprint  # noqa: E402
from jinja2 import Environment, FileSystemLoader  # noqa: E402

from scoring import AXES, get_national_averages  # noqa: E402

# ---------------------------------------------------------------------------
# French month names (fallback when locale is unavailable)
# ---------------------------------------------------------------------------
_FRENCH_MONTHS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]

_french_locale_available = False
try:
    locale.setlocale(locale.LC_TIME, "fr_FR.UTF-8")
    _french_locale_available = True
except locale.Error:
    pass


def _format_date_french(dt: datetime) -> str:
    """Return a date formatted in French, e.g. '19 mai 2025'."""
    if _french_locale_available:
        return dt.strftime("%-d %B %Y").lower()
    day = dt.day
    month = _FRENCH_MONTHS[dt.month - 1]
    year = dt.year
    return f"{day} {month} {year}"


# ---------------------------------------------------------------------------
# Radar chart generation
# ---------------------------------------------------------------------------
AXIS_LABELS: list[str] = [a["label"] for a in AXES]


def _build_radar_chart(
    individual: list[float],
    national: list[float],
    room_avg: list[float] | None,
) -> bytes:
    """Create a radar/spider chart and return it as PNG bytes.

    Parameters
    ----------
    individual:
        Normalised individual scores (0-100) in axis order.
    national:
        National average scores (0-100) in axis order.
    room_avg:
        Optional room-average scores (0-100) in axis order.
    """
    num_axes = len(AXIS_LABELS)
    # Compute angles for each axis (evenly spaced around the circle)
    angles = np.linspace(0, 2 * np.pi, num_axes, endpoint=False).tolist()
    # Close the polygon by repeating the first value
    angles += angles[:1]

    individual_closed = individual + individual[:1]
    national_closed = national + national[:1]

    fig, ax = plt.subplots(figsize=(6, 6), subplot_kw={"projection": "polar"})
    ax.set_ylim(0, 100)

    # Individual scores -- solid blue, filled
    ax.plot(angles, individual_closed, linewidth=2, linestyle="solid", color="#2563EB", label="Vos scores")
    ax.fill(angles, individual_closed, alpha=0.25, color="#2563EB")

    # National averages -- dashed gray
    ax.plot(angles, national_closed, linewidth=1.5, linestyle="dashed", color="#6B7280", label="Moyenne nationale")

    # Room average -- dotted green (only when provided)
    if room_avg is not None:
        room_closed = room_avg + room_avg[:1]
        ax.plot(angles, room_closed, linewidth=1.5, linestyle="dotted", color="#16A34A", label="Moyenne salle")

    # Axis labels
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(AXIS_LABELS, fontsize=9)

    # Radial ticks
    ax.set_yticks([20, 40, 60, 80, 100])
    ax.set_yticklabels(["20", "40", "60", "80", "100"], fontsize=7, color="#9CA3AF")

    ax.legend(loc="upper right", bbox_to_anchor=(1.3, 1.15), fontsize=8)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", transparent=False)
    plt.close(fig)
    buf.seek(0)
    return buf.read()


# ---------------------------------------------------------------------------
# Jinja2 environment (templates live next to this file)
# ---------------------------------------------------------------------------
_TEMPLATE_DIR = Path(__file__).parent / "templates"
_jinja_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATE_DIR)),
    autoescape=True,
)


# ---------------------------------------------------------------------------
# Public async entry-point
# ---------------------------------------------------------------------------
async def generate_audit_pdf(
    name: str,
    company: str,
    taille: str,
    scores: dict[str, float],
    national_scores: dict[str, float],
    room_avg: list[float] | None,
    audit_text: str,
) -> bytes:
    """Generate a branded PDF audit report and return its raw bytes.

    Parameters
    ----------
    name:
        Respondent's name.
    company:
        Company name.
    taille:
        Company size label.
    scores:
        Individual normalised scores keyed by axis key (e.g. ``{"q2": 66.7, ...}``).
    national_scores:
        National average scores keyed by axis key.
    room_avg:
        Optional list of room-average scores in axis order (len == number of axes).
    audit_text:
        GPT-generated analysis text (may contain HTML / markdown).
    """

    # --- Build ordered lists for the radar chart --------------------------------
    axis_keys = [a["key"] for a in AXES]
    individual_list = [scores.get(k, 0.0) for k in axis_keys]
    national_list = [national_scores.get(k, 0.0) for k in axis_keys]

    # --- Generate radar chart in a thread (matplotlib is blocking) --------------
    radar_png: bytes = await asyncio.to_thread(
        _build_radar_chart, individual_list, national_list, room_avg
    )
    radar_image_b64: str = base64.b64encode(radar_png).decode("utf-8")

    # --- Prepare template context -----------------------------------------------
    scores_table: list[dict[str, object]] = []
    for axis in AXES:
        key = axis["key"]
        ind = scores.get(key, 0.0)
        nat = national_scores.get(key, 0.0)
        scores_table.append(
            {
                "label": axis["label"],
                "individual": round(ind, 1),
                "national": round(nat, 1),
                "ecart": round(ind - nat, 1),
            }
        )

    today_str = _format_date_french(datetime.now())

    # --- Pre-process audit_text for HTML rendering ------------------------------
    # Convert markdown-style **bold** markers to <strong> tags
    audit_text = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', audit_text)
    # Convert newlines to <br> so line breaks render in the PDF
    audit_text = audit_text.replace('\n', '<br>\n')

    context = {
        "name": name,
        "company": company,
        "taille": taille,
        "radar_image_b64": radar_image_b64,
        "scores": scores_table,
        "audit_text": audit_text,
        "date": today_str,
    }

    # --- Render HTML template ---------------------------------------------------
    template = _jinja_env.get_template("audit_pdf.html")
    html: str = template.render(**context)

    # --- Convert HTML -> PDF via WeasyPrint (blocking) --------------------------
    base_url = str(Path(__file__).parent)
    pdf_bytes: bytes = await asyncio.to_thread(
        lambda: weasyprint.HTML(string=html, base_url=base_url).write_pdf()
    )

    return pdf_bytes
