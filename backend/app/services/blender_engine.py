"""Blender 3D scene engine.

Renders real, editable 3D scenes with Blender in background mode:

    blender --background --factory-startup --python <script> -- <config.json>

The generated script builds a small studio set procedurally (character, set,
props), animates the character and the camera with keyframes, lights it with a
three-point rig, and renders straight to H.264 MP4 with EEVEE (Cycles CPU as a
fallback when EEVEE cannot create a GPU context).

Nothing here simulates progress. A job only advances when Blender produced a
file that FFprobe can read. When Blender is not installed the engine reports it
and the renderer keeps using the FFmpeg Ken Burns clips.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from ..core.config import PROJECTS_DIR, TEMP_DIR, project_dir
from ..core.db import execute, log_activity, query_all, query_one, utcnow
from ..core.logging import get_logger
from ..video_engine import ffmpeg_utils

log = get_logger(__name__)

CHARACTERS = ("academic", "space", "historical", "scientific", "generic")
ENVIRONMENTS = ("academic", "space", "historical", "scientific", "generic")
CAMERA_MOVES = ("orbit", "push_in", "pull_out", "pan_left", "pan_right", "static")

_WINDOWS_HINTS = (
    r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 4.4\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 4.3\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 4.1\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 4.0\blender.exe",
    r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe",
    r"D:\Blender\blender.exe",
    r"D:\Program Files\Blender Foundation\Blender\blender.exe",
)

_LOCK = threading.Lock()
_RUNNING: set[int] = set()


# --------------------------------------------------------------------------
# Discovery
# --------------------------------------------------------------------------
def find_blender() -> str | None:
    explicit = os.getenv("BLENDER_PATH") or os.getenv("DOCUFLOW_BLENDER_PATH")
    if explicit and Path(explicit).exists():
        return str(Path(explicit))
    found = shutil.which("blender")
    if found:
        return found
    if os.name == "nt":
        # Newest version folder first; also scan the install root once.
        root = Path(r"C:\Program Files\Blender Foundation")
        if root.exists():
            for candidate in sorted(root.glob("Blender */blender.exe"), reverse=True):
                return str(candidate)
        for hint in _WINDOWS_HINTS:
            if Path(hint).exists():
                return hint
    return None


def status() -> dict[str, Any]:
    """Honest capability report. Never claims Blender is ready without proof."""
    binary = find_blender()
    if not binary:
        return {
            "installed": False,
            "path": None,
            "version": None,
            "engine": None,
            "error": "Blender was not found. Install Blender 3.6+ and either add it to PATH "
                     "or set BLENDER_PATH in .env.",
        }
    try:
        result = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=25)
        first = (result.stdout or result.stderr or "").strip().splitlines()
        version = first[0].strip() if first else "unknown"
        return {
            "installed": True,
            "path": binary,
            "version": version,
            "engine": "EEVEE (Cycles CPU fallback)",
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001 - report, never raise from a status call
        return {
            "installed": True,
            "path": binary,
            "version": None,
            "engine": None,
            "error": f"Blender was found but could not be started: {exc}",
        }


# --------------------------------------------------------------------------
# Scene plan
# --------------------------------------------------------------------------
def _infer_character(project: dict[str, Any], scene: dict[str, Any]) -> str:
    text = " ".join(
        str(project.get(key) or "") for key in ("topic", "category", "title")
    ).lower()
    text += " " + str(scene.get("title") or "").lower()
    text += " " + str(scene.get("visual_prompt") or "").lower()
    if any(k in text for k in ("space", "planet", "galaxy", "star", "cosmos", "astronomy")):
        return "space"
    if any(k in text for k in ("war", "battle", "empire", "army", "revolution", "historical")):
        return "historical"
    if any(k in text for k in ("science", "lab", "research", "experiment", "physics", "chemistry")):
        return "scientific"
    if any(k in text for k in ("university", "school", "lecture", "scholar", "education", "academic")):
        return "academic"
    return "generic"


def _infer_environment(project: dict[str, Any], scene: dict[str, Any]) -> str:
    return _infer_character(project, scene)


def scene_config(project: dict[str, Any], scene: dict[str, Any], size: tuple[int, int],
                 fps: int, duration: float, out_base: Path,
                 options: dict[str, Any] | None = None) -> dict[str, Any]:
    options = options or {}
    character = str(options.get("character") or _infer_character(project, scene))
    if character not in CHARACTERS:
        character = "generic"
    environment = str(options.get("environment") or _infer_environment(project, scene))
    if environment not in ENVIRONMENTS:
        environment = "generic"
    camera = str(options.get("camera") or "orbit")
    if camera not in CAMERA_MOVES:
        camera = "orbit"
    try:
        samples = int(options.get("samples") or 24)
    except (TypeError, ValueError):
        samples = 24
    try:
        percentage = int(options.get("resolution_percentage") or 100)
    except (TypeError, ValueError):
        percentage = 100
    return {
        "scene_id": int(scene["id"]),
        "scene_no": int(scene["scene_no"]),
        "title": str(scene.get("title") or f"Scene {scene['scene_no']}"),
        "width": int(size[0]),
        "height": int(size[1]),
        "fps": int(fps),
        "duration": round(float(duration), 3),
        "out_base": str(out_base),
        "character": character,
        "environment": environment,
        "camera": camera,
        "samples": max(8, min(64, samples)),
        "resolution_percentage": max(50, min(100, percentage)),
        "seed": int(scene["id"]) * 7919 + int(os.getenv("DOCUFLOW_BLENDER_SEED", "17")),
    }


# --------------------------------------------------------------------------
# Script generation
# --------------------------------------------------------------------------
SCRIPT_TEMPLATE = r'''# Generated by DocuFlow AI - do not edit by hand.
import bpy, json, math, os, random, sys

CONFIG_PATH = sys.argv[-1]
with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
    CFG = json.load(handle)

W = int(CFG["width"]); H = int(CFG["height"])
FPS = int(CFG["fps"]); DURATION = float(CFG["duration"])
FRAMES = max(2, int(round(DURATION * FPS)))
OUT_BASE = CFG["out_base"]
seed = int(CFG["seed"])
random.seed(seed)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

def pick_engine():
    candidates = ["BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"]
    for name in candidates:
        try:
            scene.render.engine = name
            return name
        except Exception:
            continue
    return scene.render.engine

engine = pick_engine()
if engine == "CYCLES":
    scene.cycles.samples = int(CFG["samples"])
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 4
    scene.cycles.device = "CPU"
else:
    try:
        scene.eevee.taa_render_samples = int(CFG["samples"])
    except Exception:
        pass

scene.render.resolution_x = W
scene.render.resolution_y = H
scene.render.resolution_percentage = int(CFG["resolution_percentage"])
scene.render.fps = FPS
scene.frame_start = 1
scene.frame_end = FRAMES
scene.render.image_settings.file_format = "FFMPEG"
scene.render.ffmpeg.format = "MPEG4"
scene.render.ffmpeg.codec = "H264"
try:
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.ffmpeg.ffmpeg_preset = "REALTIME"
except Exception:
    pass
scene.render.filepath = OUT_BASE
scene.render.use_file_extension = True
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except Exception:
    pass

# ---------------- materials ----------------
def material(name, color, roughness=0.6, metallic=0.0, emission=None, strength=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    bsdf = nodes.get("Principled BSDF")
    if bsdf is None:
        for node in nodes:
            if node.type == "BSDF_PRINCIPLED":
                bsdf = node
                break
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (color[0], color[1], color[2], 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if emission:
            try:
                bsdf.inputs["Emission Color"].default_value = (emission[0], emission[1], emission[2], 1.0)
                bsdf.inputs["Emission Strength"].default_value = strength
            except Exception:
                pass
    return mat

M_SKIN   = material("skin", (0.52, 0.39, 0.31), 0.75)
M_CLOTH  = material("cloth", (0.10, 0.13, 0.20), 0.85)
M_ACCENT = material("accent", (0.72, 0.47, 0.16), 0.45, 0.25)
M_STONE  = material("stone", (0.19, 0.19, 0.21), 0.9)
M_GROUND = material("ground", (0.07, 0.075, 0.09), 0.95)
M_GLOW   = material("glow", (0.05, 0.08, 0.14), 0.4, 0.0, (0.25, 0.55, 0.95), 4.0)

def add_material(obj, mat):
    obj.data.materials.append(mat)

def link(obj):
    if obj.name not in bpy.context.scene.collection.objects:
        try:
            bpy.context.scene.collection.objects.link(obj)
        except Exception:
            pass

def cyl(name, radius, depth, loc, rot=(0, 0, 0), vertices=24, mat=None):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    if mat:
        add_material(obj, mat)
    return obj

def sphere(name, radius, loc, segments=24, rings=16, mat=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=radius, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    if mat:
        add_material(obj, mat)
    return obj

def cube(name, size, loc, rot=(0, 0, 0), mat=None):
    bpy.ops.mesh.primitive_cube_add(size=size, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    if mat:
        add_material(obj, mat)
    return obj

def plane(name, size, loc, mat=None):
    bpy.ops.mesh.primitive_plane_add(size=size, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    if mat:
        add_material(obj, mat)
    return obj

# ---------------- set ----------------
environment = CFG["environment"]
solid_environment = environment in ("academic", "historical", "scientific", "generic")

if solid_environment:
    ground = plane("ground", 60, (0, 0, 0), M_GROUND)

if environment == "academic":
    for side in (-1, 1):
        for index in range(3):
            cyl("column_%d_%d" % (side, index), 0.55, 6.0,
                (side * (3.4 + index * 1.1), 5.5 - index * 0.4, 3.0), mat=M_STONE, vertices=20)
            cube("capital_%d_%d" % (side, index), 1.5, (side * (3.4 + index * 1.1), 5.5 - index * 0.4, 6.1), mat=M_STONE)
    for step in range(3):
        cube("step_%d" % step, 1.0, (0, -1.6 - step * 0.9, 0.05 + step * 0.09), mat=M_STONE)
    cube("back_wall", 0.4, (0, 7.6, 3.2), mat=M_STONE)
    back_wall_scale = (4.0, 1.0, 6.0)
    bpy.data.objects["back_wall"].scale = back_wall_scale

elif environment == "space":
    planet = sphere("planet", 6.0, (0, 2.2, -5.5), segments=48, rings=32, mat=material("planet", (0.16, 0.28, 0.46), 0.8))
    for index in range(140):
        star = sphere("star_%03d" % index, random.uniform(0.02, 0.07),
                      (random.uniform(-40, 40), random.uniform(-10, 40), random.uniform(-10, 30)),
                      segments=8, rings=6, mat=M_GLOW)
    bpy.context.scene.world = bpy.data.worlds.new("space_world")
    bpy.context.scene.world.use_nodes = True
    bg = bpy.context.scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.004, 0.006, 0.014, 1.0)
        bg.inputs[1].default_value = 1.0

elif environment == "historical":
    random.seed(seed)
    for index in range(9):
        x = random.uniform(-7, 7)
        y = random.uniform(-2, 6)
        height = random.uniform(0.6, 2.4)
        block = cube("ruin_%02d" % index, 1.0, (x, y, height / 2.0), mat=M_STONE)
        block.scale = (random.uniform(0.7, 1.8), random.uniform(0.5, 1.2), height)
    for index in range(4):
        cyl("spear_%d" % index, 0.05, 3.4, (-4.5 + index * 3.0, 4.2, 1.7), rot=(0.12, 0, 0), vertices=8, mat=M_ACCENT)

elif environment == "scientific":
    cube("bench", 1.0, (0, 1.8, 0.6), mat=M_STONE)
    bpy.data.objects["bench"].scale = (4.6, 1.4, 0.28)
    for index in range(5):
        cyl("flask_%d" % index, 0.18, 0.55, (-2.0 + index * 1.0, 1.6, 1.02), vertices=16, mat=M_GLOW)
    cube("screen", 1.0, (2.9, 2.4, 1.5), mat=M_GLOW)
    bpy.data.objects["screen"].scale = (0.1, 1.1, 0.7)

else:
    cube("slab", 1.0, (0, 2.4, 0.3), mat=M_STONE)
    bpy.data.objects["slab"].scale = (3.2, 1.6, 0.12)

# ---------------- character ----------------
character = CFG["character"]
body_color = {"academic": (0.09, 0.11, 0.17), "space": (0.72, 0.74, 0.78),
              "historical": (0.42, 0.20, 0.14), "scientific": (0.16, 0.18, 0.22),
              "generic": (0.20, 0.22, 0.26)}[character]
M_BODY = material("body", body_color, 0.7)

root = bpy.data.objects.new("character_root", None)
link(root)
root.location = (0, 0, 0)

torso = cyl("torso", 0.42, 1.15, (0, 0, 1.55), vertices=20, mat=M_BODY)
torso.parent = root
head = sphere("head", 0.30, (0, 0, 2.38), mat=M_SKIN)
head.parent = root

for side in (-1, 1):
    arm = cyl("arm_%d" % side, 0.11, 0.95, (side * 0.52, 0, 1.55), rot=(0, side * 0.18, 0), vertices=12, mat=M_BODY)
    arm.parent = root
    leg = cyl("leg_%d" % side, 0.14, 1.0, (side * 0.20, 0, 0.52), vertices=12, mat=M_BODY)
    leg.parent = root

if character == "academic":
    cube("book", 1.0, (0.55, -0.32, 1.30), rot=(0.2, 0.15, 0.0), mat=M_ACCENT)
    bpy.data.objects["book"].scale = (0.20, 0.03, 0.15)
    bpy.data.objects["book"].parent = root
elif character == "space":
    visor = sphere("visor", 0.31, (0, -0.16, 2.40), mat=material("visor", (0.05, 0.16, 0.32), 0.15, 0.6, (0.10, 0.45, 0.9), 2.0))
    visor.parent = root
    for index in range(2):
        tank = cyl("tank_%d" % index, 0.13, 0.75, ((index - 0.5) * 0.34, 0.30, 1.85), vertices=12, mat=M_ACCENT)
        tank.parent = root
elif character == "historical":
    cube("cloak", 1.0, (0, 0.08, 1.45), mat=material("cloak", (0.55, 0.22, 0.15), 0.9))
    bpy.data.objects["cloak"].scale = (0.48, 0.30, 0.62)
    bpy.data.objects["cloak"].parent = root
elif character == "scientific":
    cube("coat", 1.0, (0, 0, 1.45), mat=material("coat", (0.82, 0.83, 0.85), 0.8))
    bpy.data.objects["coat"].scale = (0.46, 0.30, 0.60)
    bpy.data.objects["coat"].parent = root
else:
    cube("bag", 1.0, (0.42, 0.28, 1.25), mat=M_ACCENT)
    bpy.data.objects["bag"].scale = (0.24, 0.10, 0.22)
    bpy.data.objects["bag"].parent = root

# gesture + breathing (three keys, linear interpolation is enough)
arm_left = bpy.data.objects["arm_-1"]
arm_right = bpy.data.objects["arm_1"]
for frame, swing in ((1, 0.0), (FRAMES // 2, 0.42), (FRAMES, 0.0)):
    arm_right.rotation_euler = (0.0, -swing, 0.0)
    arm_right.keyframe_insert(data_path="rotation_euler", frame=frame)
    arm_left.rotation_euler = (0.0, swing * 0.45, 0.0)
    arm_left.keyframe_insert(data_path="rotation_euler", frame=frame)
for frame, yaw in ((1, 0.0), (FRAMES // 3, 0.16), (2 * FRAMES // 3, -0.14), (FRAMES, 0.0)):
    head.rotation_euler = (0.0, 0.0, yaw)
    head.keyframe_insert(data_path="rotation_euler", frame=frame)
for frame, lift in ((1, 0.0), (FRAMES // 2, 0.035), (FRAMES, 0.0)):
    root.location = (0.0, 0.0, lift)
    root.keyframe_insert(data_path="location", frame=frame)

# ---------------- camera ----------------
target = bpy.data.objects.new("camera_target", None)
link(target)
target.location = (0, 0, 1.7)

bpy.ops.object.camera_add(location=(0, -9.5, 3.4))
cam = bpy.context.active_object
cam.name = "docu_camera"
cam.data.lens = 40
constraint = cam.constraints.new(type="TRACK_TO")
constraint.target = target
constraint.track_axis = "TRACK_NEGATIVE_Z"
constraint.up_axis = "UP_Y"

camera_move = CFG["camera"]
if camera_move == "orbit":
    for frame, x in ((1, -4.2), (FRAMES, 4.2)):
        cam.location = (x, -9.0, 3.5)
        cam.keyframe_insert(data_path="location", frame=frame)
elif camera_move == "push_in":
    for frame, y in ((1, -13.0), (FRAMES, -7.8)):
        cam.location = (0.6, y, 3.2)
        cam.keyframe_insert(data_path="location", frame=frame)
elif camera_move == "pull_out":
    for frame, y in ((1, -7.5), (FRAMES, -13.0)):
        cam.location = (0.0, y, 3.4)
        cam.keyframe_insert(data_path="location", frame=frame)
elif camera_move in ("pan_left", "pan_right"):
    sign = -1 if camera_move == "pan_left" else 1
    for frame, y in ((1, -9.0), (FRAMES, -9.0)):
        cam.location = (sign * 3.0 * (frame / FRAMES - 0.5) * 2.0, y, 3.3)
        cam.keyframe_insert(data_path="location", frame=frame)

# ---------------- lighting: key / fill / rim ----------------
def area_light(name, loc, energy, size, color=(1.0, 0.96, 0.9)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    light = bpy.context.active_object
    light.name = name
    light.data.energy = energy
    light.data.size = size
    light.data.color = color
    aim = light.constraints.new(type="TRACK_TO")
    aim.target = target
    aim.track_axis = "TRACK_NEGATIVE_Z"
    aim.up_axis = "UP_Y"
    return light

area_light("key_light", (3.6, -4.6, 5.4), 900, 4.0, (1.0, 0.95, 0.86))
area_light("fill_light", (-4.4, -3.0, 2.6), 220, 5.0, (0.72, 0.82, 1.0))
area_light("rim_light", (0.4, 4.6, 4.6), 700, 3.0, (0.85, 0.9, 1.0))

world = bpy.context.scene.world or bpy.data.worlds.new("docu_world")
bpy.context.scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg and environment != "space":
    bg.inputs[0].default_value = (0.015, 0.018, 0.026, 1.0)
    bg.inputs[1].default_value = 1.0

# ---------------- render ----------------
print("DOCUFLOW_ENGINE:%s" % engine)
bpy.ops.render.render(animation=True)

candidate = OUT_BASE if OUT_BASE.lower().endswith(".mp4") else OUT_BASE + ".mp4"
if not os.path.exists(candidate):
    folder = os.path.dirname(OUT_BASE) or "."
    matches = [f for f in os.listdir(folder) if f.lower().endswith(".mp4")]
    if matches:
        candidate = os.path.join(folder, max(matches, key=lambda f: os.path.getmtime(os.path.join(folder, f))))

print("RENDER_OK:%s" % candidate)
'''


def build_script() -> str:
    return SCRIPT_TEMPLATE


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------
def _run_blender(binary: str, script: Path, config: Path, timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(
        [binary, "--background", "--factory-startup", "--python", str(script), "--", str(config)],
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=str(config.parent),
    )


def _parse_output(stdout: str) -> tuple[str | None, str | None]:
    engine = None
    output = None
    for line in (stdout or "").splitlines():
        if line.startswith("DOCUFLOW_ENGINE:"):
            engine = line.split(":", 1)[1].strip()
        elif line.startswith("RENDER_OK:"):
            output = line.split(":", 1)[1].strip()
    return engine, output


def render_scene(project: dict[str, Any], scene: dict[str, Any], size: tuple[int, int],
                 fps: int, duration: float, options: dict[str, Any] | None = None,
                 output_dir: Path | None = None) -> dict[str, Any]:
    """Render one scene with Blender. Returns a result dict, never raises.

    ``{"ok": bool, "path": str|None, "engine": str|None, "seconds": float,
       "error": str|None, "attempts": int}``
    """
    started = time.time()
    report = status()
    if not report["installed"]:
        return {"ok": False, "path": None, "engine": None, "seconds": 0.0,
                "error": report["error"], "attempts": 0}

    project_id = int(project["id"])
    scene_no = int(scene["scene_no"])
    directory = Path(output_dir) if output_dir else (project_dir(project_id) / "video" / "blender")
    directory.mkdir(parents=True, exist_ok=True)
    stem = f"blender_scene_{scene_no:03d}_{uuid.uuid4().hex[:8]}"
    out_base = directory / stem
    config = scene_config(project, scene, size, fps, duration, out_base, options)

    work = TEMP_DIR / "blender"
    work.mkdir(parents=True, exist_ok=True)
    config_path = work / f"{stem}.json"
    config_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    script_path = work / "docuflow_scene.py"
    script_path.write_text(build_script(), encoding="utf-8")

    timeout = max(240, int(duration * 45))
    attempts = 2
    last_error: str | None = None

    for attempt in range(1, attempts + 1):
        try:
            result = _run_blender(report["path"], script_path, config_path,
                                  timeout=timeout if attempt == 1 else timeout * 2)
        except subprocess.TimeoutExpired:
            last_error = f"Blender timed out after {timeout}s"
            log.warning("Blender timeout for scene %s (attempt %s)", scene_no, attempt)
            continue
        except Exception as exc:  # noqa: BLE001
            last_error = f"Blender could not be started: {exc}"
            log.warning("Blender start failed: %s", exc)
            break

        engine, output = _parse_output(result.stdout)
        if output and Path(output).exists() and Path(output).stat().st_size > 10_000:
            try:
                actual = ffmpeg_utils.probe_duration(Path(output))
            except Exception:  # noqa: BLE001
                actual = 0.0
            if actual > 0.4:
                elapsed = round(time.time() - started, 1)
                log.info("Blender rendered scene %s in %.1fs (%s)", scene_no, elapsed, engine)
                return {"ok": True, "path": output, "engine": engine or "unknown",
                        "seconds": elapsed, "error": None, "attempts": attempt,
                        "duration": round(actual, 3)}

        tail = (result.stderr or result.stdout or "")[-400:].strip()
        last_error = f"Blender exited with code {result.returncode}: {tail or 'no output'}"
        log.warning("Blender attempt %s failed for scene %s: %s", attempt, scene_no, last_error)

    return {"ok": False, "path": None, "engine": None,
            "seconds": round(time.time() - started, 1), "error": last_error,
            "attempts": attempts}


# --------------------------------------------------------------------------
# Jobs (real progress, database-backed)
# --------------------------------------------------------------------------
def _update(job_id: int, **fields: Any) -> None:
    if not fields:
        return
    fields["updated_at"] = utcnow()
    assignments = ", ".join(f"{key} = ?" for key in fields)
    execute(f"UPDATE animation_jobs SET {assignments} WHERE id = ?", (*fields.values(), job_id))


def get_job(job_id: int) -> dict[str, Any] | None:
    row = query_one("SELECT * FROM animation_jobs WHERE id = ?", (job_id,))
    if row:
        try:
            row["result"] = json.loads(row.get("result_json") or "{}")
        except json.JSONDecodeError:
            row["result"] = {}
        row["is_active"] = row.get("status") in ("queued", "running")
    return row


def jobs_for_project(project_id: int, limit: int = 20) -> list[dict[str, Any]]:
    rows = query_all(
        "SELECT * FROM animation_jobs WHERE project_id = ? ORDER BY id DESC LIMIT ?",
        (project_id, limit),
    )
    for row in rows:
        try:
            row["result"] = json.loads(row.get("result_json") or "{}")
        except json.JSONDecodeError:
            row["result"] = {}
    return rows


def _scene_row(scene_id: int) -> dict[str, Any] | None:
    return query_one("SELECT * FROM scenes WHERE id = ?", (scene_id,))


def _save_clip(scene_id: int, path: Path, engine: str, options: dict[str, Any]) -> None:
    execute(
        "UPDATE scenes SET render_engine = 'blender', blender_clip_path = ?,"
        " blender_options = ?, updated_at = ? WHERE id = ?",
        (str(path), json.dumps(options, ensure_ascii=False), utcnow(), scene_id),
    )


def _render_scene_job(job_id: int, project: dict[str, Any], scene: dict[str, Any],
                      size: tuple[int, int], fps: int, duration: float,
                      options: dict[str, Any]) -> None:
    project_id = int(project["id"])
    scene_no = int(scene["scene_no"])
    try:
        _update(job_id, status="running", progress=8,
                message=f"Preparing scene {scene_no} geometry")
        result = render_scene(project, scene, size, fps, duration, options)
        if not result["ok"]:
            _update(job_id, status="failed", stage="failed", progress=0,
                    message="Blender render failed", error=str(result["error"])[:1500],
                    result_json=json.dumps(result, ensure_ascii=False))
            log_activity(f"Blender scene {scene_no} failed: {str(result['error'])[:140]}",
                         "error", project_id)
            return
        _save_clip(int(scene["id"]), Path(result["path"]), result.get("engine") or "blender", options)
        _update(job_id, status="completed", stage="done", progress=100,
                message=f"Scene {scene_no} rendered with Blender",
                result_json=json.dumps(result, ensure_ascii=False))
        log_activity(f"Blender rendered scene {scene_no} ({result['seconds']}s)", "render", project_id)
    except Exception as exc:  # noqa: BLE001 - job boundary
        log.exception("Blender job %s crashed", job_id)
        _update(job_id, status="failed", stage="failed", progress=0,
                message="Blender job crashed", error=str(exc)[:1500])
    finally:
        with _LOCK:
            _RUNNING.discard(job_id)


def _project_job(job_id: int, project: dict[str, Any], scenes: list[dict[str, Any]],
                 size: tuple[int, int], fps: int, duration_map: dict[int, float],
                 options: dict[str, Any]) -> None:
    project_id = int(project["id"])
    total = max(1, len(scenes))
    done = 0
    failures: list[str] = []
    try:
        _update(job_id, status="running", progress=2,
                message=f"Rendering {total} scenes with Blender")
        for scene in scenes:
            scene_no = int(scene["scene_no"])
            duration = float(duration_map.get(int(scene["id"])) or 6.0)
            _update(job_id, progress=min(95, 2 + int(90 * done / total)),
                    message=f"Scene {scene_no} of {total}: building 3D set")
            result = render_scene(project, scene, size, fps, duration,
                                  {**options, "character": options.get("character")},
                                  output_dir=project_dir(project_id) / "video" / "blender")
            if result["ok"]:
                _save_clip(int(scene["id"]), Path(result["path"]),
                           result.get("engine") or "blender", options)
                done += 1
            else:
                failures.append(f"scene {scene_no}: {result['error']}")
            _update(job_id, progress=min(95, 2 + int(90 * (done + len(failures)) / total)),
                    message=f"Scene {scene_no} of {total}: {'done' if result['ok'] else 'failed'}")
        if failures and done == 0:
            _update(job_id, status="failed", stage="failed", progress=0,
                    message="All Blender scenes failed",
                    error=" | ".join(failures)[:1500],
                    result_json=json.dumps({"failures": failures, "rendered": done}))
            return
        _update(job_id, status="completed", stage="done", progress=100,
                message=f"{done} of {total} scenes rendered with Blender",
                result_json=json.dumps({"rendered": done, "failures": failures}))
        log_activity(f"Blender rendered {done}/{total} scenes", "render", project_id)
    except Exception as exc:  # noqa: BLE001
        log.exception("Blender project job %s crashed", job_id)
        _update(job_id, status="failed", stage="failed", progress=0,
                message="Blender job crashed", error=str(exc)[:1500])
    finally:
        with _LOCK:
            _RUNNING.discard(job_id)


def _new_job(project_id: int) -> int:
    now = utcnow()
    return execute(
        "INSERT INTO animation_jobs(project_id, status, stage, progress, message,"
        " result_json, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?)",
        (project_id, "queued", "queued", 0, "Queued", "{}", now, now),
    )


def start_scene(project: dict[str, Any], scene: dict[str, Any], size: tuple[int, int],
                fps: int, duration: float, options: dict[str, Any] | None = None) -> dict[str, Any]:
    if not status()["installed"]:
        return {"error": "Blender is not installed", "installed": False}
    job_id = _new_job(int(project["id"]))
    with _LOCK:
        _RUNNING.add(job_id)
    thread = threading.Thread(
        target=_render_scene_job,
        args=(job_id, project, scene, size, fps, duration, options or {}),
        name=f"blender-scene-{job_id}", daemon=True,
    )
    thread.start()
    return {"job_id": job_id, "installed": True}


def start_project(project: dict[str, Any], scenes: list[dict[str, Any]], size: tuple[int, int],
                  fps: int, duration_map: dict[int, float],
                  options: dict[str, Any] | None = None) -> dict[str, Any]:
    if not status()["installed"]:
        return {"error": "Blender is not installed", "installed": False}
    job_id = _new_job(int(project["id"]))
    with _LOCK:
        _RUNNING.add(job_id)
    thread = threading.Thread(
        target=_project_job,
        args=(job_id, project, scenes, size, fps, duration_map, options or {}),
        name=f"blender-project-{job_id}", daemon=True,
    )
    thread.start()
    return {"job_id": job_id, "installed": True}


def clips(project_id: int) -> list[dict[str, Any]]:
    return query_all(
        "SELECT id, scene_no, title, render_engine, blender_clip_path, blender_options"
        " FROM scenes WHERE project_id = ? ORDER BY scene_no",
        (project_id,),
    )


def clear_clip(scene_id: int) -> dict[str, Any]:
    scene = _scene_row(scene_id)
    if not scene:
        return {"ok": False, "error": "Scene not found"}
    path = scene.get("blender_clip_path")
    if path and Path(path).exists():
        try:
            Path(path).unlink()
        except OSError:
            log.warning("Could not remove Blender clip %s", path)
    execute(
        "UPDATE scenes SET render_engine = 'ffmpeg', blender_clip_path = NULL, updated_at = ?"
        " WHERE id = ?",
        (utcnow(), scene_id),
    )
    return {"ok": True, "scene_id": scene_id}
