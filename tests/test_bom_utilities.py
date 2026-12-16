"""Unit tests for BOM cost estimator, solar sizing, and permit checklist engine."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shed_studio.bom import calculate_bom
from shed_studio.utilities import evaluate_permits, size_solar_electrical


class TestCalculateBom:
    def test_wood_vs_metal_framing_cost(self):
        wood = calculate_bom(10, 12, frame_type="wood", roof_type="metal", door_type="double")
        metal = calculate_bom(10, 12, frame_type="metal", roof_type="metal", door_type="double")

        assert wood["dimensions"]["floor_area_sqft"] == 120.0
        assert wood["categories"]["framing"] > 0
        assert metal["categories"]["framing"] > wood["categories"]["framing"]
        assert metal["subtotal_cost"] > wood["subtotal_cost"]
        assert metal["total_cost"] > wood["total_cost"]

        # Verify subtotal and total consistency
        item_sum = round(sum(item["total_cost"] for item in wood["items"]), 2)
        assert wood["subtotal_cost"] == item_sum
        assert wood["total_cost"] == round(wood["subtotal_cost"] + wood["contingency_cost"], 2)

    def test_shingle_vs_metal_roof_cost(self):
        shingle = calculate_bom(12, 16, frame_type="wood", roof_type="shingle", door_type="single")
        metal_roof = calculate_bom(12, 16, frame_type="wood", roof_type="metal", door_type="single")

        assert shingle["dimensions"]["floor_area_sqft"] == 192.0
        assert metal_roof["categories"]["roofing"] > shingle["categories"]["roofing"]
        assert metal_roof["total_cost"] > shingle["total_cost"]

        # Verify all core BOM categories are populated
        for cat in ("framing", "siding", "roofing", "insulation", "windows", "door", "foundation", "electrical"):
            assert shingle["categories"][cat] > 0

        # Verify 4 double-pane windows are included
        window_items = [item for item in shingle["items"] if item["category"] == "windows"]
        assert len(window_items) == 1
        assert window_items[0]["quantity"] == 4

    def test_single_vs_double_door_and_solar_toggle(self):
        single_no_solar = calculate_bom(10, 12, door_type="single", include_solar=False)
        double_with_solar = calculate_bom(10, 12, door_type="double", include_solar=True)

        assert double_with_solar["categories"]["door"] > single_no_solar["categories"]["door"]
        assert single_no_solar["categories"]["solar"] == 0.0
        assert double_with_solar["categories"]["solar"] > 0.0

    def test_optional_plumbing_toggle(self):
        without_plumbing = calculate_bom(12, 16, include_plumbing=False)
        with_plumbing = calculate_bom(12, 16, include_plumbing=True)

        assert without_plumbing["options"]["include_plumbing"] is False
        assert with_plumbing["options"]["include_plumbing"] is True
        assert without_plumbing["categories"]["plumbing"] == 0.0
        assert with_plumbing["categories"]["plumbing"] > 0.0
        assert with_plumbing["subtotal_cost"] > without_plumbing["subtotal_cost"]

        plumbing_items = [i for i in with_plumbing["items"] if i["category"] == "plumbing"]
        assert len(plumbing_items) == 1

    def test_invalid_bom_inputs(self):
        with pytest.raises(ValueError):
            calculate_bom(0, 12)
        with pytest.raises(ValueError):
            calculate_bom(10, 12, frame_type="bamboo")
        with pytest.raises(ValueError):
            calculate_bom(10, 12, roof_type="thatch")
        with pytest.raises(ValueError):
            calculate_bom(10, 12, door_type="sliding")


class TestSolarElectricalSizing:
    def test_default_solar_sizing_math(self):
        res = size_solar_electrical(
            daily_studio_hours=8.0,
            studio_watts=250.0,
            lighting_watts=40.0,
            mini_split_watts=450.0,
            include_solar=True,
        )

        # 250 + 40 + 450 = 740 W * 8 h = 5920 Wh
        assert res["total_load_watts"] == 740.0
        assert res["daily_wh"] == 5920.0
        assert res["daily_kwh"] == 5.92

        # (5920 * 1.25) / 4.5 = 1644.44 W -> rounded to 1700 W
        expected_req_solar = round((5920.0 * 1.25) / 4.5, 2)
        assert res["required_solar_watts"] == expected_req_solar
        assert res["recommended_solar_watts"] == 1700

        # 5.92 kWh * 1.5 days autonomy = 8.88 kWh at 48V -> 185.0 Ah
        assert res["battery_voltage_v"] == 48.0
        assert res["battery_kwh"] == 8.88
        assert res["battery_ah_48v"] == round(8880.0 / 48.0, 2)

        # Inverter >= 2000 W with mini-split surge headroom, >= 2 GFCI circuits
        assert res["inverter_watts"] >= 2000
        assert res["gfci_circuit_count"] >= 2
        assert res["power_source"] == "off_grid_solar"

    def test_solar_disabled_returns_grid_subpanel(self):
        res = size_solar_electrical(
            daily_studio_hours=6.0,
            studio_watts=300.0,
            lighting_watts=50.0,
            mini_split_watts=0.0,
            include_solar=False,
        )

        assert res["daily_wh"] == 2100.0
        assert res["required_solar_watts"] == 0.0
        assert res["recommended_solar_watts"] == 0
        assert res["battery_kwh"] == 0.0
        assert res["inverter_watts"] == 0
        assert res["gfci_circuit_count"] >= 2
        assert res["power_source"] == "grid_subpanel"

    def test_invalid_solar_inputs(self):
        with pytest.raises(ValueError):
            size_solar_electrical(daily_studio_hours=-1)
        with pytest.raises(ValueError):
            size_solar_electrical(studio_watts=-10)


class TestEvaluatePermits:
    def test_120_sqft_accessory_exemption(self):
        permits = evaluate_permits(area_sqft=120.0, include_electrical=True, include_plumbing=False)

        assert permits["accessory_exempt"] is True
        assert permits["building_permit_required"] is False
        assert permits["electrical_permit_required"] is True
        assert permits["plumbing_permit_required"] is False
        assert permits["setback_check_required"] is True
        assert permits["wind_load_check_required"] is True
        assert permits["required_permits"] == ["electrical_permit"]

        by_id = {item["id"]: item for item in permits["checklist"]}
        assert by_id["building_permit"]["exempt"] is True
        assert by_id["building_permit"]["required"] is False
        assert by_id["setback_check"]["required"] is True
        assert by_id["wind_load_tie_down"]["required"] is True

    def test_192_sqft_requires_building_and_trade_permits(self):
        permits = evaluate_permits(area_sqft=192.0, include_electrical=True, include_plumbing=True)

        assert permits["accessory_exempt"] is False
        assert permits["building_permit_required"] is True
        assert permits["electrical_permit_required"] is True
        assert permits["plumbing_permit_required"] is True
        assert permits["total_permits_required"] == 3
        assert set(permits["required_permits"]) == {
            "building_permit",
            "electrical_permit",
            "plumbing_permit",
        }

        by_id = {item["id"]: item for item in permits["checklist"]}
        assert by_id["building_permit"]["status"] == "permit_required"
        assert by_id["electrical_permit"]["status"] == "permit_required"
        assert by_id["plumbing_permit"]["status"] == "permit_required"
        assert by_id["setback_check"]["required"] is True
        assert by_id["wind_load_tie_down"]["required"] is True

    def test_invalid_permit_area(self):
        with pytest.raises(ValueError):
            evaluate_permits(area_sqft=0)
