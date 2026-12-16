"""Bill of Materials (BOM) and cost estimator for the Shed Studio Builder."""

from __future__ import annotations

import math
from typing import Any

WALL_HEIGHT_FT = 8.0
ROOF_PITCH_OVERHANG_FACTOR = 1.18
WINDOW_COUNT = 4
WINDOW_AREA_EACH_SQFT = 12.0  # 3 ft x 4 ft double-pane window
CONTINGENCY_RATE = 0.10

FRAME_UNIT_COSTS = {
    "wood": {
        "unit_name": "stud_equiv",
        "label": "Dimensional Lumber Framing (2x4/2x6 SPF studs, plates, joists, rafters)",
        "unit_price": 7.50,
    },
    "metal": {
        "unit_name": "stud_equiv",
        "label": "Light-Gauge Steel Framing (20ga steel studs, tracks, joists, rafters)",
        "unit_price": 12.25,
    },
}

ROOF_UNIT_COSTS = {
    "metal": {
        "label": "Standing-Seam Metal Roofing Panels + Underlayment",
        "unit_price": 5.50,
    },
    "shingle": {
        "label": "Architectural Asphalt Shingles + Synthetic Underlayment",
        "unit_price": 3.25,
    },
}

DOOR_UNIT_COSTS = {
    "single": {
        "label": "36-inch Insulated Exterior Single Entry Door Unit",
        "opening_sqft": 21.0,
        "unit_price": 420.00,
    },
    "double": {
        "label": "60-inch Insulated Exterior Double Entry Door Unit",
        "opening_sqft": 35.0,
        "unit_price": 850.00,
    },
}

SIDING_UNIT_PRICE_SQFT = 3.85
INSULATION_UNIT_PRICE_SQFT = 1.40
WINDOW_UNIT_PRICE = 285.00
PIER_UNIT_PRICE = 75.00
SLAB_ALLOWANCE_PER_SQFT = 6.50
BASE_ELECTRICAL_KIT_PRICE = 650.00
SOLAR_PACKAGE_PRICE = 2650.00
PLUMBING_PACKAGE_PRICE = 1450.00


def _validate_inputs(
    width_ft: float,
    length_ft: float,
    frame_type: str,
    roof_type: str,
    door_type: str,
) -> tuple[str, str, str]:
    if width_ft <= 0 or length_ft <= 0:
        raise ValueError("width_ft and length_ft must be positive numbers.")

    norm_frame = frame_type.strip().lower()
    if norm_frame not in FRAME_UNIT_COSTS:
        raise ValueError(
            f"Unsupported frame_type {frame_type!r}; expected one of {sorted(FRAME_UNIT_COSTS)}."
        )

    norm_roof = roof_type.strip().lower()
    if norm_roof not in ROOF_UNIT_COSTS:
        raise ValueError(
            f"Unsupported roof_type {roof_type!r}; expected one of {sorted(ROOF_UNIT_COSTS)}."
        )

    norm_door = door_type.strip().lower()
    if norm_door not in DOOR_UNIT_COSTS:
        raise ValueError(
            f"Unsupported door_type {door_type!r}; expected one of {sorted(DOOR_UNIT_COSTS)}."
        )

    return norm_frame, norm_roof, norm_door


def _line_item(
    category: str,
    name: str,
    quantity: float,
    unit: str,
    unit_price: float,
) -> dict[str, Any]:
    total_cost = round(quantity * unit_price, 2)
    return {
        "category": category,
        "name": name,
        "quantity": round(quantity, 2),
        "unit": unit,
        "unit_price": round(unit_price, 2),
        "total_cost": total_cost,
    }


def calculate_bom(
    width_ft: float,
    length_ft: float,
    frame_type: str = "wood",
    roof_type: str = "metal",
    door_type: str = "double",
    include_plumbing: bool = False,
    include_solar: bool = True,
) -> dict[str, Any]:
    """Compute itemized Bill of Materials and cost estimate for a shed studio.

    Args:
        width_ft: Shed exterior width in feet.
        length_ft: Shed exterior length in feet.
        frame_type: Structural framing material ("wood" or "metal").
        roof_type: Roofing material ("metal" or "shingle").
        door_type: Entry door configuration ("single" or "double").
        include_plumbing: Whether to include sink/restroom rough-in plumbing package.
        include_solar: Whether to include the off-grid solar hardware package.

    Returns:
        Dictionary containing dimensions, selected options, itemized BOM entries,
        category subtotals, and subtotal/total cost estimates.
    """
    norm_frame, norm_roof, norm_door = _validate_inputs(
        width_ft, length_ft, frame_type, roof_type, door_type
    )

    floor_area_sqft = round(width_ft * length_ft, 2)
    perimeter_ft = round(2.0 * (width_ft + length_ft), 2)
    gross_wall_area_sqft = round(perimeter_ft * WALL_HEIGHT_FT, 2)
    door_spec = DOOR_UNIT_COSTS[norm_door]
    openings_sqft = WINDOW_COUNT * WINDOW_AREA_EACH_SQFT + door_spec["opening_sqft"]
    net_wall_area_sqft = max(round(gross_wall_area_sqft - openings_sqft, 2), 1.0)
    siding_sqft = round(net_wall_area_sqft * 1.10, 2)  # 10% cut/waste allowance
    roof_area_sqft = round(floor_area_sqft * ROOF_PITCH_OVERHANG_FACTOR, 2)
    insulation_sqft = round(net_wall_area_sqft + floor_area_sqft, 2)

    # Framing members: 16" OC wall studs + corners/headers + floor joists + rafters
    wall_studs = math.ceil((perimeter_ft * 12.0) / 16.0) + 14
    floor_joists = math.ceil((length_ft * 12.0) / 16.0) + 2
    roof_rafters = math.ceil((length_ft * 12.0) / 16.0) + 2
    framing_units = wall_studs + floor_joists + roof_rafters

    # Foundation: concrete piers spaced ~4-5 ft plus perimeter/skid support
    pier_count = max(6, math.ceil(width_ft / 5.0 + 1) * math.ceil(length_ft / 4.0 + 1))

    frame_spec = FRAME_UNIT_COSTS[norm_frame]
    roof_spec = ROOF_UNIT_COSTS[norm_roof]

    items: list[dict[str, Any]] = [
        _line_item(
            "framing",
            frame_spec["label"],
            framing_units,
            frame_spec["unit_name"],
            frame_spec["unit_price"],
        ),
        _line_item(
            "siding",
            "Weather-Resistant Exterior Siding + Housewrap",
            siding_sqft,
            "sq_ft",
            SIDING_UNIT_PRICE_SQFT,
        ),
        _line_item(
            "roofing",
            roof_spec["label"],
            roof_area_sqft,
            "sq_ft",
            roof_spec["unit_price"],
        ),
        _line_item(
            "insulation",
            "R-15/R-19 Wall & Ceiling Insulation Batts + Vapor Barrier",
            insulation_sqft,
            "sq_ft",
            INSULATION_UNIT_PRICE_SQFT,
        ),
        _line_item(
            "windows",
            "Double-Pane Low-E Vinyl Windows (1 per wall)",
            WINDOW_COUNT,
            "unit",
            WINDOW_UNIT_PRICE,
        ),
        _line_item(
            "door",
            door_spec["label"],
            1,
            "unit",
            door_spec["unit_price"],
        ),
        _line_item(
            "foundation",
            "Concrete Foundation Piers & Anchors",
            pier_count,
            "pier",
            PIER_UNIT_PRICE,
        ),
        _line_item(
            "foundation",
            "Compacted Gravel Pad / Concrete Slab Base Allowance",
            floor_area_sqft,
            "sq_ft",
            SLAB_ALLOWANCE_PER_SQFT,
        ),
        _line_item(
            "electrical",
            "Interior AC Wiring, Load Center & GFCI Outlets",
            1,
            "kit",
            BASE_ELECTRICAL_KIT_PRICE,
        ),
    ]

    if include_solar:
        items.append(
            _line_item(
                "solar",
                "Off-Grid Solar Kit (PV Panels, MPPT Inverter & 48V LiFePO4 Battery)",
                1,
                "kit",
                SOLAR_PACKAGE_PRICE,
            )
        )

    if include_plumbing:
        items.append(
            _line_item(
                "plumbing",
                "Optional Sink / Restroom Rough-In Plumbing (PEX, PVC DWV, Compact Fixture)",
                1,
                "kit",
                PLUMBING_PACKAGE_PRICE,
            )
        )

    categories: dict[str, float] = {
        "framing": 0.0,
        "siding": 0.0,
        "roofing": 0.0,
        "insulation": 0.0,
        "windows": 0.0,
        "door": 0.0,
        "foundation": 0.0,
        "electrical": 0.0,
        "solar": 0.0,
        "plumbing": 0.0,
    }
    for item in items:
        cat = item["category"]
        categories[cat] = round(categories[cat] + item["total_cost"], 2)

    subtotal_cost = round(sum(item["total_cost"] for item in items), 2)
    contingency_cost = round(subtotal_cost * CONTINGENCY_RATE, 2)
    total_cost = round(subtotal_cost + contingency_cost, 2)
    cost_per_sqft = round(total_cost / floor_area_sqft, 2)

    return {
        "dimensions": {
            "width_ft": float(width_ft),
            "length_ft": float(length_ft),
            "wall_height_ft": WALL_HEIGHT_FT,
            "floor_area_sqft": floor_area_sqft,
            "perimeter_ft": perimeter_ft,
            "wall_area_sqft": net_wall_area_sqft,
            "roof_area_sqft": roof_area_sqft,
        },
        "options": {
            "frame_type": norm_frame,
            "roof_type": norm_roof,
            "door_type": norm_door,
            "include_plumbing": bool(include_plumbing),
            "include_solar": bool(include_solar),
        },
        "items": items,
        "categories": categories,
        "subtotal_cost": subtotal_cost,
        "contingency_percent": round(CONTINGENCY_RATE * 100.0, 2),
        "contingency_cost": contingency_cost,
        "total_cost": total_cost,
        "cost_per_sqft": cost_per_sqft,
    }
