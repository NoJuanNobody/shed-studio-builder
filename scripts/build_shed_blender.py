#!/usr/bin/env python3
"""Import outputs/shed_studio_12x16.dxf into Blender 5.2, extrude/build the full 3D
Mini Studio & Sleeping Shed with materials, rooftop solar, interior studio/sleeping furniture,
golden-hour architectural lighting, save outputs/shed_studio_12x16.blend, and render 1920x1080 PNG.
"""
import math
import os
from pathlib import Path
import bpy
import bmesh
from mathutils import Vector

INCH = 0.0254  # exact inch -> meter conversion
ROOT = Path("/Users/alejandrolondono/dev/shed-studio-builder")
DXF_PATH = ROOT / "outputs" / "shed_studio_12x16.dxf"
BLEND_OUT = ROOT / "outputs" / "shed_studio_12x16.blend"
RENDER_OUT = ROOT / "outputs" / "shed_studio_12x16_render.png"


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_collection(name, parent=None):
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def link_obj(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def make_pbr_mat(name, base_color, roughness=0.5, metallic=0.0, emission=None, emission_strength=0.0, transmission=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if transmission > 0.0 and "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = transmission
    if emission is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def add_box(name, x0_in, y0_in, z0_in, x1_in, y1_in, z1_in, mat, col):
    sx = abs(x1_in - x0_in) * INCH
    sy = abs(y1_in - y0_in) * INCH
    sz = abs(z1_in - z0_in) * INCH
    cx = (x0_in + x1_in) * 0.5 * INCH
    cy = (y0_in + y1_in) * 0.5 * INCH
    cz = (z0_in + z1_in) * 0.5 * INCH
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (cx, cy, cz)
    if mat:
        obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def add_cylinder(name, cx_in, cy_in, z0_in, z1_in, r_in, mat, col, segs=32):
    sz = abs(z1_in - z0_in) * INCH
    cz = (z0_in + z1_in) * 0.5 * INCH
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r_in * INCH,
        radius2=r_in * INCH,
        depth=sz,
    )
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (cx_in * INCH, cy_in * INCH, cz)
    if mat:
        obj.data.materials.append(mat)
    link_obj(obj, col)
    return obj


def parse_dxf_entities(dxf_path: Path):
    """Lightweight pure-Python ASCII DXF ENTITIES parser (LWPOLYLINE, LINE, CIRCLE, ARC)."""
    lines = [l.strip() for l in dxf_path.read_text(errors="ignore").splitlines()]
    pairs = [(lines[i], lines[i + 1]) for i in range(0, len(lines) - 1, 2)]
    entities = []
    in_entities = False
    cur = None

    for code, val in pairs:
        if code == "2" and val == "ENTITIES":
            in_entities = True
            continue
        if in_entities and code == "0" and val == "ENDSEC":
            if cur:
                entities.append(cur)
            break
        if not in_entities:
            continue
        if code == "0":
            if cur:
                entities.append(cur)
            cur = {"type": val, "layer": "0", "pts": [], "raw": {}}
        elif cur is not None:
            if code == "8":
                cur["layer"] = val
            elif code == "10":
                cur["raw"]["x"] = float(val)
                cur["pts"].append([float(val), 0.0])
            elif code == "20":
                cur["raw"]["y"] = float(val)
                if cur["pts"]:
                    cur["pts"][-1][1] = float(val)
            elif code == "11":
                cur["raw"]["x2"] = float(val)
            elif code == "21":
                cur["raw"]["y2"] = float(val)
            elif code == "40":
                cur["raw"]["r"] = float(val)
            elif code == "50":
                cur["raw"]["a0"] = float(val)
            elif code == "51":
                cur["raw"]["a1"] = float(val)
            elif code == "70":
                cur["raw"]["flags"] = int(val)
    return entities


def import_dxf_plan_curves(entities, col, mat):
    """Create 3D curve geometry from every DXF entity right on the floor slab (z=0.5")."""
    z = 0.5 * INCH
    for idx, ent in enumerate(entities):
        etype = ent["type"]
        layer = ent["layer"]
        curve_data = bpy.data.curves.new(f"DXF_{layer}_{etype}_{idx}", type="CURVE")
        curve_data.dimensions = "3D"
        curve_data.bevel_depth = 0.004

        if etype in ("LWPOLYLINE", "POLYLINE") and len(ent["pts"]) >= 2:
            sp = curve_data.splines.new("POLY")
            pts = ent["pts"]
            sp.points.add(len(pts) - 1)
            for i, (x, y) in enumerate(pts):
                sp.points[i].co = (x * INCH, y * INCH, z, 1.0)
            if ent["raw"].get("flags", 0) & 1:
                sp.use_cyclic_u = True
        elif etype == "LINE" and "x2" in ent["raw"]:
            sp = curve_data.splines.new("POLY")
            sp.points.add(1)
            sp.points[0].co = (ent["raw"]["x"] * INCH, ent["raw"]["y"] * INCH, z, 1.0)
            sp.points[1].co = (ent["raw"]["x2"] * INCH, ent["raw"]["y2"] * INCH, z, 1.0)
        elif etype == "CIRCLE" and "r" in ent["raw"]:
            sp = curve_data.splines.new("POLY")
            cx, cy, r = ent["raw"]["x"], ent["raw"]["y"], ent["raw"]["r"]
            segs = 24
            sp.points.add(segs - 1)
            for i in range(segs):
                ang = 2.0 * math.pi * i / segs
                sp.points[i].co = ((cx + r * math.cos(ang)) * INCH, (cy + r * math.sin(ang)) * INCH, z, 1.0)
            sp.use_cyclic_u = True
        elif etype == "ARC" and "r" in ent["raw"]:
            sp = curve_data.splines.new("POLY")
            cx, cy, r = ent["raw"]["x"], ent["raw"]["y"], ent["raw"]["r"]
            a0 = math.radians(ent["raw"].get("a0", 0.0))
            a1 = math.radians(ent["raw"].get("a1", 90.0))
            if a1 < a0:
                a1 += 2.0 * math.pi
            segs = 16
            sp.points.add(segs)
            for i in range(segs + 1):
                ang = a0 + (a1 - a0) * (i / segs)
                sp.points[i].co = ((cx + r * math.cos(ang)) * INCH, (cy + r * math.sin(ang)) * INCH, z, 1.0)
        else:
            continue

        obj = bpy.data.objects.new(f"DXF_{layer}_{idx}", curve_data)
        obj.data.materials.append(mat)
        link_obj(obj, col)


def add_window_assembly(name, x0, y0, x1, y1, z0, z1, mat_frame, mat_glass, col):
    t = 2.0
    if abs(x1 - x0) > abs(y1 - y0):
        # Horizontal wall window (North/South)
        ym = (y0 + y1) * 0.5
        add_box(f"{name}_sill", x0, y0 - 0.5, z0, x1, y1 + 0.5, z0 + t, mat_frame, col)
        add_box(f"{name}_head", x0, y0 - 0.5, z1 - t, x1, y1 + 0.5, z1, mat_frame, col)
        add_box(f"{name}_l", x0, y0 - 0.5, z0, x0 + t, y1 + 0.5, z1, mat_frame, col)
        add_box(f"{name}_r", x1 - t, y0 - 0.5, z0, x1, y1 + 0.5, z1, mat_frame, col)
        add_box(f"{name}_glass", x0 + t, ym - 0.3, z0 + t, x1 - t, ym + 0.3, z1 - t, mat_glass, col)
    else:
        # Vertical wall window (East/West)
        xm = (x0 + x1) * 0.5
        add_box(f"{name}_sill", x0 - 0.5, y0, z0, x1 + 0.5, y1, z0 + t, mat_frame, col)
        add_box(f"{name}_head", x0 - 0.5, y0, z1 - t, x1 + 0.5, y1, z1, mat_frame, col)
        add_box(f"{name}_b", x0 - 0.5, y0, z0, x1 + 0.5, y0 + t, z1, mat_frame, col)
        add_box(f"{name}_t", x0 - 0.5, y1 - t, z0, x1 + 0.5, y1, z1, mat_frame, col)
        add_box(f"{name}_glass", xm - 0.3, y0 + t, z0 + t, xm + 0.3, y1 - t, z1 - t, mat_glass, col)


def add_gable_roof(col, mat_metal, mat_cedar, mat_solar):
    """Build 22-deg pitched standing-seam metal gable roof + exposed cedar gables + 4 rooftop solar panels."""
    # Ridge runs along X (192" length) at y = 72" (center of 144" width)
    eave_z = 96.0
    pitch_rad = math.radians(22.0)
    half_span = 72.0
    overhang_y = 14.0
    overhang_x = 12.0
    ridge_z = eave_z + half_span * math.tan(pitch_rad)

    # Gable end triangles (West x=0..6, East x=186..192)
    for tag, x0, x1 in [("West", 0.0, 6.0), ("East", 186.0, 192.0)]:
        mesh = bpy.data.meshes.new(f"Gable_{tag}")
        bm = bmesh.new()
        v1 = bm.verts.new((x0 * INCH, 0.0, eave_z * INCH))
        v2 = bm.verts.new((x0 * INCH, 144.0 * INCH, eave_z * INCH))
        v3 = bm.verts.new((x0 * INCH, 72.0 * INCH, ridge_z * INCH))
        v4 = bm.verts.new((x1 * INCH, 0.0, eave_z * INCH))
        v5 = bm.verts.new((x1 * INCH, 144.0 * INCH, eave_z * INCH))
        v6 = bm.verts.new((x1 * INCH, 72.0 * INCH, ridge_z * INCH))
        bm.faces.new((v1, v2, v3))
        bm.faces.new((v6, v5, v4))
        bm.faces.new((v1, v4, v5, v2))
        bm.faces.new((v2, v5, v6, v3))
        bm.faces.new((v3, v6, v4, v1))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(f"Gable_{tag}", mesh)
        obj.data.materials.append(mat_cedar)
        link_obj(obj, col)

    # Two pitched roof slabs (South slope faces camera -> holds 4 solar panels!)
    slope_len = (half_span + overhang_y) / math.cos(pitch_rad)
    roof_len_x = 192.0 + 2.0 * overhang_x
    thick = 4.0

    for side, sign in [("South", -1.0), ("North", 1.0)]:
        mid_y = 72.0 + sign * ((half_span + overhang_y) * 0.5 - overhang_y * 0.5)
        # Exact center along slope
        cy_in = 72.0 + sign * (slope_len * 0.5 * math.cos(pitch_rad))
        cz_in = ridge_z - (slope_len * 0.5 * math.sin(pitch_rad)) + 2.2
        obj = add_box(
            f"Roof_{side}",
            -overhang_x,
            -slope_len * 0.5,
            -thick * 0.5,
            192.0 + overhang_x,
            slope_len * 0.5,
            thick * 0.5,
            mat_metal,
            col,
        )
        obj.location = (96.0 * INCH, cy_in * INCH, cz_in * INCH)
        obj.rotation_euler = (-sign * pitch_rad, 0.0, 0.0)

        # Standing seam ribs every 18"
        for rx in range(int(-overhang_x) + 6, int(192 + overhang_x), 18):
            rib = add_box(
                f"Seam_{side}_{rx}",
                -0.6,
                -slope_len * 0.5,
                0.0,
                0.6,
                slope_len * 0.5,
                1.6,
                mat_metal,
                col,
            )
            rib.location = (rx * INCH, cy_in * INCH, (cz_in + 2.2) * INCH)
            rib.rotation_euler = (-sign * pitch_rad, 0.0, 0.0)

    # 4 Monocrystalline Solar Panels on South-facing roof slope
    panel_w = 38.0
    panel_h = 62.0
    cy_p = 72.0 - (slope_len * 0.48 * math.cos(pitch_rad))
    cz_p = ridge_z - (slope_len * 0.48 * math.sin(pitch_rad)) + 5.8
    for idx, px in enumerate([26.0, 72.0, 118.0, 164.0]):
        p = add_box(
            f"SolarPanel_{idx+1}",
            -panel_w * 0.5,
            -panel_h * 0.5,
            -0.9,
            panel_w * 0.5,
            panel_h * 0.5,
            0.9,
            mat_solar,
            col,
        )
        p.location = (px * INCH, cy_p * INCH, cz_p * INCH)
        p.rotation_euler = (pitch_rad, 0.0, 0.0)


def build_scene():
    clear_scene()
    scene = bpy.context.scene

    # Configure Cycles (CPU or Metal GPU) for crisp photorealistic architectural render
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 96
    scene.cycles.use_denoising = True
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        scene.cycles.device = "GPU"
    except Exception:
        scene.cycles.device = "CPU"

    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"

    col_dxf = make_collection("01_DXF_Import_Plan")
    col_arch = make_collection("02_3D_Architecture")
    col_furn = make_collection("03_Interior_Furniture")
    col_env = make_collection("04_Environment_Lighting")

    # Architectural PBR Materials
    mat_dxf_cyan = make_pbr_mat("DXF_Cyan_Line", (0.22, 0.74, 0.97), roughness=0.4, emission=(0.22, 0.74, 0.97), emission_strength=1.5)
    mat_charcoal_cedar = make_pbr_mat("ShouSugiBan_Cedar", (0.075, 0.078, 0.082), roughness=0.72)
    mat_warm_cedar = make_pbr_mat("Warm_Western_Cedar", (0.42, 0.24, 0.12), roughness=0.58)
    mat_birch = make_pbr_mat("Interior_Birch", (0.72, 0.58, 0.42), roughness=0.52)
    mat_concrete = make_pbr_mat("Architectural_Concrete", (0.26, 0.27, 0.28), roughness=0.85)
    mat_metal_roof = make_pbr_mat("StandingSeam_DarkMetal", (0.05, 0.055, 0.062), roughness=0.34, metallic=0.85)
    mat_alu_frame = make_pbr_mat("Anodized_Aluminum", (0.04, 0.045, 0.05), roughness=0.28, metallic=0.9)
    mat_glass = make_pbr_mat("Clear_Window_Glass", (0.85, 0.94, 0.98), roughness=0.05, transmission=0.92)
    mat_solar = make_pbr_mat("Monocrystalline_Solar", (0.02, 0.045, 0.11), roughness=0.14, metallic=0.7)
    mat_walnut = make_pbr_mat("Walnut_Wood", (0.22, 0.12, 0.06), roughness=0.42)
    mat_linen = make_pbr_mat("Warm_Linen", (0.86, 0.83, 0.77), roughness=0.92)
    mat_pillow = make_pbr_mat("Accent_Blanket", (0.22, 0.30, 0.26), roughness=0.88)
    mat_screen = make_pbr_mat("Monitor_Glow", (0.15, 0.55, 0.85), roughness=0.2, emission=(0.22, 0.74, 0.97), emission_strength=3.5)
    mat_lamp_glow = make_pbr_mat("Warm_Lamp_2700K", (1.0, 0.72, 0.32), roughness=0.3, emission=(1.0, 0.68, 0.25), emission_strength=10.0)
    mat_ground = make_pbr_mat("Gravel_Meadow", (0.11, 0.13, 0.09), roughness=0.95)
    mat_foliage = make_pbr_mat("Pine_Foliage", (0.05, 0.10, 0.06), roughness=0.85)

    # 1. Import exact DXF geometry from CADCraft output
    entities = parse_dxf_entities(DXF_PATH)
    import_dxf_plan_curves(entities, col_dxf, mat_dxf_cyan)

    # 2. Foundation slab + Cedar entry deck
    add_box("Concrete_Slab", -4, -4, -8, 196, 148, 0, mat_concrete, col_arch)
    add_box("Interior_Birch_Floor", 6, 6, 0, 186, 138, 1.0, mat_birch, col_arch)
    add_box("Cedar_Entry_Deck", 48, -36, -6, 144, 0, -0.5, mat_warm_cedar, col_arch)
    add_box("Deck_Step", 54, -48, -8, 138, -36, -4.0, mat_warm_cedar, col_arch)

    # 3. 3D Insulated Walls (height 96") with exact DXF cutouts for 4-side windows & 60" double door
    H = 96.0
    # South Wall (y=0..6): window x=18..54 (z=30..74), double door x=66..126 (z=0..82)
    add_box("Wall_S_1", 0, 0, 0, 18, 6, H, mat_charcoal_cedar, col_arch)
    add_box("Wall_S_win_b", 18, 0, 0, 54, 6, 30, mat_charcoal_cedar, col_arch)
    add_box("Wall_S_win_t", 18, 0, 74, 54, 6, H, mat_charcoal_cedar, col_arch)
    add_box("Wall_S_2", 54, 0, 0, 66, 6, H, mat_charcoal_cedar, col_arch)
    add_box("Wall_S_door_t", 66, 0, 82, 126, 6, H, mat_charcoal_cedar, col_arch)
    add_box("Wall_S_3", 126, 0, 0, 192, 6, H, mat_charcoal_cedar, col_arch)

    # North Wall (y=138..144): window x=78..114 (z=30..74)
    add_box("Wall_N_1", 0, 138, 0, 78, 144, H, mat_charcoal_cedar, col_arch)
    add_box("Wall_N_win_b", 78, 138, 0, 114, 144, 30, mat_charcoal_cedar, col_arch)
    add_box("Wall_N_win_t", 78, 138, 74, 114, 144, H, mat_charcoal_cedar, col_arch)
    add_box("Wall_N_2", 114, 138, 0, 192, 144, H, mat_charcoal_cedar, col_arch)

    # West Wall (x=0..6): window y=54..90 (z=30..74)
    add_box("Wall_W_1", 0, 6, 0, 6, 54, H, mat_charcoal_cedar, col_arch)
    add_box("Wall_W_win_b", 0, 54, 0, 6, 90, 30, mat_charcoal_cedar, col_arch)
    add_box("Wall_W_win_t", 0, 54, 74, 6, 90, H, mat_charcoal_cedar, col_arch)
    add_box("Wall_W_2", 0, 90, 0, 6, 138, H, mat_charcoal_cedar, col_arch)

    # East Wall (x=186..192): window y=54..90 (z=30..74)
    add_box("Wall_E_1", 186, 6, 0, 192, 54, H, mat_charcoal_cedar, col_arch)
    add_box("Wall_E_win_b", 186, 54, 0, 192, 90, 30, mat_charcoal_cedar, col_arch)
    add_box("Wall_E_win_t", 186, 54, 74, 192, 90, H, mat_charcoal_cedar, col_arch)
    add_box("Wall_E_2", 186, 90, 0, 192, 138, H, mat_charcoal_cedar, col_arch)

    # Warm Cedar interior soffit trim & exterior corner battens for crisp architectural depth
    add_box("South_Porch_Soffit", 62, -2, 82, 130, 6, 85, mat_warm_cedar, col_arch)
    for bx in range(4, 192, 10):
        if not (18 <= bx <= 54 or 66 <= bx <= 126):
            add_box(f"Batten_S_{bx}", bx, -0.7, 0, bx + 1.2, 0.0, H, mat_charcoal_cedar, col_arch)
    for by in range(10, 140, 10):
        if not (54 <= by <= 90):
            add_box(f"Batten_E_{by}", 192.0, by, 0, 192.7, by + 1.2, H, mat_charcoal_cedar, col_arch)

    # 4-Side Double-Pane Windows
    add_window_assembly("Win_S", 18, 0, 54, 6, 30, 74, mat_alu_frame, mat_glass, col_arch)
    add_window_assembly("Win_N", 78, 138, 114, 144, 30, 74, mat_alu_frame, mat_glass, col_arch)
    add_window_assembly("Win_W", 0, 54, 6, 90, 30, 74, mat_alu_frame, mat_glass, col_arch)
    add_window_assembly("Win_E", 186, 54, 192, 90, 30, 74, mat_alu_frame, mat_glass, col_arch)

    # 60" Glazed French Double Doors (slightly ajar inward so the warm interior glows out!)
    add_box("DoorFrame_L", 66, 0, 0, 68, 6, 82, mat_alu_frame, col_arch)
    add_box("DoorFrame_R", 124, 0, 0, 126, 6, 82, mat_alu_frame, col_arch)
    add_box("DoorFrame_T", 66, 0, 80, 126, 6, 82, mat_alu_frame, col_arch)
    # Left leaf swung open 38 deg inward
    dl = add_box("DoorLeaf_L", 0, -1, 0, 28, 1, 80, mat_warm_cedar, col_arch)
    dl.location = (68 * INCH, 4 * INCH, 40 * INCH)
    dl.rotation_euler = (0.0, 0.0, math.radians(38.0))
    # Right leaf closed with glass pane
    add_box("DoorLeaf_R_frame_b", 96, 2, 0, 124, 4, 14, mat_warm_cedar, col_arch)
    add_box("DoorLeaf_R_frame_t", 96, 2, 74, 124, 4, 80, mat_warm_cedar, col_arch)
    add_box("DoorLeaf_R_frame_l", 96, 2, 0, 100, 4, 80, mat_warm_cedar, col_arch)
    add_box("DoorLeaf_R_frame_r", 120, 2, 0, 124, 4, 80, mat_warm_cedar, col_arch)
    add_box("DoorLeaf_R_glass", 100, 2.7, 14, 120, 3.3, 74, mat_glass, col_arch)

    # 4. Standing-Seam Metal Gable Roof + 4 Solar Panels
    add_gable_roof(col_arch, mat_metal_roof, mat_warm_cedar, mat_solar)

    # 5. Interior Furniture matching exact DXF A-FURN + E-SOLAR coordinates
    # Full Bed (12,56 -> 66,131)
    add_box("Bed_Frame", 12, 56, 1, 66, 131, 13, mat_walnut, col_furn)
    add_box("Bed_Mattress", 14, 58, 13, 64, 129, 22, mat_linen, col_furn)
    add_box("Bed_Blanket", 13.5, 57.5, 19, 64.5, 102, 23, mat_pillow, col_furn)
    add_box("Bed_Pillow", 18, 114, 22, 60, 127, 27, mat_linen, col_furn)
    # Nightstand (12,32 -> 30,50) + glowing warm bedside lamp
    add_box("Nightstand", 12, 32, 1, 30, 50, 21, mat_walnut, col_furn)
    add_cylinder("Lamp_Base", 21, 41, 21, 28, 3.2, mat_alu_frame, col_furn)
    add_cylinder("Lamp_Shade", 21, 41, 28, 36, 5.5, mat_lamp_glow, col_furn)

    # Studio Desk (120,104 -> 180,132) + Monitor + Chair + Shelving
    add_box("Studio_Desk_Top", 120, 104, 28, 180, 132, 30, mat_walnut, col_furn)
    add_box("Desk_Leg_L", 122, 106, 1, 125, 130, 28, mat_alu_frame, col_furn)
    add_box("Desk_Leg_R", 175, 106, 1, 178, 130, 28, mat_alu_frame, col_furn)
    add_box("Ultrawide_Monitor", 134, 123, 36, 166, 125, 51, mat_screen, col_furn)
    add_box("Monitor_Stand", 148, 124, 30, 152, 127, 36, mat_alu_frame, col_furn)
    # Chair (150,86, r=12)
    add_cylinder("Chair_Seat", 150, 86, 16, 19, 10, mat_charcoal_cedar, col_furn)
    add_cylinder("Chair_Post", 150, 86, 1, 16, 1.5, mat_alu_frame, col_furn)
    # Shelving (168,36 -> 186,84)
    add_box("Shelf_Unit", 168, 36, 1, 186, 84, 72, mat_birch, col_furn)
    # Solar Inverter Box (172,12 -> 184,24)
    add_box("Solar_Inverter_Box", 172, 12, 42, 184, 24, 62, mat_alu_frame, col_furn)

    # 6. Ground, Pine Trees, Golden-Hour Sky & Warm Interior Practical Lights
    add_box("Ground_Plane", -1200, -1200, -12, 1400, 1400, -8, mat_ground, col_env)
    for idx, (tx, ty, th) in enumerate([(-140, 260, 280), (40, 340, 320), (290, 240, 300), (360, 80, 260), (-200, 60, 250)]):
        add_cylinder(f"Trunk_{idx}", tx, ty, -8, th * 0.25, 7, mat_walnut, col_env, segs=10)
        # Stylized pine cone canopy
        mesh = bpy.data.meshes.new(f"Pine_{idx}")
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=55 * INCH, radius2=2 * INCH, depth=th * 0.8 * INCH)
        bm.to_mesh(mesh)
        bm.free()
        pine = bpy.data.objects.new(f"Pine_{idx}", mesh)
        pine.location = (tx * INCH, ty * INCH, (th * 0.58) * INCH)
        pine.data.materials.append(mat_foliage)
        link_obj(pine, col_env)

    # World golden-hour Nishita sky
    world = bpy.data.worlds.new("GoldenHourWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_elevation = math.radians(11.0)
    sky.sun_rotation = math.radians(225.0)
    sky.air_density = 1.6
    bg.inputs["Strength"].default_value = 0.65
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Warm interior practical lights (so the shed glows like a Dwell magazine twilight hero!)
    for lname, lx, ly, lz, energy, color in [
        ("Interior_Bed_Lamp", 24, 44, 44, 180.0, (1.0, 0.72, 0.36)),
        ("Interior_Studio_Key", 145, 96, 80, 280.0, (1.0, 0.82, 0.58)),
        ("Porch_Warm_Sconce", 96, -8, 80, 120.0, (1.0, 0.74, 0.40)),
    ]:
        ldata = bpy.data.lights.new(name=lname, type="POINT")
        ldata.energy = energy
        ldata.color = color
        ldata.shadow_soft_size = 0.35
        lobj = bpy.data.objects.new(name=lname, object_data=ldata)
        lobj.location = (lx * INCH, ly * INCH, lz * INCH)
        link_obj(lobj, col_env)

    # Architectural 3/4 Hero Camera (35mm lens, subtle low-horizon architectural angle)
    cam_data = bpy.data.cameras.new("Hero_Camera")
    cam_data.lens = 34.0
    cam_obj = bpy.data.objects.new("Hero_Camera", cam_data)
    cam_obj.location = (335 * INCH, -210 * INCH, 74 * INCH)
    target = Vector((92 * INCH, 66 * INCH, 54 * INCH))
    direction = target - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    link_obj(cam_obj, col_env)
    scene.camera = cam_obj

    # Save native .blend file + render 1920x1080 PNG
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_OUT))
    scene.render.filepath = str(RENDER_OUT)
    bpy.ops.render.render(write_still=True)
    print(f"SAVED BLEND: {BLEND_OUT}")
    print(f"RENDERED PNG: {RENDER_OUT}")


if __name__ == "__main__":
    build_scene()
