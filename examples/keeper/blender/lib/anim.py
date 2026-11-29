"""Motion helpers for the film. Everything is a pure function of time t (seconds)."""
import math
import numpy as np
import bpy

GRASSY = ("Grass", "NearGrass", "FarGrass", "HeadGrass", "EdgeGrass", "LensGrass", "Drops", "Dew",
          "LensDew", "Flower", "FlowerStems", "SeedStems", "SeedHeads", "SeaPinks")


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def lerp(a, b, x):
    return a + (b - a) * x


def smooth_noise(t, seed=0, freq=1.0):
    """Cheap smooth 1D noise in -1..1 from a few sines (pure function of t)."""
    rng = np.random.default_rng(seed)
    ph = rng.uniform(0, 2 * np.pi, 4)
    fr = freq * np.array([1.0, 1.7, 2.9, 4.3])
    am = np.array([0.5, 0.25, 0.15, 0.1])
    return float(np.sum(am * np.sin(2 * np.pi * fr * t + ph)))


def flash_curve(t, t0):
    """Lightning: a flash of about 0.15 s with a flicker; the pattern steps at 24 per second
    whatever the film frame rate, so it lasts the same time at 24 or 30 fps."""
    d = (t - t0) * 24.0
    seq = {0: 1.0, 1: 0.35, 2: 0.85, 3: 0.15}
    k = int(math.floor(d))
    return seq.get(k, 0.0) if d >= 0 else 0.0


def lamp_flicker(t, t_on):
    """The lamp wakes: sputters for ~0.5 s before t_on, then catches and rises to full."""
    if t < t_on - 0.55:
        return 0.0
    if t < t_on:
        k = int((t - (t_on - 0.55)) * 24)
        pattern = [0.0, 0.25, 0.0, 0.05, 0.4, 0.1, 0.0, 0.6, 0.2, 0.75, 0.3, 0.9, 0.5, 0.0]
        return pattern[k % len(pattern)]
    return min(1.0, 0.55 + 0.45 * ease((t - t_on) / 0.4))


def height_weights(ob, terrain_fn, scale=0.6, power=1.4):
    """Vertex group 'sway': 0 at the ground, 1 at about `scale` metres up (blade tips)."""
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    mw = np.array(ob.matrix_world)
    co = co @ mw[:3, :3].T + mw[:3, 3]
    z, _ = terrain_fn(co[:, 0], co[:, 1])
    w = np.clip((co[:, 2] - z) / scale, 0, 1) ** power
    q = np.round(w * 15).astype(int)
    vg = ob.vertex_groups.new(name="sway")
    for k in range(1, 16):
        idx = np.where(q == k)[0]
        if len(idx):
            vg.add(idx.tolist(), k / 15.0, "REPLACE")
    return vg


def add_wind(objects, terrain_fn, wind_dir=(-0.75, 0.6), gust=0.14, whip=0.03, gust_scale=4.0,
             whip_scale=0.35):
    """Wind as displacement: big travelling gusts + small fast tip whips. Returns the two
    texture driver empties; move them each frame with set_wind()."""
    wd = np.array([wind_dir[0], wind_dir[1]])
    wd = wd / np.linalg.norm(wd)
    eg = bpy.data.objects.new("GustField", None)
    ew = bpy.data.objects.new("WhipField", None)
    bpy.context.scene.collection.objects.link(eg)
    bpy.context.scene.collection.objects.link(ew)
    tg = bpy.data.textures.new("Gust", "CLOUDS")
    tg.noise_scale = gust_scale
    tg.noise_depth = 2
    tw = bpy.data.textures.new("Whip", "CLOUDS")
    tw.noise_scale = whip_scale
    tw.noise_depth = 1
    for ob in objects:
        if ob.type != "MESH":
            continue
        height_weights(ob, terrain_fn)
        for tex, emp, amp, nm in ((tg, eg, gust, "gust"), (tw, ew, whip, "whip")):
            for axis, comp, suffix in (("X", wd[0], "x"), ("Y", wd[1], "y")):
                m = ob.modifiers.new(f"{nm}{suffix}", "DISPLACE")
                m.texture = tex
                m.texture_coords = "OBJECT"
                m.texture_coords_object = emp
                m.direction = axis
                m.strength = amp * comp
                m.mid_level = 0.35 if nm == "gust" else 0.5
                m.vertex_group = "sway"
    return eg, ew, wd


def set_wind(eg, ew, wd, t, gust_speed=7.0, whip_speed=0.9, calm=1.0, objects=()):
    """Gusts travel downwind across the field; `calm` scales the motion (dawn < 1)."""
    p = -wd * gust_speed * t
    eg.location = (p[0], p[1], 0.0)
    # tip whip: a slow-travelling fine field (fast oscillation read as shimmer at 24 fps)
    ew.location = (math.sin(t * 2.2) * 0.08 - wd[0] * whip_speed * t, math.cos(t * 1.7) * 0.08 - wd[1] * whip_speed * t, 0.0)
    for ob in objects:
        for m in ob.modifiers:
            if m.type == "DISPLACE" and m.name[:4] in ("gust", "whip"):
                key = (ob.name, m.name)
                if key not in _BASE:
                    _BASE[key] = m.strength
                m.strength = _BASE[key] * calm


_BASE = {}


def set_emission(mat_name, strength):
    m = bpy.data.materials.get(mat_name)
    if not m:
        return
    for n in m.node_tree.nodes:
        if n.type == "EMISSION":
            s = n.inputs["Strength"]
            for l in list(s.links):
                m.node_tree.links.remove(l)
            s.default_value = strength


def set_world_value(name, v):
    w = bpy.context.scene.world
    n = w.node_tree.nodes.get(name)
    if n is not None:
        n.outputs[0].default_value = v


def set_rain(t, rain_ob, wind_vec, speed=9.0, period=3.0, visibility=1.0):
    """Streaks fall along the wind vector, wrapping every `period` metres."""
    if rain_ob is None:
        return
    d = np.asarray(wind_vec, float)
    d = d / np.linalg.norm(d)
    off = d * ((t * speed) % period)
    rain_ob.location = tuple(off)
    for m in rain_ob.data.materials:
        for n in m.node_tree.nodes:
            if n.type == "MIX_SHADER":
                if "_base" not in n.name:
                    n.name = n.name + "_base%.3f" % n.inputs[0].default_value
                b = float(n.name.split("_base")[1])
                n.inputs[0].default_value = b + (1.0 - b) * (1.0 - visibility)
    rain_ob.hide_render = visibility <= 0.01


def aim(ob, target):
    from mathutils import Vector
    ob.rotation_euler = (Vector(tuple(target)) - ob.location).to_track_quat("-Z", "Y").to_euler()
