"""THE KEEPER - film driver. Builds one shot's scene once, then renders the requested frames,
updating motion per frame (everything a pure function of the film time t = frame / FPS).

Blender -b --factory-startup -P film.py -- shot=s4 frames=154-215 samples=128 scale=100 \
    out=out/frames [step=4] [engine=cycles]

Restart-safe: frames whose final PNG exists and is non-empty are skipped, and the scene is
not even built if nothing is missing.
"""
import os
import sys
import math
import time
import runpy
import numpy as np

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import bpy
from mathutils import Vector, Matrix
from lib import anim as A, coast as C, core, post

from lib.filmspec import FPS, frame_range
SHOTS = {  # first frame, last frame, scene script, scene options
    "s1": (*frame_range("s1"), "storm", dict(cx=36, cy=150, ch=0.55, tx=60, ty=262, level=1, pitch_m=6.0, lens_mm=50,
                               fstop=5.6, focus_d=1.5, near_n=12000, near_min=0.7, near_max=3.5,
                               near_hmin=0.3, near_hmax=0.75, near_drops=9000, seafill=0, rim=1.3,
                               spill=350, scud_lit=0.3, spx=48, spy=150, spz=52, spt_x=37, spt_y=152, spt_z=38.5,
                               spill_spread=45, rain_near_min=3.0,
                               grass_n=50000, gmin=3.5, gmax=45, far_grass_n=40000,
                               head_n=60000, edge_n=20000, flowers_n=40, flower_d=4, seeds_n=160,
                               seed_min=1.0, seed_d=4, rain_near=12000, rain_near_d=90, rain_n=20000, lamp=0)),
    "s2": (*frame_range("s2"), "storm", dict(cx=-20, cy=460, ch=0, camz_abs=7.0, tx=49, ty=813, level=1, pitch_m=-2,
                                 lens_mm=85, fstop=4.0, grass=0, wind=12, wscale=1.2, chop=0.8,
                                 sea_view=1, sea_mat="wide", sv_r0=15, chop2_size=30, chop2_res=12,
                                 chop2_wind=9.0, chop2_chop=0.8,
                                 osize=180, ores=14, chop2=0.6, foam=0, ripple=1.8, srough=0.15,
                                 sdeep="0.006,0.02,0.024", screst="0.012,0.045,0.05", seasky_gloss=1, seasky=1.2e6,
                                 rim=0.06, rimcol="1.0,0.6,0.42", rim_ang=3.0,
                                 haze_d=0.0016, haze_cy=2000, haze_sy=3200, haze_sx=3000, haze_cz=15, haze_sz=50,
                                 rain_near=4000, rain_near_d=150, rain_n=10000, rain_near_min=15.0, lamp=0,
                                 gap_rag=0.8, lantern=400, lantern_r=0.06, scud_lit=0.3, bx=-7, by=605)),
    "s3": (*frame_range("s3"), "storm", dict(cx=44, cy=236, ch=1.3, tx=60, ty=262, level=0, tz=62, lens_mm=32,
                                  fstop=8, focus_d=30, grass_n=60000, gmin=1.0, gmax=30, far_grass_n=8000,
                                  head_n=60000, edge_n=20000, near_n=0, flowers_n=40, seeds_n=120, gfov=0.75,
                                  rain_near=15000, rain_near_d=80, rain_near_min=5.0, lamp=0,
                                  scud_cov=0.62, scud_lit=1.0, lt_az=40, lt_el=40, seafill=5e4, rim=0.15,
                                  haze_cz=150, haze_sz=320)),
    "s4": (*frame_range("s4"), "storm", dict(lamp=1, rain_near=4000, rain_near_d=60, rain_near_min=8.0)),
    "s5": (*frame_range("s5"), "dawn", dict(sky_mode="blend", rain=1, rain_n=40000, cloudshadow=1,
                                 lamp=1, lens=6.0, wind=9.0, cliff_fill=1.2e5)),
    "s6": (*frame_range("s6"), "dawn", dict(lamp=1, lens=6.0, boat_far=1)),
}
S2_AIM_DZ, S2_AIM_DX, S2_BOB, S2_Z0 = 2.0, 9.0, 0.0, 0.15
SAMPLES = {"s1": 192, "s2": 128, "s3": 224, "s4": 128, "s5": 128, "s6": 128}   # final-render defaults


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    o = dict(kv.split("=", 1) for kv in argv if "=" in kv)
    return o


def frame_list(o, f0, f1):
    spec = o.get("frames", "all")
    if spec == "all":
        fr = list(range(f0, f1 + 1))
    elif "-" in spec:
        a, b = spec.split("-")
        fr = list(range(max(f0, int(a)), min(f1, int(b)) + 1))
    else:
        fr = [int(x) for x in spec.split(",") if f0 <= int(x) <= f1]
    step = int(o.get("step", 1))
    if step > 1:
        fr = [f for f in fr if f % step == 0 or f == f0]
    return fr


def out_path(outdir, f):
    return os.path.join(outdir, f"f{f:04d}.png")


# ------------------------------------------------------------------ per-shot motion
class Shot:
    def __init__(self, name, g):
        self.name = name
        self.g = g
        self.cam = bpy.context.scene.camera
        self.cam0 = Vector(self.cam.location)
        self.rot0 = self.cam.rotation_euler.copy()
        self.focus0 = self.cam.data.dof.focus_distance
        self.terrain = C.terrain_height
        grassy = [o for o in bpy.data.objects if o.name.split(".")[0] in A.GRASSY or
                  o.name.startswith("Flower")]
        self.grassy = grassy
        self.wind = A.add_wind(grassy, self.terrain) if grassy else None
        self.ocean = bpy.data.objects.get("Ocean")
        self.rain = [o for o in (bpy.data.objects.get("Rain"), bpy.data.objects.get("RainNear")) if o]
        self.base = {o.name: (Vector(o.location), o.rotation_euler.copy(), o.matrix_world.copy())
                     for o in bpy.data.objects}
        self.lights = {n: bpy.data.objects[n].data.energy for n in
                       ("Beam", "BeamPool", "LampGlow", "PoolBounce", "Sun", "BoatLanternLight",
                        "MooredLanternLight", "FarBoatLanternLight", "FlashLight", "CliffFill")
                       if n in bpy.data.objects}
        # a cold flash light high above the cloud deck (storm shots)
        if g.get("SUN_EL") is None or name in ("s1", "s3"):
            ld = bpy.data.lights.new("FlashLight", "SUN")
            ld.energy = 0.0
            ld.color = (0.7, 0.78, 1.0)
            ld.angle = math.radians(25)
            fo = bpy.data.objects.new("FlashLight", ld)
            bpy.context.scene.collection.objects.link(fo)
            fo.rotation_euler = (math.radians(35), 0, math.radians(200))
            self.flash_light = fo
        else:
            self.flash_light = None

    def light(self, name, k):
        ob = bpy.data.objects.get(name)
        if ob is not None and name in self.lights:
            ob.data.energy = self.lights[name] * k

    def bob(self, prefix, t, amp=1.2, period=5.5, roll=0.06, heading_turn=0.0, pivot=None, z0=0.0):
        for o in bpy.data.objects:
            if not o.name.startswith(prefix):
                continue
            loc, rot, mw = self.base[o.name]
            dz = z0 + amp * math.sin(2 * math.pi * t / period) + 0.4 * amp * math.sin(2 * math.pi * t / 2.3 + 1)
            if pivot is None:
                o.location = loc + Vector((0, 0, dz))
                continue
            p = Vector(pivot)
            R = Matrix.Rotation(heading_turn, 4, "Z") @ Matrix.Rotation(roll * math.sin(t * 2.1), 4, "X")
            M = Matrix.Translation(p + Vector((0, 0, dz))) @ R @ Matrix.Translation(-p)
            o.matrix_world = M @ mw

    def update(self, f):
        t = f / FPS
        lt = t - SHOTS[self.name][0] / FPS          # time since the shot began
        g = self.g
        sc = bpy.context.scene
        if self.ocean is not None:
            for m in self.ocean.modifiers:
                if m.type == "OCEAN":
                    m.time = t * (1.0 if m.name != "chop" else 1.0)
        getattr(self, "u_" + self.name)(t, lt)

    # --- helpers for the storm shots
    def lamp(self, k, beam=1.0):
        self.light("Beam", k * beam)
        self.light("BeamPool", k)
        self.light("LampGlow", k)
        self.light("PoolBounce", k)
        A.set_emission("Lens", 80.0 * k)

    def storm_common(self, t, lt, drift_speed=0.012, gust=1.0):
        A.set_world_value("StormDrift", drift_speed * t)
        if self.wind:
            A.set_wind(*self.wind, t, calm=gust, objects=self.grassy)
        for r in self.rain:
            A.set_rain(t, r, (-0.35, 0.15, -1.0))

    def flash(self, t, times, power=22.0):
        k = max([A.flash_curve(t, t0) for t0 in times] + [0.0])
        A.set_world_value("Flash", k)
        if self.flash_light is not None:
            self.flash_light.data.energy = power * k
        return k

    def water_height(self, p, t):
        """Sea surface height at world xy p: a hidden 5-vertex probe carrying copies of the
        ocean's modifiers (the camera-centred sea grid is in world coordinates, so they match)."""
        pr = bpy.data.objects.get("WaterProbe")
        if pr is None:
            import bmesh
            me = bpy.data.meshes.new("WaterProbe")
            bm = bmesh.new()
            for dx, dy in ((0, 0), (1.2, 0), (-1.2, 0), (0, 1.2), (0, -1.2)):
                bm.verts.new((p.x + dx, p.y + dy, 0.0))
            bm.to_mesh(me)
            pr = bpy.data.objects.new("WaterProbe", me)
            bpy.context.scene.collection.objects.link(pr)
            pr.hide_render = True
            pr.matrix_world = self.ocean.matrix_world.copy()
            for m in self.ocean.modifiers:
                if m.type != "OCEAN":
                    continue
                n = pr.modifiers.new(m.name, "OCEAN")
                for a in ("geometry_mode", "spatial_size", "resolution", "wind_velocity", "wave_scale",
                          "choppiness", "spectrum", "wave_direction", "wave_alignment", "random_seed",
                          "depth", "damping"):
                    setattr(n, a, getattr(m, a))
        for n in pr.modifiers:
            n.time = t
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        ev = pr.evaluated_get(dg).data
        zs = [(pr.matrix_world @ v.co).z for v in ev.vertices]
        return 0.6 * zs[0] + 0.1 * sum(zs[1:])                        # a hull averages over ~2 m

    def place_cam(self, loc, target, focus=None):
        self.cam.location = Vector(loc)
        A.aim(self.cam, target)
        if focus is not None:
            self.cam.data.dof.focus_distance = focus

    # --- shot 1: macro in the grass, lightning, rack focus to the dark lighthouse
    def u_s1(self, t, lt):
        self.storm_common(t, lt, gust=1.25)
        self.lamp(0.0)
        T_FLASH = 1.25
        self.flash(t, [T_FLASH])
        tgt = Vector(g_target(self.g))
        fwd = (tgt - self.cam0).normalized()
        buffet = Vector((A.smooth_noise(t, 1, 2.0), 0, A.smooth_noise(t, 2, 2.3))) * 0.006
        loc = self.cam0 + fwd * (0.18 * A.ease(lt / 2.2)) + buffet
        d_lh = (Vector((C.LIGHTHOUSE[0], C.LIGHTHOUSE[1], loc.z)) - loc).length
        rk = A.ease((t - T_FLASH - 0.05) / 0.45)
        focus = math.exp(A.lerp(math.log(self.focus0), math.log(d_lh), rk))
        self.place_cam(loc, tgt + buffet * 40, focus)

    # --- shot 2: low over the sea, the lost lantern between the swells
    def u_s2(self, t, lt):
        self.storm_common(t, lt, gust=1.0)
        self.lamp(0.0)
        A.set_world_value("Flash", 0.0)
        h = self.water_height(Vector(tuple(self.g["BOAT"])), t)
        self.bob("Boat", t, amp=0.0, z0=h + S2_Z0)                     # the boat rides the real swell
        boat = Vector(tuple(self.g["BOAT"]))
        loc = self.cam0 + Vector((5.0 * A.ease(lt / 2.2), 0, 0))
        loc.z = float(SHOTS["s2"][3]["camz_abs"]) + 0.4 * math.sin(2 * math.pi * t / 4.0) \
            + A.smooth_noise(t, 5, 1.5) * 0.08
        # look out and slightly down: the lower half of the frame is all sea, nearest water ~30 m out
        tgt = boat + Vector((S2_AIM_DX, 0, S2_AIM_DZ)) + Vector((A.smooth_noise(t, 6, 1.0), 0, A.smooth_noise(t, 7, 1.2))) * 0.6
        self.place_cam(loc, tgt, (boat - loc).length)

    # --- shot 3: the tower from below; lamp sputters, catches, beam swings out
    def u_s3(self, t, lt):
        self.storm_common(t, lt, drift_speed=0.05, gust=1.1)
        self.flash(t, [4.62], power=7.0)
        k = A.lamp_flicker(t, 5.2)
        self.lamp(k, beam=0.25)
        lamp = Vector(tuple(self.g["LAMP"]))
        boat = Vector(tuple(self.g["BOAT"]))
        # the beam swings from inland (behind the camera's right) out over the sea
        a0 = math.radians(150.0)
        a1 = math.atan2(boat.x - lamp.x, boat.y - lamp.y)
        a = A.lerp(a0, math.radians(78), A.ease((t - 5.2) / 1.2))
        d = Vector((math.sin(a), math.cos(a), 0.06))
        for n in ("Beam", "BeamPool"):
            ob = bpy.data.objects.get(n)
            if ob:
                A.aim(ob, lamp + d * 100.0)
        # tilt up the tower
        tz = A.lerp(lamp.z - 9.0, lamp.z + 1.0, A.ease(lt / 2.0))
        tgt = Vector((C.LIGHTHOUSE[0], C.LIGHTHOUSE[1], tz))
        loc = self.cam0 + Vector((0, 0, 0.25 * A.ease(lt / 2.0)))
        self.place_cam(loc, tgt)

    # --- shot 4: the wide; the beam sweeps across the sea and lands on the lantern
    def u_s4(self, t, lt):
        self.storm_common(t, lt, gust=1.0)
        self.flash(t, [7.05])
        self.lamp(1.0)
        lamp = Vector(tuple(self.g["LAMP"]))
        boat = Vector(tuple(self.g["BOAT"]))
        land_t = 8.4
        x = A.ease((t - 6.4) / (land_t - 6.4))
        a1 = math.atan2(boat.x - lamp.x, boat.y - lamp.y)
        a = A.lerp(a1 + math.radians(38), a1, x)
        dist = (boat.xy - lamp.xy).length
        p = Vector((lamp.x + math.sin(a) * dist, lamp.y + math.cos(a) * dist, 0.0))
        A.aim(bpy.data.objects["Beam"], p + Vector((0, 0, 22.0)))
        A.aim(bpy.data.objects["BeamPool"], p + Vector((0, 0, -2.0)))
        turn = math.radians(-50) * A.ease((t - 8.6) / 0.4)
        self.bob("Boat", t, amp=1.2, period=4.7, heading_turn=turn, pivot=tuple(boat))
        tgt = Vector(g_target(self.g))
        fwd = (tgt - self.cam0).normalized()
        loc = self.cam0 + fwd * (4.0 * A.ease(lt / 2.6))
        self.place_cam(loc, tgt + fwd * 0)

    # --- shot 5: time-lapse from the grass: storm tears open, rain stops, gold races in
    def u_s5(self, t, lt):
        b = A.ease((lt - 0.2) / 2.0)
        A.set_world_value("SkyBlend", b)
        A.set_world_value("StormDrift", 0.012 * 9.0 + 0.25 * lt)
        A.set_world_value("DawnDrift", 0.08 * lt)
        A.set_world_value("Flash", 0.0)
        if self.wind:
            A.set_wind(*self.wind, t * 1.6, calm=A.lerp(1.1, 0.35, b), objects=self.grassy)
        for r in self.rain:
            A.set_rain(t, r, (-0.35, 0.15, -1.0), speed=12.0, visibility=1.0 - A.ease((lt - 0.3) / 1.3))
        for m in self.ocean.modifiers:
            if m.type == "OCEAN":
                m.wave_scale = A.lerp(1.6, 0.5, A.ease(lt / 2.3))
        A.set_emission("Lens", 6.0)
        # the cloud shadow slides back toward us: the lit edge races in over the sea
        sun = bpy.data.objects["Sun"]
        sd = sun.matrix_world.to_3x3() @ Vector((0, 0, 1.0))       # toward the sun
        hd = Vector((sd.x, sd.y, 0)).normalized()
        el = math.asin(max(min(sd.z, 1), -1))
        H = 300.0
        off = H / math.tan(max(el, 0.02))
        cam = Vector(tuple(self.g["CAM"]))
        bnd = A.lerp(2500.0, -80.0, A.ease((lt - 0.9) / 1.4))       # lit boundary along the sun axis
        e = cam.dot(hd) + bnd + off
        cs = bpy.data.objects.get("CloudShadow")
        if cs:
            ang = math.atan2(hd.y, hd.x)
            cs.rotation_euler = (0, 0, ang)
            cs.scale = (6000, 6000, 1)
            ctr = hd * (e - 3000.0) + (cam - hd * cam.dot(hd))
            cs.location = (ctr.x, ctr.y, H)
        self.light("Sun", A.ease((lt - 0.8) / 0.6))
        self.light("CliffFill", 1.0 - A.ease((lt - 0.5) / 1.6))
        bpy.context.scene.view_settings.exposure = A.lerp(2.3, 0.4, b)
        # same framing as shot 6's first frame, so 5 -> 6 is one continuous look out
        self.place_cam(self.cam0, Vector(tuple(self.g["target"])))

    # --- shot 6: dawn hold, slow crane up; the lamp fades out; gulls glide
    def u_s6(self, t, lt):
        A.set_world_value("DawnDrift", 0.012 * lt)
        if self.wind:
            A.set_wind(*self.wind, t, calm=0.35, objects=self.grassy)
        A.set_emission("Lens", 6.0 * (1.0 - A.ease((lt - 0.6) / 1.3)))
        for o in bpy.data.objects:
            if o.name.startswith("Gull"):
                loc, rot, mw = self.base[o.name]
                k = int(o.name[4:]) if o.name[4:].isdigit() else 0
                o.location = loc + Vector((3.5 * lt * (1 if k % 2 else -1), 1.0 * lt, 0.3 * math.sin(lt * 2 + k)))
        self.bob("FarBoat", t, amp=0.15, period=6.0)
        loc = self.cam0 + Vector((0, 0, 0.6 * A.ease(lt / 2.5)))
        tgt = Vector(tuple(self.g["target"])) + Vector((0, 0, 3.0 * A.ease(lt / 2.5)))
        self.place_cam(loc, tgt)


def g_target(g):
    return tuple(g["target"])


def post_params(shot, t, lt):
    ps, pd = dict(post.PRESETS["default"]), dict(post.PRESETS["default"])
    ps.update(post.PRESETS["storm"])
    pd.update(post.PRESETS["dawn"])
    if shot == "s1":
        ps = dict(ps, grain=0.005)
    if shot == "s3":
        ps = dict(ps, hal_amount=0.8, hal_sigma=0.006, bloom_amount=0.28, bloom_sigma=0.02, grain=0.007)
    if shot in ("s1", "s2", "s3", "s4"):
        return ps
    if shot == "s6":
        return pd
    b = A.ease((lt - 0.2) / 2.0)
    out = {}
    for k in ps:
        a, c = ps[k], pd.get(k, ps[k])
        if isinstance(a, tuple):
            out[k] = tuple(A.lerp(x, y, b) for x, y in zip(a, c))
        else:
            out[k] = A.lerp(a, c, b)
    return out


def main():
    o = args()
    shot = o["shot"]
    f0, f1, script, sopts = SHOTS[shot]
    outdir = os.path.abspath(o.get("out", os.path.join(ROOT, "out", "frames")))
    rawdir = outdir + "_raw"
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(rawdir, exist_ok=True)
    todo = [f for f in frame_list(o, f0, f1)
            if not (os.path.exists(out_path(outdir, f)) and os.path.getsize(out_path(outdir, f)) > 0)]
    if not todo:
        print(f"[film] {shot}: nothing to do")
        return
    samples = int(o.get("samples", SAMPLES[shot]))
    scale = int(o.get("scale", 100))
    fopts = dict(sopts)
    fopts.update(dict(samples=samples, scale=scale, engine=o.get("engine", "CYCLES").upper(),
                      out=os.path.join(rawdir, "tmp.png"), t=f0 / FPS))
    for k in ("device", "threads", "ores"):          # preview overrides (device=CPU while the GPU is busy)
        if k in o:
            fopts[k] = o[k]
    for k in o:                                        # o_<option>=value: try a scene option in a preview
        if k.startswith("o_"):
            fopts[k[2:]] = o[k]
    fopts = {k: (str(v) if not isinstance(v, (int, float)) or k in ("samples", "scale") else v)
             for k, v in fopts.items()}
    for k in list(fopts):
        if k not in ("samples", "scale", "engine", "out"):
            fopts[k] = str(fopts[k])
    fopts["samples"] = samples
    fopts["scale"] = scale
    if fopts["engine"] in ("EEVEE",):
        fopts["engine"] = "BLENDER_EEVEE"
    tb = time.time()
    g = runpy.run_path(os.path.join(ROOT, "shots", script + ".py"),
                       init_globals={"FILM": True, "FILM_OPTS": fopts}, run_name="__film__")
    if "camz_abs" in sopts:       # sea shot: camera over the water, not on land
        cam = bpy.context.scene.camera
        cam.location.z = float(sopts["camz_abs"])
    sh = Shot(shot, g)
    sc = bpy.context.scene
    sc.render.use_persistent_data = True
    if o.get("athresh"):
        sc.cycles.adaptive_threshold = float(o["athresh"])
    print(f"[film] {shot}: built in {time.time() - tb:.1f}s, {len(todo)} frames to render")
    for f in todo:
        t0 = time.time()
        sh.update(f)
        raw = out_path(rawdir, f)
        sc.render.filepath = raw
        bpy.ops.render.render(write_still=True)
        tr = time.time() - t0
        lt = (f - f0) / FPS
        a = post.load(raw)
        a = post.finish(a, post_params(shot, f / FPS, lt), seed=f)
        tmp = out_path(outdir, f) + ".tmp.png"
        post.save(a, tmp, "PNG")
        os.replace(tmp, out_path(outdir, f))
        print(f"[film] {shot} frame {f} render {tr:.1f}s total {time.time() - t0:.1f}s", flush=True)


main()
