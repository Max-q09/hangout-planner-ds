"""SVG map preview renderer for visual verification (02_graph_and_city.md §B6)."""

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

_EDGE_STYLE: dict[str, tuple[str, float]] = {
    "walk": ("#cbd5e1", 0.35),
    "bus": ("#f59e0b", 0.75),
    "metro": ("#2563eb", 1.25),
}


def render_city_svg(city_dict: dict[str, Any]) -> str:
    """Render city nodes, edges, and spots into a 130x90 SVG string. Time: O(N + E)."""
    ox, oy = 8.0, 8.0
    nodes = {n["id"]: n for n in city_dict["nodes"]}
    spots_by_node = {s["nodeId"]: s for s in city_dict["spots"]}

    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 130 90" width="910" height="630">',
        '  <rect width="130" height="90" fill="#f8fafc"/>',
    ]
    for mode in ("walk", "bus", "metro"):
        stroke, width = _EDGE_STYLE[mode]
        for e in city_dict["edges"]:
            if e["mode"] != mode:
                continue
            a, b = nodes[e["from"]], nodes[e["to"]]
            lines.append(
                f'  <line x1="{a["x"] + ox:.1f}" y1="{a["y"] + oy:.1f}" '
                f'x2="{b["x"] + ox:.1f}" y2="{b["y"] + oy:.1f}" '
                f'stroke="{stroke}" stroke-width="{width}"/>'
            )

    for n in city_dict["nodes"]:
        cx, cy = n["x"] + ox, n["y"] + oy
        kind = n["kind"]
        if kind == "junction":
            lines.append(f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="0.6" fill="#94a3b8"/>')
        elif kind == "home":
            lines.append(f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="1.2" fill="#1d4ed8"/>')
        else:
            s = spots_by_node[n["id"]]
            tag = s["tags"][0]
            color = _TAG_COLORS[tag]
            lines.append(f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="1.8" fill="{color}"/>')
            lines.append(
                f'  <text x="{cx:.1f}" y="{cy + 0.65:.2f}" font-size="1.9" '
                f'font-family="sans-serif" text-anchor="middle" fill="#ffffff">{tag[0].upper()}</text>'
            )

    lines.append("</svg>\n")
    return "\n".join(lines)


def write_city_svg(city_dict: dict[str, Any], out_path: str | Path = "data/city_preview.svg") -> None:
    """Write rendered SVG preview to out_path."""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_city_svg(city_dict), encoding="utf-8", newline="\n")
