"""Scene, render, camera and colour-management helpers shared by every shot.

Shots call `parse_args()` to read the runner's arguments, `setup_render()` to
configure Cycles/EEVEE, and `look_at_camera()` to place a long-lens camera.
"""
import bpy
import math
import sys
import time
from mathutils import Vector


def parse_args():
    """Arguments after `--`: samples scale engine out_path [extra key=val ...]."""
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    opts = {"samples": 64, "scale": 50, "engine": "CYCLES", "out": "out/still.png"}
    keys = ["samples", "scale", "engine", "out"]
    pos = 0
    for a in argv:
        if "=" in a:
            k, v = a.split("=", 1)
            opts[k] = v
        else:
            if pos < len(keys):
                opts[keys[pos]] = a
            pos += 1
    opts["samples"] = int(opts["samples"])
    opts["scale"] = int(opts["scale"])
    opts["engine"] = opts["engine"].upper()
    if opts["engine"] in ("EEVEE", "BLENDER_EEVEE"):
        opts["engine"] = "BLENDER_EEVEE"
    return opts


def clear_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.lights,
                 bpy.data.cameras, bpy.data.curves, bpy.data.hair_curves,
                 bpy.data.node_groups, bpy.data.worlds):
        for d in list(coll):
            try:
                coll.remove(d)
            except Exception:
                pass
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new("World")
    return scene


def enable_gpu():
    """Turn on the first GPU backend that has devices (Metal on Apple, then OptiX, CUDA, HIP, oneAPI)."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
        except Exception:
            continue
        prefs.get_devices()
        names = []
        for d in prefs.devices:
            # GPU only: mixing the CPU in slows Metal renders on Apple Silicon.
            d.use = d.type == kind
            if d.use:
                names.append(d.name)
        if names:
            return names
    return []


def setup_render(opts, res=(1080, 1920), clay=False, adaptive_threshold=0.02,
                 bounces=None, exposure=0.0, look="AgX - Base Contrast"):
    scene = bpy.context.scene
    r = scene.render
    r.resolution_x, r.resolution_y = res
    r.resolution_percentage = opts["scale"]
    r.film_transparent = False
    r.use_persistent_data = False
    r.image_settings.file_format = "PNG"
    r.image_settings.color_depth = "16"
    r.image_settings.color_mode = "RGB"
    r.filepath = opts["out"]
    r.engine = opts["engine"]

    vs = scene.view_settings
    vs.view_transform = "AgX"
    try:
        vs.look = look
    except Exception:
        pass
    vs.exposure = exposure

    if r.engine == "CYCLES":
        c = scene.cycles
        if str(opts.get("device", "GPU")).upper() == "CPU":
            # CPU-only (e.g. a preview while a GPU render runs): leave the GPU alone, fixed threads
            dev = []
            r.threads_mode = "FIXED"
            r.threads = int(opts.get("threads", 6))
        else:
            dev = enable_gpu()
        c.device = "GPU" if dev else "CPU"
        c.samples = opts["samples"]
        c.use_adaptive_sampling = True
        c.adaptive_threshold = float(opts.get("athresh", adaptive_threshold))
        c.adaptive_min_samples = 0
        c.use_denoising = True
        c.denoiser = "OPENIMAGEDENOISE"
        c.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        c.denoising_prefilter = "ACCURATE"
        try:
            c.denoising_use_gpu = True
        except Exception:
            pass
        b = bounces or {}
        c.max_bounces = b.get("max", 8)
        c.diffuse_bounces = b.get("diffuse", 3)
        c.glossy_bounces = b.get("glossy", 4)
        c.transmission_bounces = b.get("transmission", 8)
        c.volume_bounces = b.get("volume", 1)
        c.transparent_max_bounces = b.get("transparent", 16)
        c.sample_clamp_indirect = 6.0
        c.sample_clamp_direct = 0.0
        c.volume_step_rate = float(opts.get("vstep", 1.0))
        c.caustics_reflective = False
        c.caustics_refractive = True
        c.blur_glossy = 0.5
        print("[core] cycles devices:", dev, "samples", c.samples)
    else:
        e = scene.eevee
        e.taa_render_samples = opts["samples"]
        for name, val in (("use_raytracing", True), ("use_shadows", True),
                          ("volumetric_tile_size", "4"),
                          ("volumetric_samples", 96),
                          ("use_volumetric_shadows", True)):
            try:
                setattr(e, name, val)
            except Exception as ex:
                print("[core] eevee", name, ex)
        try:
            e.ray_tracing_options.resolution_scale = "1"
            e.ray_tracing_method = "SCREEN"
        except Exception:
            pass
        try:
            e.fast_gi_method = "GLOBAL_ILLUMINATION"
        except Exception:
            pass

    if opts.get("border"):
        x0, x1, y0, y1 = [float(v) for v in opts["border"].split(",")]
        r.use_border = True
        r.use_crop_to_border = True
        r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = x0, x1, y0, y1
    if clay:
        mat = bpy.data.materials.get("CLAY") or bpy.data.materials.new("CLAY")
        mat.diffuse_color = (0.6, 0.6, 0.6, 1)
        bpy.context.view_layer.material_override = mat
    return scene


def look_at_camera(loc, target, lens=100.0, fstop=2.0, focus=None,
                   sensor=36.0, name="Camera", blades=7, ratio=1.0, shift=(0, 0)):
    cam_data = bpy.data.cameras.new(name)
    cam_data.lens = lens
    cam_data.sensor_width = sensor
    cam_data.sensor_fit = "AUTO"
    cam_data.clip_start = 0.01
    cam_data.clip_end = 20000
    cam_data.shift_x, cam_data.shift_y = shift
    cam = bpy.data.objects.new(name, cam_data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = Vector(loc)
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    dof = cam_data.dof
    dof.use_dof = fstop is not None
    if fstop is not None:
        dof.aperture_fstop = fstop
        dof.aperture_blades = blades
        dof.aperture_ratio = ratio
        fp = Vector(focus) if focus is not None else Vector(target)
        dof.focus_distance = (fp - Vector(loc)).length
    bpy.context.scene.camera = cam
    return cam


def render(scene=None):
    scene = scene or bpy.context.scene
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    dt = time.time() - t0
    print(f"[core] RENDER_SECONDS {dt:.1f}")
    return dt
