"""Off-grid solar/electrical load calculator and permit checklist engine."""

from __future__ import annotations

import math
from typing import Any

PEAK_SUN_HOURS = 4.5
SOLAR_LOSS_MARGIN = 0.25
AUTONOMY_DAYS = 1.5
BATTERY_VOLTAGE_V = 48.0
ACCESSORY_EXEMPTION_MAX_SQFT = 120.0
GFCI_CIRCUIT_SAFE_WATTS = 1440.0  # 15A * 120V * 80% continuous load rule


def size_solar_electrical(
    daily_studio_hours: float = 8.0,
    studio_watts: float = 250.0,
    lighting_watts: float = 40.0,
    mini_split_watts: float = 450.0,
    include_solar: bool = True,
) -> dict[str, Any]:
    """Size an off-grid solar and electrical system for the shed studio.

    Calculates daily energy demand (Wh), recommended PV array wattage assuming
    4.5 peak sun hours and a 25% system loss margin, 48V LiFePO4 battery bank
    capacity for 1.5 days of autonomy, pure-sine inverter rating, and GFCI
    branch circuit count.

    Args:
        daily_studio_hours: Hours per day the studio load operates.
        studio_watts: Workstation/audio/equipment draw in watts.
        lighting_watts: Interior and exterior LED lighting draw in watts.
        mini_split_watts: Average running wattage of mini-split HVAC unit.
        include_solar: Whether to size off-grid solar PV + battery + inverter.

    Returns:
        Dictionary of electrical load metrics and component sizing specs.
    """
    if daily_studio_hours < 0:
        raise ValueError("daily_studio_hours must be non-negative.")
    if studio_watts < 0 or lighting_watts < 0 or mini_split_watts < 0:
        raise ValueError("Wattage inputs must be non-negative.")

    total_load_watts = round(studio_watts + lighting_watts + mini_split_watts, 2)
    daily_wh = round(daily_studio_hours * total_load_watts, 2)
    daily_kwh = round(daily_wh / 1000.0, 3)

    # GFCI outlet circuits: at least 2 circuits when load > 0 (workspace + HVAC/utility)
    if total_load_watts == 0:
        gfci_circuit_count = 1
    else:
        base_circuits = math.ceil(total_load_watts / GFCI_CIRCUIT_SAFE_WATTS)
        dedicated_hvac_circuit = 1 if mini_split_watts > 0 else 0
        gfci_circuit_count = max(2, base_circuits + dedicated_hvac_circuit)

    if not include_solar:
        return {
            "include_solar": False,
            "daily_studio_hours": float(daily_studio_hours),
            "total_load_watts": total_load_watts,
            "daily_wh": daily_wh,
            "daily_kwh": daily_kwh,
            "peak_sun_hours": PEAK_SUN_HOURS,
            "loss_margin": SOLAR_LOSS_MARGIN,
            "required_solar_watts": 0.0,
            "recommended_solar_watts": 0,
            "autonomy_days": AUTONOMY_DAYS,
            "battery_voltage_v": BATTERY_VOLTAGE_V,
            "battery_kwh": 0.0,
            "battery_ah_48v": 0.0,
            "inverter_watts": 0,
            "gfci_circuit_count": gfci_circuit_count,
            "power_source": "grid_subpanel",
        }

    # PV array sizing: daily Wh inflated by 25% loss margin divided by 4.5 peak sun hours
    required_solar_watts = round((daily_wh * (1.0 + SOLAR_LOSS_MARGIN)) / PEAK_SUN_HOURS, 2)
    recommended_solar_watts = (
        int(math.ceil(required_solar_watts / 100.0) * 100) if required_solar_watts > 0 else 0
    )

    # 48V LiFePO4 battery sizing for 1.5 days autonomy
    battery_kwh = round(daily_kwh * AUTONOMY_DAYS, 2)
    battery_ah_48v = round((battery_kwh * 1000.0) / BATTERY_VOLTAGE_V, 2)

    # Pure sine inverter sizing: 1.5x continuous load headroom, min 1500W (2000W with mini-split)
    if total_load_watts == 0:
        inverter_watts = 0
    else:
        surge_floor = 2000 if mini_split_watts > 0 else 1500
        scaled_inverter = int(math.ceil((total_load_watts * 1.5) / 500.0) * 500)
        inverter_watts = max(surge_floor, scaled_inverter)

    return {
        "include_solar": True,
        "daily_studio_hours": float(daily_studio_hours),
        "total_load_watts": total_load_watts,
        "daily_wh": daily_wh,
        "daily_kwh": daily_kwh,
        "peak_sun_hours": PEAK_SUN_HOURS,
        "loss_margin": SOLAR_LOSS_MARGIN,
        "required_solar_watts": required_solar_watts,
        "recommended_solar_watts": recommended_solar_watts,
        "autonomy_days": AUTONOMY_DAYS,
        "battery_voltage_v": BATTERY_VOLTAGE_V,
        "battery_kwh": battery_kwh,
        "battery_ah_48v": battery_ah_48v,
        "inverter_watts": inverter_watts,
        "gfci_circuit_count": gfci_circuit_count,
        "power_source": "off_grid_solar",
    }


def evaluate_permits(
    area_sqft: float,
    include_electrical: bool = True,
    include_plumbing: bool = False,
) -> dict[str, Any]:
    """Evaluate permit requirements and site compliance checks for the shed studio.

    Args:
        area_sqft: Footprint area of the shed in square feet.
        include_electrical: Whether electrical wiring / solar is installed.
        include_plumbing: Whether water supply / DWV plumbing is installed.

    Returns:
        Structured permit checklist covering accessory exemption vs building
        permit threshold (120 sq ft), trade permits, setbacks, and wind-load checks.
    """
    if area_sqft <= 0:
        raise ValueError("area_sqft must be a positive number.")

    accessory_exempt = area_sqft <= ACCESSORY_EXEMPTION_MAX_SQFT
    building_permit_required = not accessory_exempt
    electrical_permit_required = bool(include_electrical)
    plumbing_permit_required = bool(include_plumbing)

    checklist: list[dict[str, Any]] = [
        {
            "id": "building_permit",
            "title": (
                "Accessory Structure Exemption (<=120 sq ft)"
                if accessory_exempt
                else "Building Permit Required (>120 sq ft)"
            ),
            "required": building_permit_required,
            "exempt": accessory_exempt,
            "status": "exempt_verify_local" if accessory_exempt else "permit_required",
            "notes": (
                f"Footprint is {area_sqft:.1f} sq ft (<= {ACCESSORY_EXEMPTION_MAX_SQFT:.0f} sq ft): "
                "typically exempt from a structural building permit, though sleeping quarters "
                "use may still trigger habitable-space review."
                if accessory_exempt
                else f"Footprint is {area_sqft:.1f} sq ft (> {ACCESSORY_EXEMPTION_MAX_SQFT:.0f} sq ft): "
                "full structural building permit and plan review required."
            ),
        },
        {
            "id": "electrical_permit",
            "title": "Electrical Permit",
            "required": electrical_permit_required,
            "exempt": not electrical_permit_required,
            "status": "permit_required" if electrical_permit_required else "not_applicable",
            "notes": (
                "Electrical permit required for GFCI branch circuits, grounding, and solar PV/battery disconnect."
                if electrical_permit_required
                else "No electrical service or solar wiring selected."
            ),
        },
        {
            "id": "plumbing_permit",
            "title": "Plumbing Permit",
            "required": plumbing_permit_required,
            "exempt": not plumbing_permit_required,
            "status": "permit_required" if plumbing_permit_required else "not_applicable",
            "notes": (
                "Plumbing permit required for potable water supply, backflow prevention, and sewer/septic DWV tie-in."
                if plumbing_permit_required
                else "No plumbing fixtures or drain lines selected."
            ),
        },
        {
            "id": "setback_check",
            "title": "Property Line Setback Check",
            "required": True,
            "exempt": False,
            "status": "inspection_check_required",
            "notes": (
                "Verify side/rear lot line setbacks (typically 3-10 ft), utility easements, "
                "and maximum lot-coverage zoning limits even when building-permit exempt."
            ),
        },
        {
            "id": "wind_load_tie_down",
            "title": "Wind-Load & Hurricane Tie-Down Check",
            "required": True,
            "exempt": False,
            "status": "engineering_check_required",
            "notes": (
                "Confirm foundation pier uplift anchors, continuous load path straps, and "
                "hurricane tie-downs meet local design wind speed (ASCE 7 / Florida Building Code)."
            ),
        },
    ]

    required_permits = [
        item["id"]
        for item in checklist
        if item["id"] in {"building_permit", "electrical_permit", "plumbing_permit"} and item["required"]
    ]

    return {
        "area_sqft": round(float(area_sqft), 2),
        "exemption_threshold_sqft": ACCESSORY_EXEMPTION_MAX_SQFT,
        "accessory_exempt": accessory_exempt,
        "building_permit_required": building_permit_required,
        "electrical_permit_required": electrical_permit_required,
        "plumbing_permit_required": plumbing_permit_required,
        "setback_check_required": True,
        "wind_load_check_required": True,
        "required_permits": required_permits,
        "total_permits_required": len(required_permits),
        "checklist": checklist,
    }
