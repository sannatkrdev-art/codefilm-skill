"""Export the film's ground truth (cameras, animated values, world layout, palette) to JSON,
for rebuilding the same shots elsewhere (e.g. three.js). Builds each shot's scene exactly as
film.py does, steps every frame through the same per-frame update, and records the result.
Nothing is rendered.

  nice -n 5 "$BLENDER" -b --factory-startup \
      -P tools/export_timeline.py -- [shots=s1,s2,...] [out=out/timeline.json]

Field meanings: out/timeline_readme.md.
"""
import os
import sys
import json
import math
import time
import runpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import bpy
import numpy as np
from mathutils import Vector

# load film.py without running its main()
FILM_PY = os.path.join(ROOT, "film.py")
_src = open(FILM_PY).read()
_cut = _src.rstrip().rfind("\nmain()")
F = {"__file__": FILM_PY, "__name__": "film_export"}
exec(compile(_src[:_cut], FILM_PY, "exec"), F)
A, C, FPS, SHOTS = F["A"], F["C"], F["FPS"], F["SHOTS"]

# ---- record what the per-frame code sets (wrap the setters, still call them)
REC = {}
_orig = {n: getattr(A, n) for n in ("set_world_value", "set_emission", "set_rain", "set_wind")}


def _w_world(name, v):
    REC.setdefault("world_values", {})[name] = float(v)
    return _orig["set_world_value"](name, v)


def _w_emis(mat, s):
    REC.setdefault("emission", {})[mat] = float(s)
    return _orig["set_emission"](mat, s)


def _w_rain(t, ob, wind_vec, speed=9.0, period=3.0, visibility=1.0):
    if ob is not None:
        REC.setdefault("rain", {})[ob.name] = dict(t=float(t), fall_dir=[float(x) for x in wind_vec],
                                                   speed=float(speed), period=float(period),
                                                   visibility=float(visibility))
    return _orig["set_rain"](t, ob, wind_vec, speed=speed, period=period, visibility=visibility)


def _w_wind(eg, ew, wd, t, gust_speed=7.0, whip_speed=0.9, calm=1.0, objects=()):
    REC["wind"] = dict(t=float(t), dir=[float(wd[0]), float(wd[1])], gust_speed=float(gust_speed),
                       whip_speed=float(whip_speed), strength=float(calm))
    r = _orig["set_wind"](eg, ew, wd, t, gust_speed=gust_speed, whip_speed=whip_speed, calm=calm,
                          objects=objects)
    REC["wind"]["gust_field_offset"] = list(map(float, eg.location))
    REC["wind"]["whip_field_offset"] = list(map(float, ew.location))
    return r


A.set_world_value, A.set_emission, A.set_rain, A.set_wind = _w_world, _w_emis, _w_rain, _w_wind


def v3(v):
    return [round(float(x), 5) for x in v]


def jsonable(x):
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, np.ndarray):
        return jsonable(x.tolist())
    if isinstance(x, (np.floating, float)):
        return round(float(x), 6)
    if isinstance(x, (np.integer, int, bool)):
        return x if isinstance(x, bool) else int(x)
    if hasattr(x, "__len__") and not isinstance(x, str):
        try:
            return [jsonable(v) for v in x]
        except Exception:
            pass
    return x if isinstance(x, (str, type(None))) else str(x)


def obj_dir(ob, local=(0, 0, -1)):
    return (ob.matrix_world.to_3x3() @ Vector(local)).normalized()


def camera_block(sc):
    cam = sc.camera
    mw = cam.matrix_world
    fr = cam.data.view_frame(scene=sc)             # corners of the frame at the image plane
    hx = max(abs(p.x) for p in fr)
    hy = max(abs(p.y) for p in fr)
    dz = abs(fr[0].z)
    dof = cam.data.dof
    return dict(position=v3(mw.translation), forward=v3(obj_dir(cam, (0, 0, -1))),
                up=v3(obj_dir(cam, (0, 1, 0))), right=v3(obj_dir(cam, (1, 0, 0))),
                vfov_deg=round(math.degrees(2 * math.atan(hy / dz)), 4),
                hfov_deg=round(math.degrees(2 * math.atan(hx / dz)), 4),
                lens_mm=round(cam.data.lens, 4), sensor_width_mm=cam.data.sensor_width,
                sensor_fit=cam.data.sensor_fit, shift=[cam.data.shift_x, cam.data.shift_y],
                dof=bool(dof.use_dof), focus_distance=round(dof.focus_distance, 4),
                fstop=round(dof.aperture_fstop, 3))


def light_entry(ob):
    d = ob.data
    e = dict(type=d.type, energy=round(float(d.energy), 4), color=v3(d.color),
             position=v3(ob.matrix_world.translation))
    if d.type in ("SPOT", "AREA", "SUN"):
        e["direction"] = v3(obj_dir(ob))           # the way the light points
    if d.type == "SPOT":
        e["spot_angle_deg"] = round(math.degrees(d.spot_size), 3)
        e["spot_blend"] = round(d.spot_blend, 3)
    if d.type == "SUN":
        e["toward_sun"] = v3(-obj_dir(ob))
        e["angle_deg"] = round(math.degrees(d.angle), 3)
    return e


def ocean_block():
    out = {}
    for name in ("Ocean", "FarSea"):
        ob = bpy.data.objects.get(name)
        if ob is None:
            continue
        mods = []
        for m in ob.modifiers:
            if m.type == "OCEAN":
                mods.append(dict(name=m.name, geometry_mode=m.geometry_mode, time=round(m.time, 4),
                                 wave_scale=round(m.wave_scale, 4), choppiness=round(m.choppiness, 4),
                                 spatial_size=m.spatial_size, resolution=m.resolution,
                                 wind_velocity=round(m.wind_velocity, 3), spectrum=m.spectrum,
                                 wave_alignment=round(m.wave_alignment, 3),
                                 wave_direction_deg=round(math.degrees(m.wave_direction), 3),
                                 depth=m.depth, random_seed=m.random_seed,
                                 repeat_x=m.repeat_x, repeat_y=m.repeat_y))
        out[name] = dict(location=v3(ob.location), ocean_modifiers=mods)
    return out


def boats_block():
    out = {}
    for ob in bpy.data.objects:
        n = ob.name
        if n.endswith("LanternLight") or n in ("Boat", "FarBoat", "MooredBoat"):
            out[n] = dict(position=v3(ob.matrix_world.translation),
                          rotation_euler_deg=v3([math.degrees(a) for a in ob.matrix_world.to_euler()]))
    return out


def grass_bounds():
    out = {}
    for ob in bpy.data.objects:
        if ob.type != "MESH" or ob.name.split(".")[0] not in A.GRASSY:
            continue
        me = ob.data
        if not len(me.vertices):
            continue
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        mw = np.array(ob.matrix_world)
        co = co @ mw[:3, :3].T + mw[:3, 3]
        out[ob.name] = dict(min=v3(co.min(0)), max=v3(co.max(0)), vertices=len(me.vertices))
    return out


def node_colours(tree, prefix):
    """Every colour constant in a node tree: ramp stops, RGB nodes, unlinked colour inputs."""
    out = {}
    if tree is None:
        return out
    for n in tree.nodes:
        key = f"{prefix}/{n.name}"
        if n.type == "VALTORGB":
            out[key] = [dict(pos=round(e.position, 4), rgb=v3(e.color[:3])) for e in n.color_ramp.elements]
        elif n.type == "RGB":
            out[key] = v3(n.outputs[0].default_value[:3])
        else:
            for s in n.inputs:
                if s.type == "RGBA" and not s.is_linked:
                    c = s.default_value[:3]
                    if any(abs(x) > 1e-6 for x in c) and not all(abs(x - 1) < 1e-6 for x in c) \
                            and not all(abs(x - 0.8) < 1e-6 for x in c):
                        out[f"{key}.{s.name}"] = v3(c)
    return out


PALETTE_MATS = ("Sea", "SeaClose", "FarSea", "Grass", "GrassDawn", "GrassStorm", "Land", "TowerPaint",
                "IronDark", "Lens", "BeamHaze", "Haze", "Rain", "RainNear", "SeedHeads", "Flower")


def palette_block():
    out = {"world": node_colours(bpy.context.scene.world.node_tree, "world")}
    mats = {}
    for m in bpy.data.materials:
        base = m.name.split(".")[0]
        if m.node_tree and (base in PALETTE_MATS or base.startswith(("Grass", "Sea", "Rock", "Land",
                                                                     "Beam", "Haze", "Turf"))):
            mats[m.name] = node_colours(m.node_tree, m.name)
    out["materials"] = mats
    return out


def build(shot):
    f0, f1, script, sopts = SHOTS[shot]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    fopts = {k: str(v) for k, v in sopts.items()}
    fopts.update(samples=1, scale=100, engine="CYCLES", t=str(f0 / FPS),
                 out=os.path.join(ROOT, "out", "export_tmp.png"))
    g = runpy.run_path(os.path.join(ROOT, "shots", script + ".py"),
                       init_globals={"FILM": True, "FILM_OPTS": fopts}, run_name="__film__")
    if "camz_abs" in sopts:
        bpy.context.scene.camera.location.z = float(sopts["camz_abs"])
    return g, F["Shot"](shot, g)


def shot_static(shot, g, sc):
    f0, f1, script, sopts = SHOTS[shot]
    keep = {}
    for k in ("CAM", "target", "LAMP", "BOAT", "SUN_EL", "SUN_AZ", "TSEC"):
        if k in g and g[k] is not None:
            keep[k] = jsonable(g[k])
    r = sc.render
    return dict(first_frame=f0, last_frame=f1, start_s=round(f0 / FPS, 5), end_s=round((f1 + 1) / FPS, 5),
                scene_script=script, options=jsonable(sopts), scene_globals=keep,
                resolution=[r.resolution_x, r.resolution_y],
                view_transform=sc.view_settings.view_transform, look=sc.view_settings.look,
                grass_bounds=grass_bounds(), palette=palette_block())


def frame_record(shot, sh, f, sc):
    REC.clear()
    sh.update(f)
    bpy.context.view_layer.update()
    f0 = SHOTS[shot][0]
    t, lt = f / FPS, (f - f0) / FPS
    wnodes = {}
    for n in ("StormDrift", "Flash", "DawnDrift", "SkyBlend"):
        nd = sc.world.node_tree.nodes.get(n) if sc.world and sc.world.node_tree else None
        if nd is not None:
            wnodes[n] = round(float(nd.outputs[0].default_value), 5)
    lights = {ob.name: light_entry(ob) for ob in bpy.data.objects if ob.type == "LIGHT"}
    beam = lights.get("Beam")
    lens = REC.get("emission", {}).get("Lens")
    rain = REC.get("rain", {})
    rain_amount = max([r["visibility"] for r in rain.values()], default=0.0) if rain else 0.0
    sun = lights.get("Sun")
    return dict(
        frame=f, t=round(t, 5), shot=shot, shot_t=round(lt, 5),
        camera=camera_block(sc),
        beam=dict(on=bool(beam and beam["energy"] > 1e-6),
                  intensity=beam["energy"] if beam else 0.0,
                  direction=beam["direction"] if beam else None,
                  origin=beam["position"] if beam else None,
                  pool=lights.get("BeamPool")),
        lamp=dict(lens_emission=lens, lamp_glow_energy=lights["LampGlow"]["energy"] if "LampGlow" in lights else None),
        lightning=dict(intensity=wnodes.get("Flash", 0.0),
                       flash_light_energy=lights["FlashLight"]["energy"] if "FlashLight" in lights else 0.0,
                       flash_light_direction=lights["FlashLight"]["direction"] if "FlashLight" in lights else None),
        rain=dict(amount=round(rain_amount, 4), layers=rain),
        wind=REC.get("wind"),
        sky=dict(storm_to_dawn=wnodes.get("SkyBlend", 0.0 if SHOTS[shot][2] == "storm" else 1.0),
                 storm_drift=wnodes.get("StormDrift"), dawn_drift=wnodes.get("DawnDrift")),
        sun=dict(intensity=sun["energy"], toward_sun=sun["toward_sun"], color=sun["color"]) if sun else None,
        exposure=round(sc.view_settings.exposure, 4),
        ocean=ocean_block(),
        boats=boats_block(),
        lights=lights,
        post=jsonable(F["post_params"](shot, t, lt)),
    )


def world_block():
    ground = float(C.terrain_height(np.array([C.LIGHTHOUSE[0]]), np.array([C.LIGHTHOUSE[1]]))[0][0])
    H = 17.0
    top = ground + H
    lr0 = top + 0.3
    x0, x1, y0, y1, n = -160.0, 360.0, -40.0, 460.0, 256
    xs, ys = np.linspace(x0, x1, n), np.linspace(y0, y1, n)
    X, Y = np.meshgrid(xs, ys, indexing="xy")             # row j = y, column i = x
    Z, S = C.terrain_height(X.ravel(), Y.ravel())
    return dict(
        axes=dict(up="+Z", units="metres", handedness="right", sea_level_z=0.0,
                  note="Blender world: X east, Y north (out toward the headland), Z up. "
                       "three.js (Y-up): x3 = x, y3 = z, z3 = -y."),
        fps=FPS, frames=336, duration_s=336 / FPS,
        lighthouse=dict(base_xy=v3(C.LIGHTHOUSE), ground_z=round(ground, 4), tower_height=H,
                        tower_bottom_z=round(ground - 1.0, 4), tower_top_z=round(top, 4),
                        radius_bottom=2.6, radius_top=1.7,
                        radius_formula="R(z) = 2.6 - 0.9*(z/17) + 0.02*cos(8*theta), z above ground",
                        plinth=dict(radius=3.3, height=1.6, centre_z=round(ground + 0.1, 4)),
                        red_band_z=[round(ground + 9.6, 3), round(ground + 12.6, 3)],
                        red_band_above_ground=[9.6, 12.6],
                        gallery_deck=dict(radius=2.75, z=round(top + 0.15, 4), thickness=0.3),
                        lantern_room=dict(radius=1.6, bottom_z=round(lr0, 4), height=2.4),
                        lens=dict(radius=0.75, height=1.5, centre_z=round(lr0 + 1.2, 4)),
                        lamp_position=v3([C.LIGHTHOUSE[0], C.LIGHTHOUSE[1], lr0 + 1.2]),
                        dome_top_z=round(lr0 + 3.75, 4), vent_ball=dict(radius=0.25, z=round(lr0 + 3.85, 4)),
                        windows_height_above_ground_and_angle_rad=[[0.0, -1.6], [5.5, -1.3], [10.8, -1.9],
                                                                   [14.0, -1.45]],
                        colours=dict(storm_white=[0.46, 0.47, 0.49], dawn_white=[0.78, 0.76, 0.70],
                                     red_band=[0.34, 0.07, 0.05], iron_storm=[0.03, 0.035, 0.035],
                                     iron_dawn=[0.05, 0.05, 0.05])),
        terrain=dict(grid=dict(origin_xy=[x0, y0], cell_size=[(x1 - x0) / (n - 1), (y1 - y0) / (n - 1)],
                               nx=n, ny=n, layout="heights[j][i] at x = x0 + i*dx, y = y0 + j*dy",
                               heights=np.round(Z.reshape(n, n), 3).tolist()),
                     coast_polyline_xy=C.COAST.tolist(),
                     params=dict(plateau=C.PLATEAU, hill=float(C.HILL), headland=float(C.HEADLAND)),
                     note="Heights from lib/coast.py terrain_height (fbm noise, not portable as a formula). "
                          "The rendered land also has a rock displacement modifier (about +-1 m) on cliff faces "
                          "and sits on mesh Land, x -160..360, y -40..460."),
        jetty_root_xy=v3(C.JETTY_ROOT),
        far_sea_plane_z=-15.0,
    )


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    o = dict(kv.split("=", 1) for kv in argv if "=" in kv)
    shots = o.get("shots", ",".join(SHOTS)).split(",")
    path = os.path.abspath(o.get("out", os.path.join(ROOT, "out", "timeline.json")))
    data = {}
    if os.path.exists(path) and o.get("shots"):
        data = json.load(open(path))                       # partial re-export: keep other shots
    data.setdefault("shots", {})
    frames = {fr["frame"]: fr for fr in data.get("frames", [])}
    for shot in shots:
        tb = time.time()
        g, sh = build(shot)
        sc = bpy.context.scene
        data["shots"][shot] = shot_static(shot, g, sc)
        f0, f1 = SHOTS[shot][0], SHOTS[shot][1]
        for f in range(f0, f1 + 1):
            frames[f] = frame_record(shot, sh, f, sc)
        print(f"[export] {shot}: frames {f0}-{f1} in {time.time() - tb:.1f}s", flush=True)
    data["world"] = world_block()           # after a build: the shot scripts set the terrain globals
    tw = bpy.data.objects.get("Tower")
    if tw is not None:
        zmin = min((tw.matrix_world @ v.co).z for v in tw.data.vertices)
        print(f"[export] check: tower foot z {zmin:.3f} vs world {data['world']['lighthouse']['tower_bottom_z']}")
    data["frames"] = [frames[k] for k in sorted(frames)]
    data["generated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(jsonable(data), fh, separators=(",", ":"))
    os.replace(tmp, path)
    print(f"[export] wrote {path} ({len(data['frames'])} frames, {os.path.getsize(path) / 1e6:.1f} MB)")


main()
