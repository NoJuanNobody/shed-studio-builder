"""Architectural dark-blueprint SVG floorplan renderer."""

from __future__ import annotations

from typing import Any
from xml.sax.saxutils import escape

from shed_studio.geometry import ShedSpec, compute_architecture

SCALE = 4.0  # pixels per inch
MARGIN_LEFT = 110.0
MARGIN_RIGHT = 90.0
MARGIN_TOP = 100.0
MARGIN_BOTTOM = 150.0


def _px(inches: float) -> float:
    """Convert architectural inches to SVG pixels."""
    return inches * SCALE


def _fmt_feet_inches(feet_val: float) -> str:
    """Format decimal feet into architectural feet-inches notation."""
    total_inches = round(feet_val * 12)
    ft, rem = divmod(total_inches, 12)
    return f"{ft}'-{rem}\""


def _render_grid(svg_w: float, svg_h: float, ox: float, oy: float, w_in: float, l_in: float) -> str:
    """Render blueprint background and 12-inch (1 ft) architectural grid."""
    lines: list[str] = [
        f'<rect x="0" y="0" width="{svg_w:.1f}" height="{svg_h:.1f}" fill="#0a1628"/>',
        f'<rect x="14" y="14" width="{svg_w - 28:.1f}" height="{svg_h - 28:.1f}" '
        f'fill="none" stroke="#1e3a5f" stroke-width="1.5"/>',
        '<g id="blueprint-grid" stroke="#122643" stroke-width="0.75">',
    ]
    step = _px(12.0)
    x = ox
    while x <= ox + _px(w_in) + 0.1:
        lines.append(
            f'  <line x1="{x:.1f}" y1="{oy:.1f}" x2="{x:.1f}" y2="{oy + _px(l_in):.1f}"/>'
        )
        x += step
    y = oy
    while y <= oy + _px(l_in) + 0.1:
        lines.append(
            f'  <line x1="{ox:.1f}" y1="{y:.1f}" x2="{ox + _px(w_in):.1f}" y2="{y:.1f}"/>'
        )
        y += step
    lines.append("</g>")
    return "\n".join(lines)


def _render_walls(ox: float, oy: float, dims: dict[str, Any]) -> str:
    """Render exterior and interior perimeter wall structure."""
    w_px = _px(dims["width_in"])
    l_px = _px(dims["length_in"])
    t_px = _px(dims["wall_thickness_in"])
    iw_px = _px(dims["inner_width_in"])
    il_px = _px(dims["inner_length_in"])
    return "\n".join(
        [
            '<g id="walls">',
            f'  <rect x="{ox:.2f}" y="{oy:.2f}" width="{w_px:.2f}" height="{l_px:.2f}" '
            f'fill="#1c3557" stroke="#93c5fd" stroke-width="2"/>',
            f'  <rect x="{ox + t_px:.2f}" y="{oy + t_px:.2f}" width="{iw_px:.2f}" height="{il_px:.2f}" '
            f'fill="#0d1d35" stroke="#60a5fa" stroke-width="1.5"/>',
            "</g>",
        ]
    )


def _render_windows(ox: float, oy: float, windows: list[dict[str, Any]]) -> str:
    """Render all 4-side wall windows with triple-line glazing symbols."""
    parts = ['<g id="windows">']
    for win in windows:
        x = ox + _px(win["x_in"])
        y = oy + _px(win["y_in"])
        w = _px(win["width_in"])
        h = _px(win["height_in"])
        wall = escape(win["wall"])

        parts.append(
            f'  <rect data-wall="{wall}" x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
            f'fill="#0a1628" stroke="#38bdf8" stroke-width="1.5"/>'
        )
        if win["orientation"] == "horizontal":
            mid_y = y + h / 2.0
            parts.append(
                f'  <line x1="{x:.2f}" y1="{mid_y:.2f}" x2="{x + w:.2f}" y2="{mid_y:.2f}" '
                f'stroke="#bae6fd" stroke-width="2"/>'
            )
            lbl_y = y - 8.0 if win["wall"] == "north" else y + h + 14.0
            parts.append(
                f'  <text x="{x + w / 2.0:.2f}" y="{lbl_y:.2f}" fill="#38bdf8" '
                f'font-family="monospace" font-size="9" text-anchor="middle">WIN</text>'
            )
        else:
            mid_x = x + w / 2.0
            parts.append(
                f'  <line x1="{mid_x:.2f}" y1="{y:.2f}" x2="{mid_x:.2f}" y2="{y + h:.2f}" '
                f'stroke="#bae6fd" stroke-width="2"/>'
            )
            lbl_x = x - 14.0 if win["wall"] == "west" else x + w + 14.0
            parts.append(
                f'  <text x="{lbl_x:.2f}" y="{y + h / 2.0 + 3:.2f}" fill="#38bdf8" '
                f'font-family="monospace" font-size="9" text-anchor="middle">WIN</text>'
            )
    parts.append("</g>")
    return "\n".join(parts)


def _render_door(ox: float, oy: float, door: dict[str, Any], wall_t_in: float) -> str:
    """Render single or double entry door opening with dashed swing arc(s)."""
    x0 = ox + _px(door["x_in"])
    iy = oy + _px(door["y_in"])
    w = _px(door["width_in"])
    t = _px(wall_t_in)
    r = _px(door["swing_radius_in"])

    parts = [
        '<g id="door">',
        f'  <rect x="{x0:.2f}" y="{iy:.2f}" width="{w:.2f}" height="{t:.2f}" fill="#0d1d35"/>',
        f'  <line x1="{x0:.2f}" y1="{iy:.2f}" x2="{x0:.2f}" y2="{iy + t:.2f}" '
        f'stroke="#f8fafc" stroke-width="2"/>',
        f'  <line x1="{x0 + w:.2f}" y1="{iy:.2f}" x2="{x0 + w:.2f}" y2="{iy + t:.2f}" '
        f'stroke="#f8fafc" stroke-width="2"/>',
    ]

    if door["leaves"] == 1:
        parts.append(
            f'  <line x1="{x0:.2f}" y1="{iy:.2f}" x2="{x0:.2f}" y2="{iy - r:.2f}" '
            f'stroke="#f8fafc" stroke-width="2.5"/>'
        )
        parts.append(
            f'  <path d="M {x0:.2f} {iy - r:.2f} A {r:.2f} {r:.2f} 0 0 1 {x0 + r:.2f} {iy:.2f}" '
            f'fill="none" stroke="#93c5fd" stroke-width="1.25" stroke-dasharray="5 3"/>'
        )
        door_lbl = f'36" SINGLE DOOR'
    else:
        mid_x = x0 + r
        parts.append(
            f'  <line x1="{x0:.2f}" y1="{iy:.2f}" x2="{x0:.2f}" y2="{iy - r:.2f}" '
            f'stroke="#f8fafc" stroke-width="2.5"/>'
        )
        parts.append(
            f'  <path d="M {x0:.2f} {iy - r:.2f} A {r:.2f} {r:.2f} 0 0 1 {mid_x:.2f} {iy:.2f}" '
            f'fill="none" stroke="#93c5fd" stroke-width="1.25" stroke-dasharray="5 3"/>'
        )
        parts.append(
            f'  <line x1="{x0 + w:.2f}" y1="{iy:.2f}" x2="{x0 + w:.2f}" y2="{iy - r:.2f}" '
            f'stroke="#f8fafc" stroke-width="2.5"/>'
        )
        parts.append(
            f'  <path d="M {x0 + w:.2f} {iy - r:.2f} A {r:.2f} {r:.2f} 0 0 0 {mid_x:.2f} {iy:.2f}" '
            f'fill="none" stroke="#93c5fd" stroke-width="1.25" stroke-dasharray="5 3"/>'
        )
        door_lbl = f'60" DOUBLE DOOR'

    parts.append(
        f'  <text x="{x0 + w / 2.0:.2f}" y="{iy + t + 16.0:.2f}" fill="#e2e8f0" '
        f'font-family="monospace" font-size="10" font-weight="bold" text-anchor="middle">'
        f"{escape(door_lbl)}</text>"
    )
    parts.append("</g>")
    return "\n".join(parts)


def _render_furniture(ox: float, oy: float, layout: dict[str, Any]) -> str:
    """Render sleeping zone (bed + nightstand) and studio zone (desk + chair + shelving)."""
    sleep = layout["sleeping_zone"]
    studio = layout["studio_zone"]
    bed = sleep["bed"]
    ns = sleep["nightstand"]
    desk = studio["desk"]
    chair = studio["chair"]
    shelving = studio["shelving"]

    bx, by, bw, bh = ox + _px(bed["x_in"]), oy + _px(bed["y_in"]), _px(bed["width_in"]), _px(bed["height_in"])
    nx, ny, nw, nh = ox + _px(ns["x_in"]), oy + _px(ns["y_in"]), _px(ns["width_in"]), _px(ns["height_in"])
    dx, dy, dw, dh = ox + _px(desk["x_in"]), oy + _px(desk["y_in"]), _px(desk["width_in"]), _px(desk["height_in"])
    cx, cy, cw, ch = ox + _px(chair["x_in"]), oy + _px(chair["y_in"]), _px(chair["width_in"]), _px(chair["height_in"])
    sx, sy, sw, sh = ox + _px(shelving["x_in"]), oy + _px(shelving["y_in"]), _px(shelving["width_in"]), _px(shelving["height_in"])

    bed_label = escape(f'{bed["label"].upper()} ({int(bed["height_in"])}"×{int(bed["width_in"])}")')

    parts = [
        '<g id="zones">',
        f'  <rect x="{bx - 2:.2f}" y="{by - 2:.2f}" width="{bw + nw + 12:.2f}" height="{bh + 4:.2f}" '
        f'fill="rgba(56, 189, 248, 0.05)" stroke="#38bdf8" stroke-width="1" stroke-dasharray="6 4"/>',
        f'  <text x="{bx + 8:.2f}" y="{by + bh + 14:.2f}" fill="#7dd3fc" '
        f'font-family="monospace" font-size="9" letter-spacing="1">SLEEPING ZONE</text>',
        f'  <text x="{dx + dw - 4:.2f}" y="{dy - 8:.2f}" fill="#6ee7b7" '
        f'font-family="monospace" font-size="9" letter-spacing="1" text-anchor="end">STUDIO WORKSPACE</text>',
        "</g>",
        '<g id="sleeping-furniture">',
        # Bed frame & duvet fold
        f'  <rect x="{bx:.2f}" y="{by:.2f}" width="{bw:.2f}" height="{bh:.2f}" rx="4" '
        f'fill="#163254" stroke="#7dd3fc" stroke-width="1.75"/>',
        f'  <rect x="{bx:.2f}" y="{by:.2f}" width="10" height="{bh:.2f}" '
        f'fill="#1e40af" stroke="#7dd3fc" stroke-width="1.2"/>',
        f'  <line x1="{bx + 80:.2f}" y1="{by:.2f}" x2="{bx + 80:.2f}" y2="{by + bh:.2f}" '
        f'stroke="#38bdf8" stroke-width="1" stroke-dasharray="4 3"/>',
    ]

    # Pillows (1 for Twin, 2 for Full)
    if layout["bed_size"] == "twin":
        parts.append(
            f'  <rect x="{bx + 18:.2f}" y="{by + bh * 0.25:.2f}" width="38" height="{bh * 0.5:.2f}" '
            f'rx="6" fill="#1e3a5f" stroke="#bae6fd" stroke-width="1.2"/>'
        )
    else:
        p_h = (bh - 30.0) / 2.0
        parts.append(
            f'  <rect x="{bx + 18:.2f}" y="{by + 10:.2f}" width="38" height="{p_h:.2f}" '
            f'rx="6" fill="#1e3a5f" stroke="#bae6fd" stroke-width="1.2"/>'
        )
        parts.append(
            f'  <rect x="{bx + 18:.2f}" y="{by + 20 + p_h:.2f}" width="38" height="{p_h:.2f}" '
            f'rx="6" fill="#1e3a5f" stroke="#bae6fd" stroke-width="1.2"/>'
        )

    parts.extend(
        [
            f'  <text x="{bx + bw * 0.58:.2f}" y="{by + bh / 2.0 + 4:.2f}" fill="#e0f2fe" '
            f'font-family="monospace" font-size="11" font-weight="bold" text-anchor="middle">'
            f"{bed_label}</text>",
            # Nightstand + lamp symbol
            f'  <rect x="{nx:.2f}" y="{ny:.2f}" width="{nw:.2f}" height="{nh:.2f}" rx="2" '
            f'fill="#163254" stroke="#7dd3fc" stroke-width="1.5"/>',
            f'  <circle cx="{nx + nw / 2.0:.2f}" cy="{ny + nh / 2.0:.2f}" r="10" '
            f'fill="none" stroke="#bae6fd" stroke-width="1"/>',
            f'  <text x="{nx + nw / 2.0:.2f}" y="{ny + nh + 13:.2f}" fill="#bae6fd" '
            f'font-family="monospace" font-size="8.5" text-anchor="middle">NIGHTSTAND</text>',
            "</g>",
            '<g id="studio-furniture">',
            # Studio desk + monitor detail
            f'  <rect x="{dx:.2f}" y="{dy:.2f}" width="{dw:.2f}" height="{dh:.2f}" rx="2" '
            f'fill="#123836" stroke="#34d399" stroke-width="1.75"/>',
            f'  <rect x="{dx + dw - 20:.2f}" y="{dy + dh / 2.0 - 26:.2f}" width="8" height="52" '
            f'fill="#065f46" stroke="#6ee7b7" stroke-width="1"/>',
            f'  <text x="{dx + dw / 2.0:.2f}" y="{dy + dh / 2.0 + 4:.2f}" fill="#d1fae5" '
            f'font-family="monospace" font-size="10" font-weight="bold" text-anchor="middle" '
            f'transform="rotate(-90 {dx + dw / 2.0:.2f} {dy + dh / 2.0:.2f})">STUDIO DESK (48"×24")</text>',
            # Chair
            f'  <rect x="{cx:.2f}" y="{cy:.2f}" width="{cw:.2f}" height="{ch:.2f}" rx="8" '
            f'fill="#113030" stroke="#6ee7b7" stroke-width="1.5"/>',
            f'  <path d="M {cx + 6:.2f} {cy + 8:.2f} Q {cx - 6:.2f} {cy + ch / 2.0:.2f} {cx + 6:.2f} {cy + ch - 8:.2f}" '
            f'fill="none" stroke="#a7f3d0" stroke-width="2"/>',
            f'  <text x="{cx - 8:.2f}" y="{cy + ch / 2.0 + 3:.2f}" fill="#a7f3d0" '
            f'font-family="monospace" font-size="8.5" text-anchor="end">CHAIR</text>',
            # Shelving
            f'  <rect x="{sx:.2f}" y="{sy:.2f}" width="{sw:.2f}" height="{sh:.2f}" rx="2" '
            f'fill="#123836" stroke="#34d399" stroke-width="1.5"/>',
            f'  <line x1="{sx:.2f}" y1="{sy + sh * 0.33:.2f}" x2="{sx + sw:.2f}" y2="{sy + sh * 0.33:.2f}" '
            f'stroke="#34d399" stroke-width="0.9"/>',
            f'  <line x1="{sx:.2f}" y1="{sy + sh * 0.67:.2f}" x2="{sx + sw:.2f}" y2="{sy + sh * 0.67:.2f}" '
            f'stroke="#34d399" stroke-width="0.9"/>',
            f'  <text x="{sx + sw + 10:.2f}" y="{sy + sh / 2.0 + 3:.2f}" fill="#a7f3d0" '
            f'font-family="monospace" font-size="9" text-anchor="start">'
            f'SHELVING ({int(shelving["height_in"])}"×{int(shelving["width_in"])}")</text>',
            "</g>",
        ]
    )
    return "\n".join(parts)


def _render_dimensions_and_title(
    svg_w: float,
    svg_h: float,
    ox: float,
    oy: float,
    arch: dict[str, Any],
) -> str:
    """Render exterior dimension lines, clearance callout, and blueprint title block."""
    dims = arch["dimensions"]
    framing = arch["framing"]
    ins = arch["insulation_and_roof"]
    layout = arch["layout"]

    w_px = _px(dims["width_in"])
    l_px = _px(dims["length_in"])

    w_label = f"{_fmt_feet_inches(dims['width_ft'])} ({int(dims['width_in'])}\")"
    l_label = f"{_fmt_feet_inches(dims['length_ft'])} ({int(dims['length_in'])}\")"
    area_label = f"{dims['area_sqft']:.0f} SQ FT"

    dim_top_y = oy - 36.0
    dim_left_x = ox - 42.0

    bed = layout["sleeping_zone"]["bed"]
    desk = layout["studio_zone"]["desk"]
    clear_x = ox + _px(bed["x_in"] + bed["width_in"] * 0.6)
    clear_y0 = oy + _px(bed["y_in"] + bed["height_in"])
    clear_y1 = oy + _px(desk["y_in"])
    clear_val = layout["clearances_in"]["bed_to_desk_in"]
    min_clear = layout["min_walk_clearance_in"]
    clear_status = "PASS" if layout["walk_clearance_ok"] else "WARN"
    clear_color = "#34d399" if layout["walk_clearance_ok"] else "#fbbf24"

    box_y = oy + l_px + 48.0
    box_w = svg_w - 60.0
    spec_line = (
        f"FRAME: {framing['frame_type'].upper()} 16\" OC ({framing['total_wall_studs']} STUDS)  |  "
        f"ROOF: {ins['roof_type'].upper()} ({ins['roof_pitch_deg']:.0f}° PITCH)  |  "
        f"INSULATION: R-{ins['wall_r_value']} WALL / R-{ins['ceiling_r_value']} CEILING  |  "
        f"WINDOWS: {arch['openings']['window_count']} (4-SIDE)"
    )

    return "\n".join(
        [
            '<g id="dimensions">',
            # Top width dimension line
            f'  <line x1="{ox:.2f}" y1="{oy - 10:.2f}" x2="{ox:.2f}" y2="{dim_top_y - 8:.2f}" stroke="#60a5fa" stroke-width="1"/>',
            f'  <line x1="{ox + w_px:.2f}" y1="{oy - 10:.2f}" x2="{ox + w_px:.2f}" y2="{dim_top_y - 8:.2f}" stroke="#60a5fa" stroke-width="1"/>',
            f'  <line x1="{ox:.2f}" y1="{dim_top_y:.2f}" x2="{ox + w_px:.2f}" y2="{dim_top_y:.2f}" stroke="#93c5fd" stroke-width="1.5"/>',
            f'  <rect x="{ox + w_px / 2.0 - 70:.2f}" y="{dim_top_y - 10:.2f}" width="140" height="18" fill="#0a1628"/>',
            f'  <text x="{ox + w_px / 2.0:.2f}" y="{dim_top_y + 3:.2f}" fill="#e2e8f0" '
            f'font-family="monospace" font-size="11" font-weight="bold" text-anchor="middle">{escape(w_label)}</text>',
            # Left length dimension line
            f'  <line x1="{ox - 10:.2f}" y1="{oy:.2f}" x2="{dim_left_x - 8:.2f}" y2="{oy:.2f}" stroke="#60a5fa" stroke-width="1"/>',
            f'  <line x1="{ox - 10:.2f}" y1="{oy + l_px:.2f}" x2="{dim_left_x - 8:.2f}" y2="{oy + l_px:.2f}" stroke="#60a5fa" stroke-width="1"/>',
            f'  <line x1="{dim_left_x:.2f}" y1="{oy:.2f}" x2="{dim_left_x:.2f}" y2="{oy + l_px:.2f}" stroke="#93c5fd" stroke-width="1.5"/>',
            f'  <text x="{dim_left_x - 8:.2f}" y="{oy + l_px / 2.0:.2f}" fill="#e2e8f0" '
            f'font-family="monospace" font-size="11" font-weight="bold" text-anchor="middle" '
            f'transform="rotate(-90 {dim_left_x - 8:.2f} {oy + l_px / 2.0:.2f})">{escape(l_label)}</text>',
            # Walkway clearance indicator
            f'  <line x1="{clear_x:.2f}" y1="{clear_y0 + 3:.2f}" x2="{clear_x:.2f}" y2="{clear_y1 - 3:.2f}" '
            f'stroke="{clear_color}" stroke-width="1.25" stroke-dasharray="3 3"/>',
            f'  <text x="{clear_x + 8:.2f}" y="{(clear_y0 + clear_y1) / 2.0 + 3:.2f}" fill="{clear_color}" '
            f'font-family="monospace" font-size="9.5" font-weight="bold">'
            f'WALKWAY {clear_val:.1f}" (MIN {min_clear:.1f}" {clear_status})</text>',
            "</g>",
            '<g id="title-block">',
            f'  <rect x="30" y="{box_y:.2f}" width="{box_w:.2f}" height="74" rx="4" '
            f'fill="#0f213d" stroke="#3b82f6" stroke-width="1.25"/>',
            f'  <text x="46" y="{box_y + 26:.2f}" fill="#f8fafc" '
            f'font-family="monospace" font-size="14" font-weight="bold">SHED STUDIO FLOORPLAN</text>',
            f'  <text x="{30 + box_w - 16:.2f}" y="{box_y + 26:.2f}" fill="#38bdf8" '
            f'font-family="monospace" font-size="15" font-weight="bold" text-anchor="end">'
            f'{escape(area_label)}  ({dims["width_ft"]:g}×{dims["length_ft"]:g} FT)</text>',
            f'  <text x="46" y="{box_y + 50:.2f}" fill="#94a3b8" '
            f'font-family="monospace" font-size="9.5">{escape(spec_line)}</text>',
            "</g>",
        ]
    )


def render_floorplan_svg(spec: ShedSpec) -> str:
    """Render a scaled dark-blueprint SVG floorplan for the given ShedSpec."""
    arch = compute_architecture(spec)
    dims = arch["dimensions"]
    openings = arch["openings"]
    layout = arch["layout"]

    w_px = _px(dims["width_in"])
    l_px = _px(dims["length_in"])
    svg_w = MARGIN_LEFT + w_px + MARGIN_RIGHT
    svg_h = MARGIN_TOP + l_px + MARGIN_BOTTOM
    ox = MARGIN_LEFT
    oy = MARGIN_TOP

    sections = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w:.0f} {svg_h:.0f}" '
        f'width="{svg_w:.0f}" height="{svg_h:.0f}" role="img" '
        f'aria-label="Shed Studio Architectural Floorplan">',
        _render_grid(svg_w, svg_h, ox, oy, dims["width_in"], dims["length_in"]),
        _render_walls(ox, oy, dims),
        _render_windows(ox, oy, openings["windows"]),
        _render_door(ox, oy, openings["door"], dims["wall_thickness_in"]),
        _render_furniture(ox, oy, layout),
        _render_dimensions_and_title(svg_w, svg_h, ox, oy, arch),
        "</svg>",
    ]
    return "\n".join(sections)
