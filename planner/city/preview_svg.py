"""Cartographic SVG map preview renderer with district zones and legend (02_graph_and_city.md §B6)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

_TAG_COLORS: dict[str, str] = {
    "cafe": "#b45309",
    "movie": "#7c3aed",
    "park": "#16a34a",
    "gaming": "#db2777",
    "food": "#dc2626",
    "shopping": "#0891b2",
}

_EDGE_STYLE: dict[str, tuple[str, float, str]] = {
    "walk": ("#cbd5e1", 0.42, ""),
    "bus": ("#f59e0b", 1.05, ' stroke-linecap="round" opacity="0.88"'),
    "metro": ("#2563eb", 1.65, ' stroke-linecap="round"'),
}


def render_city_svg(city_dict: dict[str, Any]) -> str:
    """Render city nodes, transit lines, district zones, and legend into SVG. Time: O(N + E)."""
    ox, oy = 9.0, 9.0
    nodes = {n["id"]: n for n in city_dict["nodes"]}
    spots_by_node = {s["nodeId"]: s for s in city_dict["spots"]}

    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 130 100" width="1040" height="800">',
        '  <rect width="130" height="100" fill="#f1f5f9"/>',
        '  <rect x="2" y="2" width="126" height="86" rx="2.5" fill="#f8fafc" stroke="#e2e8f0" stroke-width="0.4"/>',
        # Subtle urban district zones
        '  <ellipse cx="65" cy="45" rx="34" ry="20" fill="#fef3c7" opacity="0.32"/>',
        '  <ellipse cx="52" cy="54" rx="16" ry="11" fill="#dcfce7" opacity="0.42"/>',
        '  <text x="65" y="29" font-size="2.3" font-family="sans-serif" font-weight="700" '
        'letter-spacing="0.4" text-anchor="middle" fill="#b45309" opacity="0.55">DOWNTOWN CORE</text>',
        '  <text x="15" y="13" font-size="1.9" font-family="sans-serif" font-weight="600" '
        'fill="#64748b" opacity="0.65">NORTHWEST SUBURBS</text>',
        '  <text x="114" y="13" font-size="1.9" font-family="sans-serif" font-weight="600" '
        'text-anchor="end" fill="#64748b" opacity="0.65">NORTHEAST SUBURBS</text>',
        '  <text x="15" y="84" font-size="1.9" font-family="sans-serif" font-weight="600" '
        'fill="#64748b" opacity="0.65">SOUTHWEST QUARTER</text>',
        '  <text x="114" y="84" font-size="1.9" font-family="sans-serif" font-weight="600" '
        'text-anchor="end" fill="#64748b" opacity="0.65">SOUTHEAST QUARTER</text>',
    ]

    for mode in ("walk", "bus", "metro"):
        stroke, width, extra = _EDGE_STYLE[mode]
        for e in city_dict["edges"]:
            if e["mode"] != mode:
                continue
            a, b = nodes[e["from"]], nodes[e["to"]]
            lines.append(
                f'  <line x1="{a["x"] + ox:.1f}" y1="{a["y"] + oy:.1f}" '
                f'x2="{b["x"] + ox:.1f}" y2="{b["y"] + oy:.1f}" '
                f'stroke="{stroke}" stroke-width="{width}"{extra}/>'
            )

    # Junctions first, then homes, then spots on top
    for n in city_dict["nodes"]:
        if n["kind"] != "junction":
            continue
        cx, cy = n["x"] + ox, n["y"] + oy
        lines.append(f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="0.55" fill="#94a3b8"/>')

    for n in city_dict["nodes"]:
        if n["kind"] != "home":
            continue
        cx, cy = n["x"] + ox, n["y"] + oy
        lines.append(
            f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="1.25" fill="#1d4ed8" stroke="#ffffff" stroke-width="0.35"/>'
        )

    for n in city_dict["nodes"]:
        if n["kind"] != "spot":
            continue
        cx, cy = n["x"] + ox, n["y"] + oy
        s = spots_by_node[n["id"]]
        tag = s["tags"][0]
        color = _TAG_COLORS[tag]
        lines.append(
            f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="1.85" fill="{color}" stroke="#ffffff" stroke-width="0.4"/>'
        )
        lines.append(
            f'  <text x="{cx:.1f}" y="{cy + 0.65:.2f}" font-size="1.9" font-weight="700" '
            f'font-family="sans-serif" text-anchor="middle" fill="#ffffff">{tag[0].upper()}</text>'
        )

    # Clean legend strip at the bottom
    lines.append('  <rect x="2" y="89.5" width="126" height="8.5" rx="1.8" fill="#ffffff" stroke="#e2e8f0" stroke-width="0.4"/>')
    legend_spots = [("C", "Cafe", "cafe"), ("M", "Movie", "movie"), ("P", "Park", "park"),
                    ("G", "Gaming", "gaming"), ("F", "Food", "food"), ("S", "Shop", "shopping")]
    lx = 6.0
    for letter, label, tag in legend_spots:
        lines.append(f'  <circle cx="{lx:.1f}" cy="93.7" r="1.45" fill="{_TAG_COLORS[tag]}"/>')
        lines.append(
            f'  <text x="{lx:.1f}" y="94.3" font-size="1.55" font-weight="700" '
            f'font-family="sans-serif" text-anchor="middle" fill="#ffffff">{letter}</text>'
        )
        lines.append(
            f'  <text x="{lx + 2.2:.1f}" y="94.3" font-size="1.85" font-family="sans-serif" fill="#334155">{label}</text>'
        )
        lx += 12.2

    # Home + modes in legend
    lines.append('  <circle cx="81.5" cy="93.7" r="1.1" fill="#1d4ed8"/>')
    lines.append('  <text x="83.6" y="94.3" font-size="1.85" font-family="sans-serif" fill="#334155">Home</text>')
    lines.append('  <line x1="92.5" y1="93.7" x2="96.5" y2="93.7" stroke="#94a3b8" stroke-width="0.6"/>')
    lines.append('  <text x="97.8" y="94.3" font-size="1.85" font-family="sans-serif" fill="#334155">Walk</text>')
    lines.append('  <line x1="105.0" y1="93.7" x2="109.0" y2="93.7" stroke="#f59e0b" stroke-width="1.1"/>')
    lines.append('  <text x="110.3" y="94.3" font-size="1.85" font-family="sans-serif" fill="#334155">Bus</text>')
    lines.append('  <line x1="116.2" y1="93.7" x2="120.2" y2="93.7" stroke="#2563eb" stroke-width="1.5"/>')
    lines.append('  <text x="121.5" y="94.3" font-size="1.85" font-family="sans-serif" fill="#334155">Metro</text>')

    lines.append("</svg>\n")
    return "\n".join(lines)


def write_city_svg(city_dict: dict[str, Any], out_path: str | Path = "data/city_preview.svg") -> None:
    """Write rendered SVG preview to out_path."""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_city_svg(city_dict), encoding="utf-8", newline="\n")
