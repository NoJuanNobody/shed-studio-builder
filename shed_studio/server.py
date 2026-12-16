"""Lightweight Python stdlib HTTP server and plan aggregator for Shed Studio."""

from __future__ import annotations

import argparse
import html
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

# Graceful optional imports so the web server works both in isolation and once
# sibling modules (`geometry`, `floorplan_svg`, `bom`, `utilities`) are merged.
try:
    from shed_studio import geometry as _geometry_mod  # type: ignore[attr-defined]
except ImportError:
    _geometry_mod = None

try:
    from shed_studio import floorplan_svg as _floorplan_svg_mod  # type: ignore[attr-defined]
except ImportError:
    _floorplan_svg_mod = None

try:
    from shed_studio import bom as _bom_mod  # type: ignore[attr-defined]
except ImportError:
    _bom_mod = None

try:
    from shed_studio import utilities as _utilities_mod  # type: ignore[attr-defined]
except ImportError:
    _utilities_mod = None


REPO_ROOT = Path(__file__).resolve().parent.parent
WEB_INDEX_PATH = REPO_ROOT / "web" / "index.html"

SIZE_PRESETS: dict[str, tuple[int, int]] = {
    "10x12": (10, 12),
    "12x16": (12, 16),
}

BED_SPECS: dict[str, dict[str, Any]] = {
    "twin": {"label": "Twin", "width_in": 38, "length_in": 75, "width_ft": 3.17, "length_ft": 6.25},
    "full": {"label": "Full", "width_in": 54, "length_in": 75, "width_ft": 4.5, "length_ft": 6.25},
}


def _parse_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    return default


def normalize_config(
    size: str = "10x12",
    bed: str = "twin",
    door: str = "single",
    frame: str = "wood",
    roof: str = "metal",
    solar: bool = True,
    plumbing: bool = False,
) -> dict[str, Any]:
    """Normalize user parameters into canonical configuration values."""
    raw_size = str(size).strip().lower().replace("×", "x").replace(" ", "")
    if raw_size not in SIZE_PRESETS:
        raw_size = "10x12"
    width_ft, length_ft = SIZE_PRESETS[raw_size]

    raw_bed = str(bed).strip().lower()
    if raw_bed not in BED_SPECS:
        raw_bed = "twin"

    raw_door = str(door).strip().lower()
    if raw_door not in {"single", "double"}:
        raw_door = "single"

    raw_frame = str(frame).strip().lower()
    if raw_frame not in {"wood", "metal"}:
        raw_frame = "wood"

    raw_roof = str(roof).strip().lower()
    if raw_roof not in {"metal", "shingle"}:
        raw_roof = "metal"

    return {
        "size": raw_size,
        "width_ft": width_ft,
        "length_ft": length_ft,
        "area_sqft": width_ft * length_ft,
        "bed": raw_bed,
        "door": raw_door,
        "frame": raw_frame,
        "roof": raw_roof,
        "solar": _parse_bool(solar, True),
        "plumbing": _parse_bool(plumbing, False),
    }


def _compute_geometry(cfg: dict[str, Any]) -> dict[str, Any]:
    if _geometry_mod is not None:
        for fn_name in ("build_geometry", "compute_geometry", "generate_geometry"):
            fn = getattr(_geometry_mod, fn_name, None)
            if callable(fn):
                try:
                    result = fn(**cfg)
                    if isinstance(result, dict) and "width_ft" in result:
                        return result
                except Exception:
                    pass

    w = float(cfg["width_ft"])
    l = float(cfg["length_ft"])
    bed_spec = BED_SPECS[cfg["bed"]]
    bed_w = bed_spec["width_ft"]
    bed_l = bed_spec["length_ft"]

    door_width_ft = 3.0 if cfg["door"] == "single" else 5.0
    door_x = round((w - door_width_ft) / 2.0, 2)

    desk_w = 4.0 if w <= 10 else 5.0
    desk_d = 2.0 if w <= 10 else 2.25
    shelf_w = 3.0 if w <= 10 else 4.0
    shelf_d = 1.25

    windows = [
        {"side": "north", "label": "W1 (North)", "x_ft": round(w * 0.5 - 1.5, 2), "y_ft": 0.0, "width_ft": 3.0, "orientation": "horizontal"},
        {"side": "south", "label": "W2 (South)", "x_ft": round(w * 0.18, 2), "y_ft": l, "width_ft": 2.5, "orientation": "horizontal"},
        {"side": "west", "label": "W3 (West)", "x_ft": 0.0, "y_ft": round(l * 0.42, 2), "width_ft": 3.0, "orientation": "vertical"},
        {"side": "east", "label": "W4 (East)", "x_ft": w, "y_ft": round(l * 0.42, 2), "width_ft": 3.0, "orientation": "vertical"},
    ]

    furniture = [
        {
            "id": "bed",
            "label": f"{bed_spec['label']} Bed",
            "zone": "sleeping",
            "x_ft": 0.55,
            "y_ft": 0.55,
            "w_ft": round(bed_w, 2),
            "h_ft": round(bed_l, 2),
        },
        {
            "id": "nightstand",
            "label": "Nightstand",
            "zone": "sleeping",
            "x_ft": round(0.55 + bed_w + 0.25, 2),
            "y_ft": 0.55,
            "w_ft": 1.5,
            "h_ft": 1.5,
        },
        {
            "id": "desk",
            "label": "Studio Desk",
            "zone": "workspace",
            "x_ft": round(w - desk_w - 0.55, 2),
            "y_ft": 0.55,
            "w_ft": desk_w,
            "h_ft": desk_d,
        },
        {
            "id": "chair",
            "label": "Task Chair",
            "zone": "workspace",
            "x_ft": round(w - desk_w * 0.5 - 1.45, 2),
            "y_ft": round(0.55 + desk_d + 0.35, 2),
            "w_ft": 1.8,
            "h_ft": 1.8,
        },
        {
            "id": "shelving",
            "label": "Storage Shelving",
            "zone": "workspace",
            "x_ft": round(w - shelf_d - 0.5, 2),
            "y_ft": round(l * 0.48, 2),
            "w_ft": shelf_d,
            "h_ft": shelf_w,
        },
    ]

    plumbing_fixtures: list[dict[str, Any]] = []
    if cfg["plumbing"]:
        plumbing_fixtures = [
            {
                "id": "wet_alcove",
                "label": "Restroom / Sink Alcove",
                "x_ft": 0.45,
                "y_ft": round(l - 3.95, 2),
                "w_ft": 3.4,
                "h_ft": 3.5,
            },
            {
                "id": "sink",
                "label": "Compact Sink",
                "x_ft": 0.65,
                "y_ft": round(l - 2.1, 2),
                "w_ft": 1.6,
                "h_ft": 1.3,
            },
            {
                "id": "toilet",
                "label": "Compact WC",
                "x_ft": 2.35,
                "y_ft": round(l - 3.6, 2),
                "w_ft": 1.3,
                "h_ft": 2.0,
            },
        ]

    outlets: list[dict[str, Any]] = []
    if cfg["solar"]:
        outlets = [
            {"id": "E1", "x_ft": 0.5, "y_ft": 2.3, "label": "Bedside Duplex"},
            {"id": "E2", "x_ft": round(w - 0.5, 2), "y_ft": 1.5, "label": "Desk Quad GFCI"},
            {"id": "E3", "x_ft": round(w - 0.5, 2), "y_ft": round(l * 0.6, 2), "label": "Studio Bench"},
            {"id": "E4", "x_ft": round(w * 0.45, 2), "y_ft": 0.5, "label": "North Wall"},
            {"id": "E5", "x_ft": 0.5, "y_ft": round(l * 0.62, 2), "label": "West Wall"},
            {"id": "E6", "x_ft": round(w - 1.5, 2), "y_ft": round(l - 0.5, 2), "label": "Entry Switch + Outlet"},
        ]

    return {
        "width_ft": int(w),
        "length_ft": int(l),
        "area_sqft": int(w * l),
        "wall_thickness_in": 4.5 if cfg["frame"] == "wood" else 4.0,
        "ceiling_height_ft": 8.5 if w <= 10 else 9.0,
        "insulation": {
            "walls": "R-15 Mineral Wool" if cfg["frame"] == "wood" else "R-15 Continuous Foam + Cavity",
            "roof": "R-30 Closed-Cell Spray/Batt",
            "floor": "R-19 Rigid XPS Underlayment",
        },
        "zones": {
            "sleeping": {"x_ft": 0.4, "y_ft": 0.4, "w_ft": round(w * 0.48, 2), "h_ft": round(l * 0.62, 2)},
            "workspace": {"x_ft": round(w * 0.5, 2), "y_ft": 0.4, "w_ft": round(w * 0.46, 2), "h_ft": round(l * 0.72, 2)},
        },
        "openings": {
            "door": {
                "type": cfg["door"],
                "x_ft": door_x,
                "y_ft": l,
                "width_ft": door_width_ft,
            },
            "windows": windows,
        },
        "furniture": furniture,
        "plumbing_fixtures": plumbing_fixtures,
        "outlets": outlets,
    }


def _compute_utilities(cfg: dict[str, Any]) -> dict[str, Any]:
    if _utilities_mod is not None:
        for fn_name in ("build_utilities", "compute_utilities", "size_utilities"):
            fn = getattr(_utilities_mod, fn_name, None)
            if callable(fn):
                try:
                    result = fn(**cfg)
                    if isinstance(result, dict) and "electrical" in result:
                        return result
                except Exception:
                    pass

    is_large = cfg["area_sqft"] > 150
    solar_on = bool(cfg["solar"])
    plumbing_on = bool(cfg["plumbing"])

    panel_count = (4 if is_large else 3) if solar_on else 0
    panel_watts = 400
    array_watts = panel_count * panel_watts
    battery_kwh = (10.24 if is_large else 5.12) if solar_on else 0.0
    daily_wh = (3100 if is_large else 2200) if solar_on else 0

    return {
        "electrical": {
            "enabled": solar_on,
            "service_amps": 30 if solar_on else 0,
            "outlets": 6 if solar_on else 0,
            "lighting_circuits": 2 if solar_on else 0,
            "daily_wh_estimate": daily_wh,
            "notes": (
                "120V AC subpanel fed by hybrid solar inverter with GFCI/AFCI protection"
                if solar_on
                else "Unpowered shell — add Solar + Electrical for off-grid studio workstation"
            ),
        },
        "solar": {
            "enabled": solar_on,
            "panel_count": panel_count,
            "panel_watts": panel_watts if solar_on else 0,
            "array_watts": array_watts,
            "battery_kwh": battery_kwh,
            "battery_chemistry": "LiFePO4 48V" if solar_on else "None",
            "inverter_watts": (5000 if is_large else 3000) if solar_on else 0,
            "autonomy_days": 2.5 if (solar_on and is_large) else (2.0 if solar_on else 0.0),
        },
        "plumbing": {
            "enabled": plumbing_on,
            "fixtures": ["Compact Utility Sink", "Low-Flow / Composting WC"] if plumbing_on else [],
            "supply_type": "PEX-A insulated manifold + 12V/120V point-of-use heater" if plumbing_on else "None",
            "drain_type": "2-in ABS greywater/septic tie-in" if plumbing_on else "None",
            "estimated_gpd": 28 if plumbing_on else 0,
        },
    }


def _compute_bom(cfg: dict[str, Any], utilities: dict[str, Any]) -> dict[str, Any]:
    if _bom_mod is not None:
        for fn_name in ("build_bom", "compute_bom", "estimate_bom"):
            fn = getattr(_bom_mod, fn_name, None)
            if callable(fn):
                try:
                    result = fn(**cfg)
                    if isinstance(result, dict) and "items" in result:
                        return result
                except Exception:
                    pass

    area = cfg["area_sqft"]
    perim = 2 * (cfg["width_ft"] + cfg["length_ft"])
    is_large = area > 150
    is_metal_frame = cfg["frame"] == "metal"
    is_metal_roof = cfg["roof"] == "metal"
    is_double_door = cfg["door"] == "double"

    items: list[dict[str, Any]] = [
        {
            "category": "Structure",
            "name": "Pier & Skid Foundation + Subfloor Deck",
            "quantity": area,
            "unit": "sq ft",
            "unit_cost": 11.5,
            "total_cost": round(area * 11.5, 2),
        },
        {
            "category": "Structure",
            "name": "Light-Gauge Galvanized Steel Framing" if is_metal_frame else "Kiln-Dried 2x4 / 2x6 Wood Framing",
            "quantity": perim,
            "unit": "lin ft",
            "unit_cost": 46.0 if is_metal_frame else 34.0,
            "total_cost": round(perim * (46.0 if is_metal_frame else 34.0), 2),
        },
        {
            "category": "Envelope",
            "name": "Weather-Resistant Engineered Siding + Housewrap",
            "quantity": round(perim * 8.5),
            "unit": "sq ft",
            "unit_cost": 5.25,
            "total_cost": round(perim * 8.5 * 5.25, 2),
        },
        {
            "category": "Envelope",
            "name": "Standing-Seam Metal Roofing" if is_metal_roof else "Architectural Asphalt Shingle Roofing",
            "quantity": round(area * 1.18),
            "unit": "sq ft",
            "unit_cost": 9.8 if is_metal_roof else 5.4,
            "total_cost": round(area * 1.18 * (9.8 if is_metal_roof else 5.4), 2),
        },
        {
            "category": "Envelope",
            "name": "4-Side Dual-Pane Low-E Windows (4 units)",
            "quantity": 4,
            "unit": "units",
            "unit_cost": 365.0,
            "total_cost": 1460.0,
        },
        {
            "category": "Envelope",
            "name": "Insulated Double French Entry Door" if is_double_door else "Insulated Single Glass Entry Door",
            "quantity": 1,
            "unit": "unit",
            "unit_cost": 1180.0 if is_double_door else 690.0,
            "total_cost": 1180.0 if is_double_door else 690.0,
        },
        {
            "category": "Interior",
            "name": "Year-Round Thermal Insulation Package (Walls/Roof/Floor)",
            "quantity": area,
            "unit": "sq ft",
            "unit_cost": 7.5,
            "total_cost": round(area * 7.5, 2),
        },
        {
            "category": "Interior",
            "name": "Interior Birch/Drywall Finish + LVP Flooring",
            "quantity": area,
            "unit": "sq ft",
            "unit_cost": 9.0,
            "total_cost": round(area * 9.0, 2),
        },
        {
            "category": "Interior",
            "name": f"{BED_SPECS[cfg['bed']]['label']} Bed Frame + Nightstand + Studio Desk + Shelving",
            "quantity": 1,
            "unit": "package",
            "unit_cost": 1420.0 if cfg["bed"] == "full" else 1190.0,
            "total_cost": 1420.0 if cfg["bed"] == "full" else 1190.0,
        },
    ]

    if cfg["solar"]:
        panels = utilities["solar"]["panel_count"]
        items.append(
            {
                "category": "Utilities",
                "name": f"Solar Array ({panels}x 400W Panels) + {utilities['solar']['battery_kwh']} kWh LiFePO4 + Inverter",
                "quantity": 1,
                "unit": "kit",
                "unit_cost": 3950.0 if is_large else 3150.0,
                "total_cost": 3950.0 if is_large else 3150.0,
            }
        )
        items.append(
            {
                "category": "Utilities",
                "name": "120V Studio Wiring, 6x Outlets, LED Lighting & Breaker Box",
                "quantity": 1,
                "unit": "kit",
                "unit_cost": 980.0 if is_large else 820.0,
                "total_cost": 980.0 if is_large else 820.0,
            }
        )

    if cfg["plumbing"]:
        items.append(
            {
                "category": "Utilities",
                "name": "Optional Plumbing Package (Sink, Compact WC, PEX-A & Tankless Heater)",
                "quantity": 1,
                "unit": "package",
                "unit_cost": 2250.0,
                "total_cost": 2250.0,
            }
        )

    subtotals: dict[str, float] = {"Structure": 0.0, "Envelope": 0.0, "Interior": 0.0, "Utilities": 0.0}
    for item in items:
        subtotals[item["category"]] = round(subtotals.get(item["category"], 0.0) + item["total_cost"], 2)

    estimated_total = round(sum(item["total_cost"] for item in items), 2)
    return {
        "currency": "USD",
        "items": items,
        "subtotals": subtotals,
        "estimated_total": estimated_total,
        "cost_per_sqft": round(estimated_total / area, 2),
    }


def _compute_permits(cfg: dict[str, Any]) -> dict[str, Any]:
    area = cfg["area_sqft"]
    solar_on = bool(cfg["solar"])
    plumbing_on = bool(cfg["plumbing"])

    # In many US municipalities, detached accessory structures <=120 sq ft without
    # permanent utility hookups qualify for building permit exemption, whereas
    # >120 sq ft (like 192 sq ft) or plumbing/electrical triggers formal review.
    requires_building = area > 120
    requires_electrical = solar_on
    requires_plumbing = plumbing_on

    checklist = [
        {
            "id": "footprint_threshold",
            "title": f"Accessory Structure Footprint ({area} sq ft)",
            "status": "required" if requires_building else "exempt_likely",
            "detail": (
                "192 sq ft exceeds common 120 sq ft exemption thresholds; structural building permit typically required."
                if requires_building
                else "120 sq ft qualifies for accessory-structure building permit exemption in many jurisdictions (verify local code)."
            ),
        },
        {
            "id": "setbacks_zoning",
            "title": "Property Line Setbacks & Lot Coverage",
            "status": "review",
            "detail": "Confirm 5–10 ft side/rear yard setback, height limit (<12 ft), and HOA rules before placing skids.",
        },
        {
            "id": "sleeping_occupancy",
            "title": "Sleeping Space / Egress Window Code",
            "status": "review",
            "detail": "Habitable sleeping spaces require smoke/CO detectors and an operable egress window (check IRC R310).",
        },
        {
            "id": "electrical_solar",
            "title": "Solar + Electrical Inspection",
            "status": "required" if requires_electrical else "not_applicable",
            "detail": (
                "Off-grid 120V AC wiring and rooftop PV arrays generally require an electrical permit & NEC 690/706 compliance."
                if requires_electrical
                else "No electrical circuits configured."
            ),
        },
        {
            "id": "plumbing_code",
            "title": "Plumbing / Greywater & Septic Tie-In",
            "status": "required" if requires_plumbing else "not_applicable",
            "detail": (
                "Sink and restroom fixtures require plumbing permit, backflow prevention, and approved wastewater discharge."
                if requires_plumbing
                else "No plumbing fixtures configured."
            ),
        },
    ]

    return {
        "area_sqft": area,
        "requires_building_permit": requires_building,
        "requires_electrical_permit": requires_electrical,
        "requires_plumbing_permit": requires_plumbing,
        "checklist": checklist,
    }


def _render_floorplan_svg(cfg: dict[str, Any], geom: dict[str, Any]) -> str:
    if _floorplan_svg_mod is not None:
        for fn_name in ("render_floorplan_svg", "generate_floorplan_svg", "render_svg"):
            fn = getattr(_floorplan_svg_mod, fn_name, None)
            if callable(fn):
                try:
                    result = fn(geom) if fn.__code__.co_argcount == 1 else fn(cfg, geom)
                    if isinstance(result, str) and "<svg" in result:
                        return result
                except Exception:
                    pass

    scale = 34.0
    pad_x = 76.0
    pad_y = 64.0
    w_ft = float(geom["width_ft"])
    l_ft = float(geom["length_ft"])
    w_px = w_ft * scale
    l_px = l_ft * scale
    vb_w = int(w_px + pad_x * 2)
    vb_h = int(l_px + pad_y * 2 + 24)

    def px(x_ft: float) -> float:
        return round(pad_x + x_ft * scale, 2)

    def py(y_ft: float) -> float:
        return round(pad_y + y_ft * scale, 2)

    wall_stroke = "#7dd3fc" if cfg["frame"] == "metal" else "#e2e8f0"
    roof_accent = "#38bdf8" if cfg["roof"] == "metal" else "#f59e0b"

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vb_w} {vb_h}" width="100%" height="100%" role="img" aria-label="Shed Studio Architectural Floorplan">',
        "<defs>",
        '  <pattern id="bpGrid" width="17" height="17" patternUnits="userSpaceOnUse">',
        '    <path d="M 17 0 L 0 0 0 17" fill="none" stroke="rgba(56,189,248,0.11)" stroke-width="0.7"/>',
        "  </pattern>",
        '  <pattern id="bpGridMajor" width="68" height="68" patternUnits="userSpaceOnUse">',
        '    <rect width="68" height="68" fill="url(#bpGrid)"/>',
        '    <path d="M 68 0 L 0 0 0 68" fill="none" stroke="rgba(56,189,248,0.22)" stroke-width="1"/>',
        "  </pattern>",
        "</defs>",
        f'<rect x="0" y="0" width="{vb_w}" height="{vb_h}" rx="10" fill="#071324"/>',
        f'<rect x="0" y="0" width="{vb_w}" height="{vb_h}" rx="10" fill="url(#bpGridMajor)"/>',
        # Roof overhang dashed outline
        f'<rect x="{px(-0.5)}" y="{py(-0.5)}" width="{round(w_px + scale, 2)}" height="{round(l_px + scale, 2)}" fill="none" stroke="{roof_accent}" stroke-opacity="0.45" stroke-width="1.2" stroke-dasharray="6 4"/>',
    ]

    # Zones
    sz = geom["zones"]["sleeping"]
    wz = geom["zones"]["workspace"]
    parts.append(
        f'<rect x="{px(sz["x_ft"])}" y="{py(sz["y_ft"])}" width="{round(sz["w_ft"]*scale, 2)}" height="{round(sz["h_ft"]*scale, 2)}" fill="rgba(56,189,248,0.06)" stroke="rgba(56,189,248,0.25)" stroke-dasharray="4 3" rx="4"/>'
    )
    parts.append(
        f'<text x="{px(sz["x_ft"] + 0.2)}" y="{py(sz["y_ft"] + sz["h_ft"] - 0.25)}" fill="#7dd3fc" font-family="monospace" font-size="10" letter-spacing="1">SLEEPING ZONE</text>'
    )
    parts.append(
        f'<rect x="{px(wz["x_ft"])}" y="{py(wz["y_ft"])}" width="{round(wz["w_ft"]*scale, 2)}" height="{round(wz["h_ft"]*scale, 2)}" fill="rgba(16,185,129,0.06)" stroke="rgba(16,185,129,0.25)" stroke-dasharray="4 3" rx="4"/>'
    )
    parts.append(
        f'<text x="{px(wz["x_ft"] + 0.2)}" y="{py(wz["y_ft"] + wz["h_ft"] - 0.25)}" fill="#6ee7b7" font-family="monospace" font-size="10" letter-spacing="1">STUDIO WORKSPACE</text>'
    )

    # Interior fill & insulated outer walls
    parts.append(
        f'<rect x="{px(0)}" y="{py(0)}" width="{round(w_px, 2)}" height="{round(l_px, 2)}" fill="rgba(15,23,42,0.55)" stroke="{wall_stroke}" stroke-width="8"/>'
    )
    parts.append(
        f'<rect x="{px(0)}" y="{py(0)}" width="{round(w_px, 2)}" height="{round(l_px, 2)}" fill="none" stroke="#0f172a" stroke-width="2" stroke-dasharray="3 3"/>'
    )

    # Plumbing alcove & fixtures
    for pf in geom.get("plumbing_fixtures", []):
        fx, fy, fw, fh = px(pf["x_ft"]), py(pf["y_ft"]), round(pf["w_ft"] * scale, 2), round(pf["h_ft"] * scale, 2)
        if pf["id"] == "wet_alcove":
            parts.append(f'<rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" fill="rgba(14,165,233,0.12)" stroke="#38bdf8" stroke-width="2"/>')
            parts.append(f'<text x="{fx + 6}" y="{fy + 14}" fill="#7dd3fc" font-family="monospace" font-size="9">PLUMBING ALCOVE</text>')
        else:
            parts.append(f'<rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" rx="4" fill="rgba(56,189,248,0.22)" stroke="#bae6fd" stroke-width="1.4"/>')
            parts.append(f'<text x="{fx + fw/2}" y="{fy + fh/2 + 3}" text-anchor="middle" fill="#e0f2fe" font-family="monospace" font-size="8">{html.escape(pf["label"])}</text>')

    # Furniture
    for item in geom["furniture"]:
        ix, iy = px(item["x_ft"]), py(item["y_ft"])
        iw, ih = round(item["w_ft"] * scale, 2), round(item["h_ft"] * scale, 2)
        fill = "rgba(56,189,248,0.18)" if item["zone"] == "sleeping" else "rgba(52,211,153,0.16)"
        stroke = "#7dd3fc" if item["zone"] == "sleeping" else "#6ee7b7"
        parts.append(f'<rect x="{ix}" y="{iy}" width="{iw}" height="{ih}" rx="3" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>')
        if item["id"] == "bed":
            parts.append(f'<rect x="{ix + 5}" y="{iy + 5}" width="{round(iw - 10, 2)}" height="{round(scale * 0.9, 2)}" rx="3" fill="rgba(186,230,253,0.25)" stroke="{stroke}" stroke-width="1"/>')
        parts.append(f'<text x="{round(ix + iw/2, 2)}" y="{round(iy + ih/2 + 3, 2)}" text-anchor="middle" fill="#f8fafc" font-family="monospace" font-size="9">{html.escape(item["label"])}</text>')

    # 4-side Windows
    for win in geom["openings"]["windows"]:
        wx, wy = px(win["x_ft"]), py(win["y_ft"])
        ww = round(win["width_ft"] * scale, 2)
        if win["orientation"] == "horizontal":
            parts.append(f'<rect x="{wx}" y="{wy - 4}" width="{ww}" height="8" fill="#071324" stroke="#38bdf8" stroke-width="2"/>')
            parts.append(f'<line x1="{wx}" y1="{wy}" x2="{wx + ww}" y2="{wy}" stroke="#bae6fd" stroke-width="1.5"/>')
            lbl_y = wy - 10 if win["side"] == "north" else wy + 18
            parts.append(f'<text x="{wx + ww/2}" y="{lbl_y}" text-anchor="middle" fill="#93c5fd" font-family="monospace" font-size="9">{html.escape(win["label"])}</text>')
        else:
            parts.append(f'<rect x="{wx - 4}" y="{wy}" width="8" height="{ww}" fill="#071324" stroke="#38bdf8" stroke-width="2"/>')
            parts.append(f'<line x1="{wx}" y1="{wy}" x2="{wx}" y2="{wy + ww}" stroke="#bae6fd" stroke-width="1.5"/>')
            lbl_x = wx - 10 if win["side"] == "west" else wx + 10
            anchor = "end" if win["side"] == "west" else "start"
            parts.append(f'<text x="{lbl_x}" y="{wy + ww/2 + 3}" text-anchor="{anchor}" fill="#93c5fd" font-family="monospace" font-size="9">{html.escape(win["label"])}</text>')

    # Door & swing arc
    door = geom["openings"]["door"]
    dx = px(door["x_ft"])
    dy = py(door["y_ft"])
    dw = round(door["width_ft"] * scale, 2)
    parts.append(f'<rect x="{dx}" y="{dy - 5}" width="{dw}" height="10" fill="#071324"/>')
    if door["type"] == "single":
        parts.append(f'<line x1="{dx}" y1="{dy}" x2="{dx}" y2="{dy - dw}" stroke="#fbbf24" stroke-width="2.2"/>')
        parts.append(f'<path d="M {dx} {dy - dw} A {dw} {dw} 0 0 1 {dx + dw} {dy}" fill="none" stroke="#fbbf24" stroke-width="1.2" stroke-dasharray="4 3"/>')
        parts.append(f'<text x="{dx + dw/2}" y="{dy + 18}" text-anchor="middle" fill="#fde68a" font-family="monospace" font-size="9">SINGLE ENTRY (36")</text>')
    else:
        half = round(dw / 2.0, 2)
        parts.append(f'<line x1="{dx}" y1="{dy}" x2="{dx}" y2="{dy - half}" stroke="#fbbf24" stroke-width="2.2"/>')
        parts.append(f'<line x1="{dx + dw}" y1="{dy}" x2="{dx + dw}" y2="{dy - half}" stroke="#fbbf24" stroke-width="2.2"/>')
        parts.append(f'<path d="M {dx} {dy - half} A {half} {half} 0 0 1 {dx + half} {dy}" fill="none" stroke="#fbbf24" stroke-width="1.2" stroke-dasharray="4 3"/>')
        parts.append(f'<path d="M {dx + dw} {dy - half} A {half} {half} 0 0 0 {dx + half} {dy}" fill="none" stroke="#fbbf24" stroke-width="1.2" stroke-dasharray="4 3"/>')
        parts.append(f'<text x="{dx + dw/2}" y="{dy + 18}" text-anchor="middle" fill="#fde68a" font-family="monospace" font-size="9">DOUBLE ENTRY (60")</text>')

    # Electrical outlets + Solar badge
    for outlet in geom.get("outlets", []):
        ox, oy = px(outlet["x_ft"]), py(outlet["y_ft"])
        parts.append(f'<circle cx="{ox}" cy="{oy}" r="5" fill="#f59e0b" stroke="#071324" stroke-width="1.5"/>')
        parts.append(f'<text x="{ox}" y="{oy - 8}" text-anchor="middle" fill="#fcd34d" font-family="monospace" font-size="8">{html.escape(outlet["id"])}</text>')

    # Outer dimension callouts
    top_dim_y = py(0) - 30
    parts.append(f'<line x1="{px(0)}" y1="{top_dim_y}" x2="{px(w_ft)}" y2="{top_dim_y}" stroke="#94a3b8" stroke-width="1.2"/>')
    parts.append(f'<text x="{px(w_ft/2)}" y="{top_dim_y - 6}" text-anchor="middle" fill="#e2e8f0" font-family="monospace" font-size="11" font-weight="bold">{int(w_ft)}\'-0" ({int(cfg["area_sqft"])} SQ FT)</text>')

    left_dim_x = px(0) - 38
    parts.append(f'<line x1="{left_dim_x}" y1="{py(0)}" x2="{left_dim_x}" y2="{py(l_ft)}" stroke="#94a3b8" stroke-width="1.2"/>')
    parts.append(f'<text x="{left_dim_x - 8}" y="{py(l_ft/2)}" text-anchor="middle" transform="rotate(-90 {left_dim_x - 8} {py(l_ft/2)})" fill="#e2e8f0" font-family="monospace" font-size="11" font-weight="bold">{int(l_ft)}\'-0"</text>')

    # Title block footer
    spec_text = (
        f"FRAME: {cfg['frame'].upper()}  |  ROOF: {cfg['roof'].upper()}  |  "
        f"SOLAR: {'ON' if cfg['solar'] else 'OFF'}  |  PLUMBING: {'ON' if cfg['plumbing'] else 'OFF'}"
    )
    parts.append(f'<text x="{vb_w / 2}" y="{vb_h - 12}" text-anchor="middle" fill="#94a3b8" font-family="monospace" font-size="10">{html.escape(spec_text)}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def build_plan_payload(
    size: str = "10x12",
    bed: str = "twin",
    door: str = "single",
    frame: str = "wood",
    roof: str = "metal",
    solar: bool = True,
    plumbing: bool = False,
) -> dict[str, Any]:
    """Build combined Shed Studio JSON payload for the web configurator."""
    cfg = normalize_config(
        size=size,
        bed=bed,
        door=door,
        frame=frame,
        roof=roof,
        solar=solar,
        plumbing=plumbing,
    )
    geom = _compute_geometry(cfg)
    utilities = _compute_utilities(cfg)
    bom = _compute_bom(cfg, utilities)
    permits = _compute_permits(cfg)
    svg = _render_floorplan_svg(cfg, geom)

    return {
        "config": cfg,
        "geometry": geom,
        "svg": svg,
        "bom": bom,
        "utilities": utilities,
        "permits": permits,
    }


class ShedStudioHandler(BaseHTTPRequestHandler):
    """HTTP request handler serving the Shed Studio UI and `/api/plan` JSON API."""

    server_version = "ShedStudioServer/1.0"

    def _send_bytes(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", body)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path in {"/", "/index.html"}:
            if not WEB_INDEX_PATH.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "web/index.html not found"})
                return
            self._send_bytes(
                HTTPStatus.OK,
                "text/html; charset=utf-8",
                WEB_INDEX_PATH.read_bytes(),
            )
            return

        if parsed.path == "/api/health":
            self._send_json(HTTPStatus.OK, {"status": "ok"})
            return

        if parsed.path == "/api/plan":
            params = parse_qs(parsed.query)
            payload = build_plan_payload(
                size=params.get("size", ["10x12"])[0],
                bed=params.get("bed", ["twin"])[0],
                door=params.get("door", ["single"])[0],
                frame=params.get("frame", ["wood"])[0],
                roof=params.get("roof", ["metal"])[0],
                solar=_parse_bool(params.get("solar", ["true"])[0], True),
                plumbing=_parse_bool(params.get("plumbing", ["false"])[0], False),
            )
            self._send_json(HTTPStatus.OK, payload)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown endpoint: {parsed.path}"})

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


def create_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    """Instantiate a `ThreadingHTTPServer` bound to `(host, port)`."""
    return ThreadingHTTPServer((host, port), ShedStudioHandler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Shed Studio Configurator web server.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    args = parser.parse_args(argv)

    server = create_server(args.host, args.port)
    print(f"Shed Studio Configurator serving at http://{args.host}:{server.server_address[1]}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
