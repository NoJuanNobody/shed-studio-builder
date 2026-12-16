#!/usr/bin/env python3
"""Render a smooth 6-second (144 frames @ 24fps) 1280x720 architectural flythrough MP4
of outputs/shed_studio_12x16.blend using Blender 5.2 EEVEE GPU + ffmpeg.
Camera glides in a sweeping golden-hour arc around the 12x16 shed and pushes in toward
the open French double doors to reveal the glowing mini studio & sleeping interior.
"""
import math
import subprocess
from pathlib import Path
import bpy
from mathutils import Vector

INCH = 0.0254
ROOT = Path("/Users/alejandrolondono/dev/shed-studio-builder")
BLEND_IN = ROOT / "outputs" / "shed_studio_12x16.blend"
FRAMES_DIR = ROOT / "outputs" / "flythrough_frames"
MP4_OUT = ROOT / "outputs" / "shed_studio_12x16_flythrough.mp4"


def render_flythrough():
    bpy.ops.wm.open_mainfile(filepath=str(BLEND_IN))
    scene = bpy.context.scene
    FRAMES_DIR.mkdir(parents=True, exist_ok=True)

    # Use fast GPU EEVEE Next for crisp 24fps architectural flythrough
    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scene.render.engine = engine
            break
        except Exception:
            continue

    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    cam = scene.camera
    cam.data.lens = 32.0

    total_frames = 144  # 6 seconds @ 24fps
    center = Vector((96 * INCH, 72 * INCH, 54 * INCH))

    for f in range(total_frames):
        t = f / (total_frames - 1)
        # Smooth ease-in-out S-curve
        ease = t * t * (3.0 - 2.0 * t)
        # Sweep from West-South (-145 deg) across South-East (-30 deg) while pushing in gently
        ang = math.radians(-140.0 + 112.0 * ease)
        radius = (340.0 - 115.0 * ease) * INCH
        height = (86.0 - 24.0 * ease) * INCH

        cam.location = Vector((
            center.x + radius * math.cos(ang),
            center.y + radius * math.sin(ang),
            height,
        ))
        # Shift look target smoothly toward the open French doors & studio interior
        look_target = Vector((
            (96.0 + 8.0 * ease) * INCH,
            (72.0 - 10.0 * ease) * INCH,
            (54.0 - 6.0 * ease) * INCH,
        ))
        cam.rotation_euler = (look_target - cam.location).to_track_quat("-Z", "Y").to_euler()

        scene.render.filepath = str(FRAMES_DIR / f"frame_{f:04d}.png")
        bpy.ops.render.render(write_still=True)

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-framerate",
            "24",
            "-i",
            str(FRAMES_DIR / "frame_%04d.png"),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "18",
            "-movflags",
            "+faststart",
            str(MP4_OUT),
        ],
        check=True,
    )
    print(f"FLYTHROUGH SAVED: {MP4_OUT}")


if __name__ == "__main__":
    render_flythrough()
