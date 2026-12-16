"""Tests for the Shed Studio web configurator and stdlib HTTP server."""

from __future__ import annotations

import json
import sys
import threading
import urllib.request
from pathlib import Path

WORKTREE_ROOT = Path(__file__).resolve().parent.parent
if str(WORKTREE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKTREE_ROOT))

from shed_studio.server import build_plan_payload, create_server

INDEX_HTML = WORKTREE_ROOT / "web" / "index.html"


def test_index_html_exists_and_contains_controls() -> None:
    assert INDEX_HTML.is_file(), "web/index.html must exist"
    content = INDEX_HTML.read_text(encoding="utf-8")

    # Zero external CDN dependencies
    lower = content.lower()
    assert "cdn." not in lower
    assert "<script src=" not in lower
    assert '<link rel="stylesheet"' not in lower
    assert "https://" not in lower

    # Required configuration controls
    for expected in (
        "10×12 ft (120 sq ft)",
        "12×16 ft (192 sq ft)",
        'data-control="bed" data-value="twin"',
        'data-control="bed" data-value="full"',
        'data-control="door" data-value="single"',
        'data-control="door" data-value="double"',
        'data-control="frame" data-value="wood"',
        'data-control="frame" data-value="metal"',
        'data-control="roof" data-value="metal"',
        'data-control="roof" data-value="shingle"',
        "Solar + Electrical",
        "Optional Plumbing (Sink/Restroom)",
        "/api/plan",
    ):
        assert expected in content, f"Missing expected UI control/reference: {expected}"


def test_build_plan_payload_default_and_json_serializable() -> None:
    payload = build_plan_payload()
    encoded = json.dumps(payload)
    decoded = json.loads(encoded)

    assert set(decoded.keys()) == {"config", "geometry", "svg", "bom", "utilities", "permits"}
    assert decoded["config"]["size"] == "10x12"
    assert decoded["config"]["area_sqft"] == 120
    assert decoded["config"]["solar"] is True
    assert decoded["config"]["plumbing"] is False

    # 4-side windows check
    sides = {w["side"] for w in decoded["geometry"]["openings"]["windows"]}
    assert sides == {"north", "south", "east", "west"}

    # Required furniture items
    furniture_ids = {f["id"] for f in decoded["geometry"]["furniture"]}
    assert {"bed", "nightstand", "desk", "chair", "shelving"}.issubset(furniture_ids)

    # SVG output check
    svg = decoded["svg"]
    assert "<svg" in svg and "</svg>" in svg
    assert "SLEEPING ZONE" in svg
    assert "STUDIO WORKSPACE" in svg

    # BOM & Solar & Permits check
    assert decoded["bom"]["estimated_total"] > 0
    assert decoded["utilities"]["solar"]["array_watts"] > 0
    assert decoded["utilities"]["solar"]["battery_kwh"] > 0
    assert decoded["permits"]["requires_building_permit"] is False
    assert len(decoded["permits"]["checklist"]) >= 4


def test_build_plan_payload_large_with_plumbing_and_no_solar() -> None:
    payload = build_plan_payload(
        size="12x16",
        bed="full",
        door="double",
        frame="metal",
        roof="shingle",
        solar=False,
        plumbing=True,
    )

    assert payload["config"]["area_sqft"] == 192
    assert payload["config"]["bed"] == "full"
    assert payload["config"]["door"] == "double"
    assert payload["config"]["frame"] == "metal"
    assert payload["config"]["roof"] == "shingle"
    assert payload["utilities"]["solar"]["enabled"] is False
    assert payload["utilities"]["solar"]["array_watts"] == 0
    assert payload["utilities"]["plumbing"]["enabled"] is True
    assert len(payload["geometry"]["plumbing_fixtures"]) == 3
    assert payload["permits"]["requires_building_permit"] is True
    assert payload["permits"]["requires_plumbing_permit"] is True
    assert payload["permits"]["requires_electrical_permit"] is False


def test_http_server_serves_index_and_api_plan() -> None:
    server = create_server("127.0.0.1", 0)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
            assert resp.status == 200
            html_body = resp.read().decode("utf-8")
            assert "Shed Studio Configurator" in html_body

        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}/api/plan?size=12x16&bed=full&door=double&frame=metal&roof=shingle&solar=true&plumbing=true",
            timeout=5,
        ) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["config"]["area_sqft"] == 192
            assert data["config"]["plumbing"] is True
            assert data["utilities"]["solar"]["panel_count"] == 4
            assert "DOUBLE ENTRY" in data["svg"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
