"""Unit tests for parametric shed geometry and architectural SVG floorplan."""

from __future__ import annotations

import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT_DIR = str(Path(__file__).resolve().parents[1])
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from shed_studio.floorplan_svg import render_floorplan_svg
from shed_studio.geometry import ShedSpec, compute_architecture


def _rects_overlap(a: dict[str, float], b: dict[str, float]) -> bool:
    """Return True if two axis-aligned rectangles overlap with positive area."""
    return (
        a["x_in"] < b["x_in"] + b["width_in"]
        and a["x_in"] + a["width_in"] > b["x_in"]
        and a["y_in"] < b["y_in"] + b["height_in"]
        and a["y_in"] + a["height_in"] > b["y_in"]
    )


class TestShedSpecValidation:
    """Tests for ShedSpec defaults and parameter validation."""

    @pytest.mark.parametrize(
        "width_ft,length_ft,expected_area",
        [
            (10, 12, 120.0),
            (12, 16, 192.0),
            (10, 20, 200.0),
        ],
    )
    def test_valid_area_bounds(self, width_ft: float, length_ft: float, expected_area: float) -> None:
        spec = ShedSpec(width_ft=width_ft, length_ft=length_ft)
        assert spec.area_sqft == expected_area

    @pytest.mark.parametrize(
        "width_ft,length_ft",
        [
            (8, 12),   # 96 sq ft < 120
            (10, 11),  # 110 sq ft < 120
            (12, 17),  # 204 sq ft > 200
            (14, 16),  # 224 sq ft > 200
            (0, 12),   # non-positive
            (-10, 12), # negative
        ],
    )
    def test_invalid_area_raises(self, width_ft: float, length_ft: float) -> None:
        with pytest.raises(ValueError):
            ShedSpec(width_ft=width_ft, length_ft=length_ft)

    def test_invalid_options_raise(self) -> None:
        with pytest.raises(ValueError):
            ShedSpec(bed_size="queen")  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            ShedSpec(door_type="sliding")  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            ShedSpec(frame_type="concrete")  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            ShedSpec(roof_type="thatch")  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            ShedSpec(wall_height_ft=0)
        with pytest.raises(ValueError):
            ShedSpec(roof_pitch_deg=70.0)


class TestComputeArchitecture:
    """Tests for compute_architecture framing, openings, insulation, and layout."""

    def test_10x12_preset_framing_and_insulation(self) -> None:
        spec = ShedSpec(
            width_ft=10,
            length_ft=12,
            bed_size="twin",
            door_type="single",
            frame_type="wood",
            roof_type="shingle",
        )
        arch = compute_architecture(spec)

        dims = arch["dimensions"]
        assert dims["area_sqft"] == 120.0
        assert dims["perimeter_ft"] == 44.0
        assert dims["ridge_height_ft"] > spec.wall_height_ft

        framing = arch["framing"]
        assert framing["stud_spacing_in"] == 16
        assert framing["wall_studs_by_side"] == {
            "north": math.ceil(120 / 16) + 1,  # 9
            "south": math.ceil(120 / 16) + 1,  # 9
            "west": math.ceil(144 / 16) + 1,   # 10
            "east": math.ceil(144 / 16) + 1,   # 10
        }
        assert framing["oc_wall_studs"] == 38
        assert framing["total_wall_studs"] >= 38
        assert framing["bottom_plate_linear_ft"] == 44.0
        assert framing["top_plates_linear_ft"] == 88.0
        assert framing["total_plates_linear_ft"] == 132.0
        assert framing["rafter_pairs"] == math.ceil(144 / 16) + 1
        assert framing["rafter_count"] == 2 * framing["rafter_pairs"]
        assert framing["ridge_beam_count"] == 1
        assert framing["ridge_beam_length_ft"] == 12.0

        ins = arch["insulation_and_roof"]
        assert ins["wall_r_value"] == 15
        assert ins["ceiling_r_value"] == 30
        assert ins["ceiling_insulation_sqft"] == 120.0
        assert 0 < ins["wall_insulation_sqft"] < ins["wall_gross_sqft"]
        assert ins["roof_area_sqft"] > 120.0

    def test_12x16_preset_full_bed_double_door_metal(self) -> None:
        spec = ShedSpec(
            width_ft=12,
            length_ft=16,
            bed_size="full",
            door_type="double",
            frame_type="metal",
            roof_type="metal",
            roof_pitch_deg=25.0,
        )
        arch = compute_architecture(spec)

        assert arch["dimensions"]["area_sqft"] == 192.0
        assert arch["framing"]["frame_type"] == "metal"
        assert arch["openings"]["door_width_in"] == 60
        assert arch["openings"]["door"]["leaves"] == 2
        assert arch["openings"]["door"]["swing_radius_in"] == 30.0
        assert arch["insulation_and_roof"]["ceiling_insulation_sqft"] == 192.0
        assert arch["layout"]["walk_clearance_ok"] is True
        assert arch["layout"]["min_walk_clearance_in"] >= 30.0

    def test_four_side_window_guarantee_and_non_overlap(self) -> None:
        for width_ft, length_ft, door_type in [
            (10, 12, "single"),
            (10, 12, "double"),
            (12, 16, "single"),
            (12, 16, "double"),
        ]:
            spec = ShedSpec(width_ft=width_ft, length_ft=length_ft, door_type=door_type)  # type: ignore[arg-type]
            arch = compute_architecture(spec)
            openings = arch["openings"]
            assert openings["window_count"] >= 4
            walls = {w["wall"] for w in openings["windows"]}
            assert walls == {"north", "south", "west", "east"}

            door = openings["door"]
            south_wins = [w for w in openings["windows"] if w["wall"] == "south"]
            assert len(south_wins) >= 1
            for win in south_wins:
                assert win["x_in"] >= door["x_in"] + door["width_in"] or (
                    win["x_in"] + win["width_in"] <= door["x_in"]
                )

    @pytest.mark.parametrize("width_ft,length_ft", [(10, 12), (12, 16)])
    @pytest.mark.parametrize("bed_size", ["twin", "full"])
    @pytest.mark.parametrize("door_type", ["single", "double"])
    def test_layout_clearance_and_non_overlapping_furniture(
        self, width_ft: int, length_ft: int, bed_size: str, door_type: str
    ) -> None:
        spec = ShedSpec(
            width_ft=width_ft,
            length_ft=length_ft,
            bed_size=bed_size,  # type: ignore[arg-type]
            door_type=door_type,  # type: ignore[arg-type]
        )
        arch = compute_architecture(spec)
        layout = arch["layout"]

        assert layout["walk_clearance_ok"] is True
        assert layout["min_walk_clearance_in"] >= 30.0

        dims = arch["dimensions"]
        t = dims["wall_thickness_in"]
        inner_x1 = dims["width_in"] - t
        inner_y1 = dims["length_in"] - t

        items = [
            layout["sleeping_zone"]["bed"],
            layout["sleeping_zone"]["nightstand"],
            layout["studio_zone"]["desk"],
            layout["studio_zone"]["chair"],
            layout["studio_zone"]["shelving"],
        ]
        for item in items:
            assert item["x_in"] >= t
            assert item["y_in"] >= t
            assert item["x_in"] + item["width_in"] <= inner_x1
            assert item["y_in"] + item["height_in"] <= inner_y1

        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                assert not _rects_overlap(items[i], items[j]), (
                    f"{items[i]['label']} overlaps {items[j]['label']}"
                )

    def test_narrow_shed_fails_walk_clearance_check(self) -> None:
        # 6x20 = 120 sq ft passes area check, but 6 ft width cannot clear 75" bed + 30" walkway.
        spec = ShedSpec(width_ft=6, length_ft=20, bed_size="twin", door_type="single")
        arch = compute_architecture(spec)
        assert arch["layout"]["walk_clearance_ok"] is False
        assert arch["layout"]["min_walk_clearance_in"] < 30.0


class TestFloorplanSVG:
    """Tests for architectural dark-blueprint SVG rendering."""

    @pytest.mark.parametrize(
        "width_ft,length_ft,bed_size,door_type,expected_area_text",
        [
            (10, 12, "twin", "single", "120 SQ FT"),
            (12, 16, "full", "double", "192 SQ FT"),
        ],
    )
    def test_valid_svg_and_required_elements(
        self,
        width_ft: int,
        length_ft: int,
        bed_size: str,
        door_type: str,
        expected_area_text: str,
    ) -> None:
        spec = ShedSpec(
            width_ft=width_ft,
            length_ft=length_ft,
            bed_size=bed_size,  # type: ignore[arg-type]
            door_type=door_type,  # type: ignore[arg-type]
        )
        svg = render_floorplan_svg(spec)
        root = ET.fromstring(svg)

        assert root.tag == "{http://www.w3.org/2000/svg}svg"
        assert "#0a1628" in svg  # dark-blueprint background
        assert expected_area_text in svg
        assert "SLEEPING ZONE" in svg
        assert "STUDIO WORKSPACE" in svg
        assert f"{bed_size.upper()} BED" in svg
        assert "NIGHTSTAND" in svg
        assert "STUDIO DESK" in svg
        assert "CHAIR" in svg
        assert "SHELVING" in svg
        assert "36\" SINGLE DOOR" in svg if door_type == "single" else "60\" DOUBLE DOOR" in svg

        # Verify all 4 window wall groups exist in XML
        win_walls = {
            elem.attrib["data-wall"]
            for elem in root.iter("{http://www.w3.org/2000/svg}rect")
            if "data-wall" in elem.attrib
        }
        assert win_walls == {"north", "south", "west", "east"}

        # Verify door swing arc(s) present
        door_group = next(
            elem
            for elem in root.iter("{http://www.w3.org/2000/svg}g")
            if elem.attrib.get("id") == "door"
        )
        swing_paths = [
            child
            for child in door_group
            if child.tag == "{http://www.w3.org/2000/svg}path"
        ]
        assert len(swing_paths) == (1 if door_type == "single" else 2)
