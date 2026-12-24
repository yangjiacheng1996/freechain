"""Generate the freechain brand SVGs (logo / badges / star history), zero deps.

Usage::

    uv run python docs/assets/gen_brand_svgs.py

Writes ``docs/assets/logo.svg``, ``docs/assets/badges.svg`` and
``docs/assets/star-history.svg`` next to this script.  Style mirrors the
freegraph brand set (dark gradient card, shields-style badges, white card
chart) but uses the freechain palette (indigo night + gold, echoing 飞钱 —
the Tang-dynasty "flying money" credential).  Star data is a manual
snapshot in ``STARS``; update by re-running after adding observations
(or port freegraph's ``update_repo_stats.py`` automation later).
"""

from __future__ import annotations

from pathlib import Path

OUT_DIR = Path(__file__).parent

# --- palette (family GROUP_COLORS + brand gold) ---------------------------
INDIGO_0 = "#141238"
INDIGO_1 = "#2D2A6E"
GOLD = "#F59E0B"
GOLD_LIGHT = "#FDE68A"
CORE = "#2563eb"
MIDDLEWARE = "#d97706"
HARNESS = "#059669"
PROVIDER = "#7c3aed"

FONT = "-apple-system,Segoe UI,Helvetica,Arial,sans-serif"

# --- star history snapshot (date, stars) ----------------------------------
STARS: list[tuple[str, int]] = [
    ("2026-11-04", 0),
    ("2026-12-24", 0),
]


def _text_width(s: str, font_size: float) -> float:
    w = 0.0
    for ch in s:
        w += font_size * (1.0 if ord(ch) > 0x2E7F else 0.62)
    return w


def gen_logo() -> str:
    # 520x140 dark indigo card. Motif per initiator design principle: the
    # Chinese name IS the visual metaphor — 飞钱 = a round coin (圆形方孔钱)
    # with wings (freegraph 飞瓜 = winged melon; freestudio 飞球 = winged ball).
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="520" height="140" '
        'viewBox="0 0 520 140" role="img" aria-label="freechain 飞钱">',
        "  <defs>",
        '    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">',
        f'      <stop offset="0" stop-color="{INDIGO_0}"/>',
        f'      <stop offset="1" stop-color="{INDIGO_1}"/>',
        "    </linearGradient>",
        '    <radialGradient id="coin" cx="0.35" cy="0.3" r="0.9">',
        f'      <stop offset="0" stop-color="{GOLD_LIGHT}"/>',
        f'      <stop offset="1" stop-color="{GOLD}"/>',
        "    </radialGradient>",
        '    <linearGradient id="wing" x1="0" y1="1" x2="1" y2="0">',
        f'      <stop offset="0" stop-color="{GOLD}"/>',
        f'      <stop offset="1" stop-color="{GOLD_LIGHT}"/>',
        "    </linearGradient>",
        "  </defs>",
        '  <rect x="0" y="0" width="520" height="140" rx="18" fill="url(#bg)"/>',
        "  <!-- wings behind the coin -->",
        '  <path d="M63 60 C45 40 22 36 8 44 C22 50 30 58 32 68 C44 62 54 62 63 68 Z" '
        'fill="url(#wing)" opacity="0.95"/>',
        '  <path d="M127 60 C145 40 168 36 182 44 C168 50 160 58 158 68 '
        'C146 62 136 62 127 68 Z" fill="url(#wing)" opacity="0.95"/>',
        "  <!-- the round coin with square hole (圆形方孔钱) -->",
        '  <circle cx="95" cy="70" r="30" fill="url(#coin)"/>',
        f'  <rect x="87" y="62" width="16" height="16" rx="2" fill="{INDIGO_0}"/>',
        "  <!-- centered U-arc air trails under the coin (not water waves) -->",
        f'  <path d="M71 102 q24 14 48 0" fill="none" '
        f'stroke="{GOLD}" stroke-width="4" stroke-linecap="round" '
        'opacity="0.8"/>',
        f'  <path d="M79 113 q16 12 32 0" fill="none" '
        f'stroke="{GOLD}" stroke-width="3" stroke-linecap="round" '
        'opacity="0.55"/>',
        "  <!-- wordmark -->",
        f'  <text x="210" y="72" font-size="40" font-weight="700" fill="#FFFFFF" '
        f'font-family="{FONT}">freechain</text>',
        f'  <text x="212" y="102" font-size="17" fill="{GOLD_LIGHT}" '
        f'font-family="{FONT}">飞钱 · zero-account agent framework</text>',
        "</svg>",
        "",
    ]
    return "\n".join(parts)


def _badge(label: str, value: str, color: str) -> tuple[str, float]:
    lw = _text_width(label, 11)
    vw = _text_width(value, 11)
    pad = 9
    lw_box = lw + pad * 2
    vw_box = vw + pad * 2
    total = lw_box + vw_box + 3
    mid_l = lw_box / 2
    mid_r = lw_box + 3 + vw_box / 2
    parts = [
        f'<rect x="0" y="0" width="{total:.2f}" height="20" rx="3" fill="{color}"/>',
        f'<rect x="0" y="0" width="{lw_box:.2f}" height="20" rx="3" fill="#555555"/>',
        f'<rect x="{lw_box - 3:.2f}" y="0" width="3" height="20" fill="#555555"/>',
        f'<text x="{mid_l:.2f}" y="14" text-anchor="middle" font-size="11" '
        f'font-family="{FONT}" fill="#ffffff">{label}</text>',
        f'<text x="{mid_r:.2f}" y="14" text-anchor="middle" font-size="11" '
        f'font-family="{FONT}" fill="#ffffff">{value}</text>',
    ]
    return "".join(parts), total


def gen_badges() -> str:
    badges = [
        ("Python", ">=3.11", CORE),
        ("release", "0.1.1", HARNESS),
        ("license", "MIT", CORE),
        ("deps", "4 · zero vendor SDK", MIDDLEWARE),
        ("egress", "zero active", HARNESS),
        ("accounts", "zero", PROVIDER),
    ]
    pieces = []
    x = 0.0
    for label, value, color in badges:
        svg, w = _badge(label, value, color)
        pieces.append(f'<g transform="translate({x:.2f},0)">{svg}</g>')
        x += w + 6
    total = x - 6
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total:.0f}" '
        f'height="20" viewBox="0 0 {total:.0f} 20" role="img" '
        'aria-label="freechain badges">'
    )
    return head + "".join(pieces) + "</svg>\n"


def gen_star_history() -> str:
    w, h = 640, 240
    left, right, top, bottom = 46, w - 16, 56, h - 34
    n = len(STARS)
    ymax = max(4, max(s for _, s in STARS) + 1)

    def px(i: int) -> float:
        return left + (right - left) * (i / max(1, n - 1))

    def py(v: int) -> float:
        return bottom - (bottom - top) * (v / ymax)

    pts = " ".join(f"{px(i):.1f},{py(v):.1f}" for i, (_, v) in enumerate(STARS))
    grid: list[str] = []
    for g in range(0, ymax + 1, max(1, ymax // 4)):
        y = py(g)
        grid.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" '
            'stroke="#E2E8F0" stroke-width="1"/>'
        )
        grid.append(
            f'<text x="{left - 8}" y="{y + 3:.1f}" text-anchor="end" '
            f'font-size="9" fill="#94A3B8" font-family="{FONT}">{g}</text>'
        )
    labels: list[str] = []
    for i, (d, v) in enumerate(STARS):
        labels.append(
            f'<text x="{px(i):.1f}" y="{bottom + 16}" text-anchor="middle" '
            f'font-size="9" fill="#94A3B8" font-family="{FONT}">{d[5:]}</text>'
        )
        labels.append(f'<circle cx="{px(i):.1f}" cy="{py(v):.1f}" r="3.5" fill="{GOLD}"/>')
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img" '
        'aria-label="freechain star history chart">'
    )
    card = (
        f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="16" '
        'fill="#FFFFFF" stroke="#E2E8F0" stroke-width="1.5"/>'
    )
    title = (
        f'<text x="20" y="30" font-size="13" font-weight="700" '
        f'fill="#0F2A4A" font-family="{FONT}">freechain · star history</text>'
    )
    sub = (
        f'<text x="20" y="46" font-size="9.5" fill="#94A3B8" '
        f'font-family="{FONT}">daily observations · snapshot '
        f"{STARS[-1][0]}</text>"
    )
    line = (
        f'<polyline points="{pts}" fill="none" stroke="{GOLD}" '
        'stroke-width="2.5" stroke-linejoin="round"/>'
    )
    body = head + card + title + sub
    body += "".join(grid) + line + "".join(labels) + "</svg>\n"
    return body


def main() -> None:
    (OUT_DIR / "logo.svg").write_text(gen_logo(), encoding="utf-8")
    (OUT_DIR / "badges.svg").write_text(gen_badges(), encoding="utf-8")
    (OUT_DIR / "star-history.svg").write_text(gen_star_history(), encoding="utf-8")
    print("wrote logo.svg, badges.svg, star-history.svg")


if __name__ == "__main__":
    main()
