"""Parametric architecture, framing, insulation, and interior layout geometry."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Literal

BedSize = Literal["twin", "full"]
DoorType = Literal["single", "double"]
FrameType = Literal["wood", "metal"]
RoofType = Literal["shingle", "metal"]

MIN_AREA_SQFT = 120.0
MAX_AREA_SQFT = 200.0
WALL_THICKNESS_IN = 4.5
STUD_SPACING_IN = 16.0
RAFTER_SPACING_IN = 16.0
MIN_WALK_CLEARANCE_IN = 30.0

BED_DIMENSIONS_IN: dict[str, tuple[float, float]] = {
    "twin": (75.0, 38.0),
    "full": (75.0, 54.0),
}

DOOR_WIDTH_IN: dict[str, float] = {
    "single": 36.0,
    "double": 60.0,
}

DOOR_HEIGHT_IN = 80.0
WINDOW_WIDTH_IN = 36.0
WINDOW_HEIGHT_IN = 36.0
SOUTH_WINDOW_WIDTH_IN = 24.0


@dataclass
class ShedSpec:
    """Parametric specification for a mini studio and sleeping shed."""

    width_ft: float = 10.0
    length_ft: float = 12.0
    wall_height_ft: float = 8.0
    bed_size: BedSize = "twin"
    door_type: DoorType = "single"
    frame_type: FrameType = "wood"
    roof_type: RoofType = "shingle"
    roof_pitch_deg: float = 22.0

    def __post_init__(self) -> None:
        self.bed_size = str(self.bed_size).strip().lower()  # type: ignore[assignment]
        self.door_type = str(self.door_type).strip().lower()  # type: ignore[assignment]
        self.frame_type = str(self.frame_type).strip().lower()  # type: ignore[assignment]
        self.roof_type = str(self.roof_type).strip().lower()  # type: ignore[assignment]

        if self.width_ft <= 0 or self.length_ft <= 0:
            raise ValueError("width_ft and length_ft must be positive numbers.")

        area = self.width_ft * self.length_ft
        if not (MIN_AREA_SQFT <= area <= MAX_AREA_SQFT):
            raise ValueError(
                f"Total shed area ({area:.2f} sq ft) must be between "
                f"{MIN_AREA_SQFT:.0f} and {MAX_AREA_SQFT:.0f} sq ft."
            )

        if self.wall_height_ft <= 0:
            raise ValueError("wall_height_ft must be positive.")

        if not (0.0 < self.roof_pitch_deg < 60.0):
            raise ValueError("roof_pitch_deg must be between 0 and 60 degrees (exclusive).")

        if self.bed_size not in BED_DIMENSIONS_IN:
            raise ValueError(f"Unsupported bed_size '{self.bed_size}'; expected 'twin' or 'full'.")

        if self.door_type not in DOOR_WIDTH_IN:
            raise ValueError(
                f"Unsupported door_type '{self.door_type}'; expected 'single' or 'double'."
            )

        if self.frame_type not in ("wood", "metal"):
            raise ValueError(
                f"Unsupported frame_type '{self.frame_type}'; expected 'wood' or 'metal'."
            )

        if self.roof_type not in ("shingle", "metal"):
            raise ValueError(
                f"Unsupported roof_type '{self.roof_type}'; expected 'shingle' or 'metal'."
            )

    @property
    def area_sqft(self) -> float:
        """Total footprint area in square feet."""
        return round(self.width_ft * self.length_ft, 2)


def _oc_stud_count(span_in: float, spacing_in: float = STUD_SPACING_IN) -> int:
    """Return stud count for a wall span at given on-center spacing."""
    return math.ceil(span_in / spacing_in) + 1


def _compute_framing(spec: ShedSpec, width_in: float, length_in: float) -> dict[str, Any]:
    """Calculate exact wall studs, plates, rafters, and ridge beam quantities."""
    north_studs = _oc_stud_count(width_in)
    south_studs = _oc_stud_count(width_in)
    west_studs = _oc_stud_count(length_in)
    east_studs = _oc_stud_count(length_in)
    oc_wall_studs = north_studs + south_studs + west_studs + east_studs

    # 2 king/jack framing studs per opening (4 windows + 1 door = 5 openings -> 10 extra studs)
    opening_king_jack_studs = 10
    total_wall_studs = oc_wall_studs + opening_king_jack_studs

    perimeter_ft = 2.0 * (spec.width_ft + spec.length_ft)
    bottom_plate_linear_ft = round(perimeter_ft, 2)
    top_plates_linear_ft = round(2.0 * perimeter_ft, 2)
    total_plates_linear_ft = round(3.0 * perimeter_ft, 2)

    rafter_pairs = _oc_stud_count(length_in, RAFTER_SPACING_IN)
    rafter_count = 2 * rafter_pairs
    pitch_rad = math.radians(spec.roof_pitch_deg)
    eave_overhang_ft = 1.0
    rafter_run_ft = (spec.width_ft / 2.0) + eave_overhang_ft
    rafter_length_ft = round(rafter_run_ft / math.cos(pitch_rad), 2)

    return {
        "frame_type": spec.frame_type,
        "stud_spacing_in": int(STUD_SPACING_IN),
        "wall_studs_by_side": {
            "north": north_studs,
            "south": south_studs,
            "west": west_studs,
            "east": east_studs,
        },
        "oc_wall_studs": oc_wall_studs,
        "opening_king_jack_studs": opening_king_jack_studs,
        "total_wall_studs": total_wall_studs,
        "bottom_plate_linear_ft": bottom_plate_linear_ft,
        "top_plates_linear_ft": top_plates_linear_ft,
        "total_plates_linear_ft": total_plates_linear_ft,
        "rafter_spacing_in": int(RAFTER_SPACING_IN),
        "rafter_pairs": rafter_pairs,
        "rafter_count": rafter_count,
        "rafter_length_ft": rafter_length_ft,
        "ridge_beam_count": 1,
        "ridge_beam_length_ft": round(spec.length_ft, 2),
    }


def _compute_layout_and_openings(
    spec: ShedSpec, width_in: float, length_in: float
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Compute interior sleeping/studio coordinates, clearances, door, and 4-side windows."""
    t = WALL_THICKNESS_IN
    inner_x0 = t
    inner_y0 = t
    inner_x1 = width_in - t
    inner_y1 = length_in - t

    bed_len_in, bed_w_in = BED_DIMENSIONS_IN[spec.bed_size]
    bed = {
        "x_in": round(inner_x0, 2),
        "y_in": round(inner_y0, 2),
        "width_in": bed_len_in,
        "height_in": bed_w_in,
        "label": f"{spec.bed_size.capitalize()} Bed",
    }

    nightstand_size = 18.0
    nightstand = {
        "x_in": round(bed["x_in"] + bed["width_in"] + 2.0, 2),
        "y_in": round(inner_y0, 2),
        "width_in": nightstand_size,
        "height_in": nightstand_size,
        "label": "Nightstand",
    }

    bed_y1 = bed["y_in"] + bed["height_in"]
    bed_x1 = bed["x_in"] + bed["width_in"]

    desk_depth = 24.0
    desk_len = 48.0
    # Anchor studio zone toward the South end while keeping >= 30.5" clear of the bed.
    zone_y0 = max(bed_y1 + 30.5, inner_y1 - 50.0)
    desk = {
        "x_in": round(inner_x1 - desk_depth, 2),
        "y_in": round(zone_y0, 2),
        "width_in": desk_depth,
        "height_in": desk_len,
        "label": "Studio Desk",
    }

    chair_depth = 13.0  # 18" chair with 5" tucked under desk edge
    chair_w = 18.0
    chair = {
        "x_in": round(desk["x_in"] - chair_depth, 2),
        "y_in": round(desk["y_in"] + (desk_len - chair_w) / 2.0, 2),
        "width_in": chair_depth,
        "height_in": chair_w,
        "label": "Chair",
    }

    shelving_depth = 12.0
    shelving_len = 30.0 if spec.width_ft <= 10.5 else 36.0
    shelving = {
        "x_in": round(inner_x0, 2),
        "y_in": round(zone_y0, 2),
        "width_in": shelving_depth,
        "height_in": shelving_len,
        "label": "Shelving",
    }

    door_w_in = DOOR_WIDTH_IN[spec.door_type]
    leaves = 1 if spec.door_type == "single" else 2
    leaf_radius_in = door_w_in / leaves

    # Place door on South wall centered in the open span between West shelving and Chair.
    shelving_x1 = shelving["x_in"] + shelving["width_in"]
    span_center = (shelving_x1 + chair["x_in"]) / 2.0
    door_x_in = round(
        max(shelving_x1 + 2.0, min(span_center - door_w_in / 2.0, chair["x_in"] - door_w_in - 0.5)),
        2,
    )
    door = {
        "wall": "south",
        "x_in": door_x_in,
        "y_in": round(inner_y1, 2),
        "width_in": door_w_in,
        "swing_radius_in": leaf_radius_in,
        "leaves": leaves,
    }

    # Place South window cleanly to the right of the door opening.
    south_right_start = door_x_in + door_w_in
    south_right_span = inner_x1 - south_right_start
    south_win_w = min(SOUTH_WINDOW_WIDTH_IN, max(18.0, south_right_span - 8.0))
    south_win_x = round(south_right_start + (south_right_span - south_win_w) / 2.0, 2)

    windows = [
        {
            "wall": "north",
            "x_in": round((width_in - WINDOW_WIDTH_IN) / 2.0, 2),
            "y_in": 0.0,
            "width_in": WINDOW_WIDTH_IN,
            "height_in": t,
            "window_height_in": WINDOW_HEIGHT_IN,
            "orientation": "horizontal",
        },
        {
            "wall": "south",
            "x_in": south_win_x,
            "y_in": round(inner_y1, 2),
            "width_in": round(south_win_w, 2),
            "height_in": t,
            "window_height_in": WINDOW_HEIGHT_IN,
            "orientation": "horizontal",
        },
        {
            "wall": "west",
            "x_in": 0.0,
            "y_in": round((length_in - WINDOW_WIDTH_IN) / 2.0, 2),
            "width_in": t,
            "height_in": WINDOW_WIDTH_IN,
            "window_height_in": WINDOW_HEIGHT_IN,
            "orientation": "vertical",
        },
        {
            "wall": "east",
            "x_in": round(inner_x1, 2),
            "y_in": round((length_in - WINDOW_WIDTH_IN) / 2.0, 2),
            "width_in": t,
            "height_in": WINDOW_WIDTH_IN,
            "window_height_in": WINDOW_HEIGHT_IN,
            "orientation": "vertical",
        },
    ]

    openings = {
        "door_type": spec.door_type,
        "door_width_in": int(door_w_in),
        "door_height_in": DOOR_HEIGHT_IN,
        "door": door,
        "window_count": len(windows),
        "windows": windows,
    }

    clearances = {
        "bed_to_desk_in": round(desk["y_in"] - bed_y1, 2),
        "bed_to_shelving_in": round(shelving["y_in"] - bed_y1, 2),
        "bed_to_door_swing_in": round((inner_y1 - leaf_radius_in) - bed_y1, 2),
        "bed_to_east_wall_in": round(inner_x1 - bed_x1, 2),
        "shelving_to_chair_in": round(chair["x_in"] - shelving_x1, 2),
    }
    min_clearance = round(min(clearances.values()), 2)

    layout = {
        "bed_size": spec.bed_size,
        "sleeping_zone": {
            "x_in": round(inner_x0, 2),
            "y_in": round(inner_y0, 2),
            "width_in": round(nightstand["x_in"] + nightstand["width_in"] - inner_x0, 2),
            "height_in": bed_w_in,
            "bed": bed,
            "nightstand": nightstand,
        },
        "studio_zone": {
            "x_in": round(inner_x0, 2),
            "y_in": round(zone_y0, 2),
            "width_in": round(inner_x1 - inner_x0, 2),
            "height_in": round(inner_y1 - zone_y0, 2),
            "desk": desk,
            "chair": chair,
            "shelving": shelving,
        },
        "clearances_in": clearances,
        "min_walk_clearance_in": min_clearance,
        "walk_clearance_required_in": MIN_WALK_CLEARANCE_IN,
        "walk_clearance_ok": min_clearance >= MIN_WALK_CLEARANCE_IN,
    }

    return openings, layout


def _compute_insulation_and_roof(
    spec: ShedSpec, openings: dict[str, Any]
) -> dict[str, Any]:
    """Compute R-15 wall insulation, R-30 ceiling insulation, and roof surface area."""
    perimeter_ft = 2.0 * (spec.width_ft + spec.length_ft)
    wall_gross_sqft = perimeter_ft * spec.wall_height_ft

    door_area_sqft = (openings["door_width_in"] * openings["door_height_in"]) / 144.0
    windows_area_sqft = sum(
        (max(w["width_in"], w["height_in"]) * w["window_height_in"]) / 144.0
        for w in openings["windows"]
    )
    openings_sqft = door_area_sqft + windows_area_sqft
    wall_insulation_sqft = max(0.0, wall_gross_sqft - openings_sqft)

    area_sqft = spec.width_ft * spec.length_ft
    roof_area_sqft = area_sqft / math.cos(math.radians(spec.roof_pitch_deg))

    return {
        "wall_r_value": 15,
        "ceiling_r_value": 30,
        "wall_gross_sqft": round(wall_gross_sqft, 2),
        "openings_sqft": round(openings_sqft, 2),
        "wall_insulation_sqft": round(wall_insulation_sqft, 2),
        "ceiling_insulation_sqft": round(area_sqft, 2),
        "roof_type": spec.roof_type,
        "roof_pitch_deg": spec.roof_pitch_deg,
        "roof_area_sqft": round(roof_area_sqft, 2),
    }


def compute_architecture(spec: ShedSpec) -> dict[str, Any]:
    """Compute complete parametric architectural, framing, and layout data for a shed."""
    width_in = spec.width_ft * 12.0
    length_in = spec.length_ft * 12.0
    inner_width_in = width_in - 2.0 * WALL_THICKNESS_IN
    inner_length_in = length_in - 2.0 * WALL_THICKNESS_IN
    ridge_height_ft = spec.wall_height_ft + (spec.width_ft / 2.0) * math.tan(
        math.radians(spec.roof_pitch_deg)
    )

    framing = _compute_framing(spec, width_in, length_in)
    openings, layout = _compute_layout_and_openings(spec, width_in, length_in)
    insulation_and_roof = _compute_insulation_and_roof(spec, openings)

    return {
        "spec": asdict(spec),
        "dimensions": {
            "width_ft": round(spec.width_ft, 2),
            "length_ft": round(spec.length_ft, 2),
            "width_in": round(width_in, 2),
            "length_in": round(length_in, 2),
            "wall_height_ft": round(spec.wall_height_ft, 2),
            "wall_thickness_in": WALL_THICKNESS_IN,
            "inner_width_in": round(inner_width_in, 2),
            "inner_length_in": round(inner_length_in, 2),
            "area_sqft": spec.area_sqft,
            "perimeter_ft": round(2.0 * (spec.width_ft + spec.length_ft), 2),
            "ridge_height_ft": round(ridge_height_ft, 2),
        },
        "framing": framing,
        "openings": openings,
        "insulation_and_roof": insulation_and_roof,
        "layout": layout,
    }
