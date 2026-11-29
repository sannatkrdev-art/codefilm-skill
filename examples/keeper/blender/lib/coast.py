"""The Keeper's world: cliff terrain, headland, sea, lighthouse, jetty, boat.

World units are metres, sea level z = 0, +y is out toward the headland.
Everything is a pure function of parameters (and `t`, seconds, where things move).
"""
import math
import numpy as np
import bpy

from . import geo, nodes

PLATEAU = 38.0
HILL = 9.0          # rise under the storm camera
HEADLAND = -5.0     # height change of the lighthouse headland
# cliff edge, walking with the land on the RIGHT-hand side
COAST = np.array([
    (-60, -80), (-30, -40), (-14, -10), (-9, 20), (-2, 60), (8, 105), (20, 150),
    (28, 190), (30, 225), (36, 252), (48, 272), (64, 280), (78, 272), (86, 256),
    (96, 238), (118, 226), (150, 222), (210, 230), (300, 250)], float)
LIGHTHOUSE = np.array([60.0, 262.0])
JETTY_ROOT = np.array([83.0, 240.0])        # at the foot of the headland, sheltered side


# ------------------------------------------------------------------ geometry utils
def coast_signed_distance(x, y, coast=COAST):
    """Distance to the coast polyline, + inland (right of the path), - seaward."""
    P = np.stack([x, y], -1)[..., None, :]
    A = coast[:-1][None]
    B = coast[1:][None]
    AB = B - A
    t = np.clip(np.sum((P - A) * AB, -1) / np.sum(AB * AB, -1), 0, 1)
    C = A + t[..., None] * AB
    d = np.linalg.norm(P - C, axis=-1)
    i = np.argmin(d, -1)
    dmin = np.take_along_axis(d, i[..., None], -1)[..., 0]
    ABi = np.take(AB[0], i, axis=0)
    APi = (P[..., 0, :] - np.take(A[0], i, axis=0))
    cross = ABi[..., 0] * APi[..., 1] - ABi[..., 1] * APi[..., 0]
    return np.where(cross < 0, dmin, -dmin)      # right-hand side => cross < 0


def terrain_height(x, y, seed=1):
    s0 = coast_signed_distance(x, y)
    # ragged edge: bays, buttresses and small notches at several scales
    s = s0 + 5.0 * geo.fbm(np.stack([x * 0.022, y * 0.022, np.zeros_like(x)], -1), 4, seed) \
        + 1.6 * geo.fbm(np.stack([x * 0.12, y * 0.12, np.ones_like(x)], -1), 3, seed + 3) \
        + 0.5 * geo.fbm(np.stack([x * 0.6, y * 0.6, np.full_like(x, 7)], -1), 2, seed + 8)
    top = PLATEAU + 2.5 * geo.fbm(np.stack([x * 0.015, y * 0.015, np.full_like(x, 2)], -1), 4, seed + 5) \
        + 0.8 * geo.fbm(np.stack([x * 0.08, y * 0.08, np.full_like(x, 3)], -1), 3, seed + 6) \
        + 0.04 * np.clip(s, 0, 200) \
        + HILL * np.exp(-((x + 5) ** 2 + (y - 5) ** 2) / 45.0 ** 2) \
        + HEADLAND * np.exp(-((x - 60) ** 2 + (y - 262) ** 2) / 45.0 ** 2)
    # face profile as a fraction of the local height: talus, stepped strata ledges, lip
    sf = np.array([-40, -14, -7, -2.5, 0.0, 0.5, 0.9, 1.6, 1.9, 2.6, 2.9, 3.6, 4.2, 6.0])
    zf = np.array([-0.32, -0.16, -0.04, 0.04, 0.10, 0.30, 0.34, 0.52, 0.56, 0.76, 0.80, 0.93, 0.97, 1.0])
    frac = np.interp(s, sf, zf)
    z = np.where(frac > 0, frac * top, frac * PLATEAU)
    z = np.where(s > 6.0, top, z)
    # boulders at the foot
    talus = geo.smoothstep(-12, -3, s) * geo.smoothstep(1.0, -1.0, s)
    rocks = np.maximum(0, geo.fbm(np.stack([x * 0.35, y * 0.35, np.full_like(x, 4)], -1), 3, seed + 9))
    z = z + talus * rocks * 5.0
    return z, s


def terrain_mesh(name, x0, x1, y0, y1, step, material=None, seed=1):
    xs = np.arange(x0, x1 + 1e-6, step)
    ys = np.arange(y0, y1 + 1e-6, step)
    X, Y = np.meshgrid(xs, ys)
    Z, S = terrain_height(X, Y, seed)
    P = np.stack([X, Y, Z], -1)
    ob = geo.grid_mesh(name, P, attrs={"inland": S, "height": Z}, material=material)
    # vertex group: how steep the ground is (1 on cliff faces), for rock-only displacement
    gy, gx = np.gradient(Z, step)
    steep = np.clip((np.hypot(gx, gy) - 0.8) / 1.5, 0, 1).ravel()
    vg = ob.vertex_groups.new(name="steep")
    for w in np.unique(np.round(steep, 2)):
        idx = np.where(np.round(steep, 2) == w)[0].tolist()
        if w > 0 and idx:
            vg.add(idx, float(w), "REPLACE")
    return ob


def rock_displace(ob, strength=0.9, scale=1.6, fine=0.35):
    """Break the smooth heightfield cliff into blocky rock (only where the group 'steep' is)."""
    t1 = bpy.data.textures.new(ob.name + "_rk1", "VORONOI")
    t1.noise_scale = scale
    t1.distance_metric = "DISTANCE"
    m1 = ob.modifiers.new("rock1", "DISPLACE")
    m1.texture = t1
    m1.strength = strength
    m1.vertex_group = "steep"
    m1.texture_coords = "GLOBAL"
    t2 = bpy.data.textures.new(ob.name + "_rk2", "CLOUDS")
    t2.noise_scale = fine
    t2.noise_depth = 4
    m2 = ob.modifiers.new("rock2", "DISPLACE")
    m2.texture = t2
    m2.strength = strength * 0.4
    m2.vertex_group = "steep"
    m2.texture_coords = "GLOBAL"


# ------------------------------------------------------------------ materials
def rock_turf(name="Land", wet=0.6, dawn=False, dark=1.0):
    """One material for the whole land: turf on the flats, strata rock on steep faces,
    lichen and moss, wet darkening, salt-white near the sea."""
    m, t = nodes.new_material(name)
    co = t.coord("Object")
    _, _, nz = t.sep(t.geometry("Normal"))
    steep = t.smoothstep(nz, 0.80, 0.60)                  # 1 on the cliff faces
    h = t.attr("height")
    x, y, z = t.sep(co)
    # strata: near-horizontal bedding (sawtooth ledges), gently warped; vertical joints
    warp = t.noise(co, scale=0.03, detail=2)
    zw = t.add(z, t.mul(t.sub(warp, 0.5), 3.0))
    band = t.wave(t.comb(x, y, zw), scale=0.16, dist=0.8, detail=2, direction="Z", profile="SAW", out="Fac")
    band2 = t.wave(t.comb(x, y, zw), scale=0.9, dist=1.2, detail=3, direction="Z", profile="SAW", out="Fac")
    bed_id = t.noise(t.comb(0.0, 0.0, t.mul(zw, 0.9)), scale=1.0, detail=0)
    cracks = t.voronoi(t.mapping(co, scale=(1.0, 1.0, 0.22)), scale=0.7, feature="DISTANCE_TO_EDGE")
    rock_col = t.ramp(bed_id, [(0.2, (0.22, 0.15, 0.09)), (0.4, (0.36, 0.27, 0.16)),
                               (0.55, (0.28, 0.25, 0.22)), (0.7, (0.42, 0.33, 0.20)),
                               (0.85, (0.20, 0.17, 0.14))])
    rock_col = t.mix(t.mul(t.noise(co, scale=1.5, detail=6), 0.5), rock_col,
                     (0.18, 0.14, 0.11))
    crack_m = t.mul(t.smoothstep(cracks, 0.04, 0.0), steep)
    lichen_n = t.noise(co, scale=0.9, detail=5)
    lichen = t.mul(t.smoothstep(lichen_n, 0.58, 0.68), t.smoothstep(h, 6.0, 14.0))
    rock_col = t.mix(t.mul(lichen, 0.7), rock_col, (0.42, 0.40, 0.30) if not dawn else (0.55, 0.50, 0.30))
    moss = t.mul(t.smoothstep(t.noise(co, scale=0.5, detail=4), 0.55, 0.7), t.sub(1.0, steep))
    rock_col = t.mix(t.mul(moss, 0.6), rock_col, (0.10, 0.14, 0.05))
    rock_col = t.mix(t.mul(crack_m, 0.8), rock_col, (0.02, 0.02, 0.02))
    # salt/wet near sea level
    low = t.smoothstep(h, 4.0, 0.5)
    rock_col = t.mix(t.mul(low, 0.5), rock_col, (0.03, 0.035, 0.035))
    # turf
    tn = t.noise(co, scale=0.35, detail=6)
    comb = t.noise(t.mapping(co, rot=(0, 0, 0.7), scale=(8.0, 0.6, 1.0)), scale=1.0, detail=6, rough=0.7)
    tus = t.voronoi(co, scale=1.6, feature="F1")
    turf = t.ramp(t.add(t.mul(tn, 0.5), t.mul(comb, 0.5)),
                  [(0.3, (0.012, 0.02, 0.008)), (0.5, (0.03, 0.05, 0.016)),
                   (0.7, (0.06, 0.075, 0.03)), (0.85, (0.11, 0.10, 0.05))])
    turf = t.mix(t.mul(t.smoothstep(tus, 0.15, 0.45), 0.5), turf, (0.015, 0.025, 0.01))
    dry = t.smoothstep(t.noise(co, scale=0.08, detail=3), 0.55, 0.7)
    turf = t.mix(t.mul(dry, 0.6), turf, (0.20, 0.17, 0.08))
    col = t.mix(steep, turf, rock_col)
    col = t.mul(col, dark) if False else t.mix(1.0 - dark, col, (0.0, 0.0, 0.0))
    rough = t.mixf(t.add(t.mul(steep, wet), t.mul(low, 0.5)), 0.85, 0.35)
    hgt = t.add(t.mul(band2, 0.5), t.mul(t.noise(co, scale=3.0, detail=4), 0.6))
    hgt = t.add(hgt, t.mul(t.mul(t.sub(1.0, steep), t.add(comb, t.mul(t.sub(1.0, tus), 0.8))), 1.2))
    hgt = t.sub(hgt, t.mul(crack_m, 0.8))
    hgt = t.add(hgt, t.mul(steep, t.add(t.mul(band, 2.0), t.mul(band2, 0.6))))
    hgt = t.sub(hgt, t.mul(crack_m, 1.5))
    nrm = t.bump(hgt, strength=1.0, distance=0.4)
    t.out(t.principled(base_color=col, roughness=rough, normal=nrm, spec=0.4))
    return m


def sea_material(name="Sea", deep=(0.004, 0.018, 0.022), crest=(0.03, 0.12, 0.11), foam=1.0,
                 rough=0.06, ripple=0.4, cap_lo=0.9, foam_col=(0.55, 0.58, 0.58)):
    m, t = nodes.new_material(name)
    co = t.coord("Object")
    _, _, zz = t.sep(co)
    fa = t.attr("foam")
    # crests a little lighter and greener (light passing through thin water)
    crest_m = t.smoothstep(zz, 0.5, 2.5)
    col = t.mix(crest_m, deep, crest)
    streak = t.noise(t.mapping(co, scale=(0.4, 1.4, 1.0)), scale=0.6, detail=6, rough=0.65)
    cap_n = t.noise(t.mapping(co, rot=(0, 0, 0.6), scale=(0.25, 1.6, 1.0)), scale=1.4, detail=8, rough=0.7)
    cap_b = t.noise(t.mapping(co, scale=(0.15, 0.15, 1.0)), scale=1.0, detail=4)
    caps = t.mul(t.smoothstep(zz, cap_lo, cap_lo + 1.4), t.smoothstep(cap_n, 0.42, 0.64))
    caps = t.mul(caps, t.smoothstep(cap_b, 0.36, 0.56))
    trail = t.mul(t.mul(t.smoothstep(streak, 0.55, 0.75), t.smoothstep(cap_b, 0.3, 0.6)), 0.7)
    foam_m = t.mul(t.math("MAXIMUM", t.math("MAXIMUM", t.smoothstep(t.add(fa, t.mul(t.sub(streak, 0.5), 0.6)), 0.35, 0.75), caps), trail), foam)
    col = t.mix(foam_m, col, foam_col)
    rip = t.noise(co, scale=2.5, detail=4)
    rip2 = t.noise(co, scale=9.0, detail=2)
    nrm = t.bump(t.add(rip, t.mul(rip2, 0.4)), strength=ripple, distance=0.08)
    bsdf = t.principled(base_color=col, roughness=t.mixf(foam_m, rough, 0.6), ior=1.333,
                        spec=0.25, normal=nrm)
    t.out(bsdf)
    return m


def sea(material, wind=18.0, t_sec=0.0, size=60.0, repeat=24, resolution=14, choppiness=1.3,
        scale=1.0, seed=3, center=(0, 300)):
    bpy.ops.mesh.primitive_plane_add(size=2)
    ob = bpy.context.active_object
    ob.name = "Ocean"
    m = ob.modifiers.new("ocean", "OCEAN")
    m.geometry_mode = "GENERATE"
    m.spatial_size = int(size)
    m.repeat_x = repeat
    m.repeat_y = repeat
    m.resolution = resolution
    m.viewport_resolution = 4
    m.wind_velocity = wind
    m.wave_scale = scale
    m.choppiness = choppiness
    m.spectrum = "PIERSON_MOSKOWITZ"
    m.wave_direction = math.radians(-35)
    m.wave_alignment = 0.0
    m.use_foam = True
    m.foam_layer_name = "foam"
    m.foam_coverage = 0.45
    m.time = t_sec
    m.random_seed = seed
    m.depth = 200
    m.use_normals = True
    ob.location = (center[0] - size * repeat / 2, center[1] - size * repeat / 2, 0)
    ob.data.materials.append(material)
    # smooth shading on the generated surface (otherwise close-up waves show facets)
    ng = bpy.data.node_groups.get("ShadeSmooth")
    if ng is None:
        ng = bpy.data.node_groups.new("ShadeSmooth", "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        gi = ng.nodes.new("NodeGroupInput")
        go = ng.nodes.new("NodeGroupOutput")
        ss = ng.nodes.new("GeometryNodeSetShadeSmooth")
        ng.links.new(gi.outputs[0], ss.inputs["Geometry"])
        ng.links.new(ss.outputs[0], go.inputs[0])
    gm = ob.modifiers.new("smooth", "NODES")
    gm.node_group = ng
    return ob


def far_sea_material(name="FarSea", deep=(0.003, 0.012, 0.016), rough=0.18, ripple=1.0):
    m, t = nodes.new_material(name)
    co = t.coord("Object")
    sw = t.noise(t.mapping(co, scale=(0.02, 0.05, 1.0)), scale=1.0, detail=8, rough=0.65)
    rip = t.noise(t.mapping(co, scale=(0.3, 0.6, 1.0)), scale=1.0, detail=6)
    h = t.add(t.mul(sw, 1.0), t.mul(rip, 0.4))
    nrm = t.bump(h, strength=ripple, distance=2.0)
    whitecap = t.mul(t.smoothstep(t.noise(t.mapping(co, scale=(0.08, 0.2, 1.0)), scale=1.0, detail=6), 0.68, 0.78), 0.6)
    col = t.mix(whitecap, deep, (0.35, 0.38, 0.38))
    t.out(t.principled(base_color=col, roughness=t.mixf(whitecap, rough, 0.7), ior=1.333, normal=nrm,
                       spec=0.25))
    return m


def far_sea(material, z=-15.0):
    """A huge flat plane to the horizon around the ocean tile (shader ripples only)."""
    bpy.ops.mesh.primitive_plane_add(size=60000, location=(0, 0, z - 0.4))
    ob = bpy.context.active_object
    ob.name = "FarSea"
    ob.data.materials.append(material)
    return ob


# ------------------------------------------------------------------ lighthouse
def lighthouse(base_xy=LIGHTHOUSE, ground=None, lamp_on=True, lamp_strength=60.0, dawn=False):
    """Tapered white tower with a red band, gallery and railing, glass lantern room with a
    glowing lens, dome cap. Returns dict of objects and the lamp position."""
    if ground is None:
        ground = float(terrain_height(np.array([base_xy[0]]), np.array([base_xy[1]]))[0][0])
    bx, by = base_xy
    H = 17.0
    objs = {}
    paint, t = nodes.new_material("TowerPaint")
    co = t.coord("Object")
    x, y, z = t.sep(co)
    rel = t.sub(z, ground)
    # rust/rain streaks running down from the gallery, grime at the base
    streak = t.noise(t.mapping(co, scale=(9.0, 9.0, 0.15)), scale=1.0, detail=5)
    st_m = t.mul(t.smoothstep(streak, 0.45, 0.72), t.smoothstep(rel, 1.0, 15.0))
    white = (0.78, 0.76, 0.70) if dawn else (0.46, 0.47, 0.49)
    col = t.ramp(t.noise(co, scale=2.0, detail=5), [(0.3, (white[0] * 0.85, white[1] * 0.85, white[2] * 0.83)),
                                                     (0.7, white)])
    red = t.mul(t.smoothstep(rel, 9.6, 9.75), t.smoothstep(rel, 12.6, 12.45))
    col = t.mix(red, col, (0.34, 0.07, 0.05))
    col = t.mix(t.mul(st_m, 0.7), col, (0.36, 0.30, 0.24))
    blot = t.smoothstep(t.noise(co, scale=0.6, detail=6), 0.45, 0.7)
    col = t.mix(t.mul(blot, 0.35), col, (0.45, 0.43, 0.40))
    grime = t.smoothstep(rel, 2.5, 0.0)
    col = t.mix(t.mul(grime, 0.7), col, (0.16, 0.15, 0.13))
    peel = t.mul(t.smoothstep(t.noise(co, scale=6.0, detail=4), 0.68, 0.74), 0.8)
    col = t.mix(peel, col, (0.28, 0.27, 0.25))
    WINDOWS = ((0.0, -1.6), (5.5, -1.3), (10.8, -1.9), (14.0, -1.45))
    rough = t.mixf(peel, 0.55, 0.8)
    if not dawn:
        # storm weathering: rust bleeding down from the gallery and from under each window,
        # patchy repainting, darker wet base, glossy wet paint
        ang_p = t.math("ARCTAN2", t.sub(y, by), t.sub(x, bx))
        drip = t.noise(t.mapping(co, scale=(14.0, 14.0, 0.25)), scale=1.0, detail=6)
        rust = t.mul(t.smoothstep(rel, 12.5, 16.8), t.smoothstep(drip, 0.42, 0.62))
        for zz, ang in WINDOWS[1:]:
            da = t.math("ABSOLUTE", t.sub(ang_p, ang))
            under = t.mul(t.smoothstep(da, 0.16, 0.05),
                          t.mul(t.smoothstep(rel, zz - 3.2, zz - 0.2), t.smoothstep(rel, zz + 0.4, zz + 0.1)))
            rust = t.math("MAXIMUM", rust, t.mul(under, t.smoothstep(drip, 0.35, 0.6)))
        col = t.mix(t.mul(rust, 0.85), col, (0.30, 0.13, 0.05))
        patch = t.smoothstep(t.noise(co, scale=1.2, detail=3), 0.55, 0.62)
        col = t.mix(t.mul(patch, 0.25), col, (white[0] * 1.15, white[1] * 1.15, white[2] * 1.15))
        wetb = t.smoothstep(rel, 3.5, 0.0)
        col = t.mix(t.mul(wetb, 0.5), col, (0.08, 0.08, 0.075))
        rough = t.mixf(t.add(peel, t.mul(rust, 0.6)), 0.22, 0.7)
    t.out(t.principled(base_color=col, roughness=rough, coat_weight=0.0 if dawn else 0.35,
                       coat_roughness=0.08,
                       normal=t.bump(t.add(t.noise(co, scale=30, detail=3), t.mul(peel, 0.8)), 0.3, 0.02)))
    # tower: tapered, slightly octagonal-rounded
    zs = np.linspace(0, H, 60)
    th = np.linspace(0, 2 * np.pi, 96, endpoint=False)
    Z, TH = np.meshgrid(zs, th, indexing="ij")
    R = 2.6 - 0.9 * (Z / H) + 0.02 * np.cos(8 * TH)
    P = np.stack([bx + R * np.cos(TH), by + R * np.sin(TH), ground - 1.0 + Z * (H + 1) / H], -1)
    objs["tower"] = geo.grid_mesh("Tower", P, wrap_u=True, material=paint)
    # plinth
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=3.3, depth=1.6, location=(bx, by, ground + 0.1))
    objs["plinth"] = bpy.context.active_object
    objs["plinth"].data.materials.append(paint)
    top = ground + H
    dark, td = nodes.new_material("IronDark")
    td.out(td.principled(base_color=(0.03, 0.035, 0.035) if not dawn else (0.05, 0.05, 0.05),
                         roughness=0.45, metallic=0.6))
    # gallery deck
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=2.75, depth=0.3, location=(bx, by, top + 0.15))
    objs["gallery"] = bpy.context.active_object
    objs["gallery"].data.materials.append(dark)
    # railing posts + rails
    rail = []
    for k in range(28):
        a = 2 * np.pi * k / 28
        p0 = np.array([bx + 2.6 * np.cos(a), by + 2.6 * np.sin(a), top + 0.3])
        rail.append(geo.tube_along(f"Post{k}", np.stack([p0, p0 + [0, 0, 1.05]]), 0.025, sides=6, material=dark))
    for hz in (0.65, 1.35):
        ring = np.stack([bx + 2.6 * np.cos(th), by + 2.6 * np.sin(th), np.full_like(th, top + hz)], 1)
        ring = np.concatenate([ring, ring[:1]])
        rail.append(geo.tube_along(f"Rail{hz}", ring, 0.03, sides=6, material=dark))
    # lantern room: glazing bars + glass cylinder + lens
    lr0 = top + 0.3
    glass, tg = nodes.new_material("LanternGlass")
    tg.out(tg.principled(base_color=(0.9, 0.95, 1.0), roughness=0.05, transmission_weight=1.0, ior=1.45))
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1.6, depth=2.4, location=(bx, by, lr0 + 1.2))
    objs["glass"] = bpy.context.active_object
    objs["glass"].data.materials.append(glass)
    objs["glass"].visible_shadow = False
    for k in range(12):
        a = 2 * np.pi * k / 12
        p0 = np.array([bx + 1.62 * np.cos(a), by + 1.62 * np.sin(a), lr0])
        geo.tube_along(f"Bar{k}", np.stack([p0, p0 + [0, 0, 2.4]]), 0.035, sides=6, material=dark)
    # dome roof + vent ball
    u = np.linspace(0, np.pi / 2, 20)
    U, TH2 = np.meshgrid(u, th, indexing="ij")
    Pd = np.stack([bx + 1.85 * np.cos(U) * np.cos(TH2), by + 1.85 * np.cos(U) * np.sin(TH2),
                   lr0 + 2.45 + 1.3 * np.sin(U)], -1)
    objs["dome"] = geo.grid_mesh("Dome", Pd, wrap_u=True, material=dark)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.25, location=(bx, by, lr0 + 3.85))
    bpy.context.active_object.data.materials.append(dark)
    # lens: glowing barrel inside the glass
    lens_m, tl = nodes.new_material("Lens")
    lz = t  # noqa
    if lamp_on:
        rings = tl.wave(tl.coord("Object"), scale=6.0, direction="Z", out="Fac")
        e = tl.node("ShaderNodeEmission", {"Color": (1.0, 0.62, 0.28),
                                           "Strength": tl.maprange(rings, 0, 1, lamp_strength * 0.6, lamp_strength)})
        tl.out(e)
    else:
        tl.out(tl.principled(base_color=(0.6, 0.6, 0.55), roughness=0.05, transmission_weight=0.8))
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.75, depth=1.5, location=(bx, by, lr0 + 1.2))
    objs["lens"] = bpy.context.active_object
    objs["lens"].data.materials.append(lens_m)
    objs["lens"].visible_shadow = False
    # door + windows: dark recessed rectangles on the tower (small boxes)
    win, tw = nodes.new_material("Window")
    tw.out(tw.principled(base_color=(0.02, 0.02, 0.025), roughness=0.2))
    frame_m, tfm = nodes.new_material("WindowFrame")
    tfm.out(tfm.principled(base_color=(0.10, 0.12, 0.11) if not dawn else (0.55, 0.55, 0.52), roughness=0.4))
    glass_m, tgl = nodes.new_material("WindowGlass")
    tgl.out(tgl.principled(base_color=(0.01, 0.012, 0.015), roughness=0.05, spec=0.8))

    def box(cx, cy, cz, sx, sy, sz, a, mat, name):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(cx, cy, cz))
        o = bpy.context.active_object
        o.name = name
        o.scale = (sx, sy, sz)
        o.rotation_euler = (0, 0, a)
        o.data.materials.append(mat)
        return o
    for k, (zz, ang) in enumerate(WINDOWS):
        rr = 2.6 - 0.9 * ((zz + 1) / H)
        hgt = 2.0 if zz == 0 else 0.9
        wid = 0.85 if zz == 0 else 0.45
        cz = ground + zz + hgt / 2 + 0.2
        ca, sa = np.cos(ang), np.sin(ang)
        # recessed dark glass (sits 6 cm inside the wall), a painted frame, a sill below
        box(bx + (rr - 0.06) * ca, by + (rr - 0.06) * sa, cz, 0.12, wid, hgt, ang, glass_m, f"WinGlass{k}")
        fr = rr + 0.015
        for (dy, dz, sy, sz) in ((0, hgt / 2 + 0.04, wid + 0.16, 0.08), (0, -hgt / 2 - 0.04, wid + 0.16, 0.08),
                                 (wid / 2 + 0.04, 0, 0.08, hgt + 0.16), (-wid / 2 - 0.04, 0, 0.08, hgt + 0.16)):
            px = bx + fr * ca - dy * sa
            py = by + fr * sa + dy * ca
            box(px, py, cz + dz, 0.07, sy, sz, ang, frame_m, f"WinFrame{k}")
        box(bx + (rr + 0.06) * ca, by + (rr + 0.06) * sa, cz - hgt / 2 - 0.1, 0.16, wid + 0.25, 0.06, ang,
            frame_m, f"WinSill{k}")
    lamp_pos = np.array([bx, by, lr0 + 1.2])
    return objs, lamp_pos


# ------------------------------------------------------------------ boat, jetty
def small_boat(pos, heading=0.0, lantern=True, lantern_strength=30.0, scale=1.0, sail=True,
               name="Boat", mast=True, lantern_size=0.14):
    """A simple clinker-ish open boat: hull from a lofted section, mast, furled sail, lantern."""
    L, B, D = 5.5 * scale, 1.9 * scale, 0.8 * scale
    us = np.linspace(-1, 1, 40)
    vs = np.linspace(0, 1, 14)
    U, V = np.meshgrid(us, vs, indexing="ij")
    half = B / 2 * (1 - np.abs(U) ** 2.2) ** 0.8
    ang = V * np.pi                                   # 0..pi around the bottom
    X = U * L / 2
    Y = -np.cos(ang) * half
    Z = -np.sin(ang) * D * (1 - 0.3 * np.abs(U) ** 3) + D * 0.35 * U ** 2   # sheer rises at the ends
    c, s = math.cos(heading), math.sin(heading)
    P = np.stack([pos[0] + c * X - s * Y, pos[1] + s * X + c * Y, pos[2] + Z + 0.35 * scale], -1)
    hull_m, th = nodes.new_material(name + "Hull")
    co = th.coord("Object")
    _, _, zz = th.sep(co)
    plank = th.wave(co, scale=4.0 / scale, direction="Z", out="Fac")
    col = th.ramp(th.noise(co, scale=3.0, detail=4), [(0.3, (0.10, 0.07, 0.05)), (0.7, (0.18, 0.12, 0.07))])
    col = th.mix(th.smoothstep(zz, pos[2] + 0.05, pos[2] + 0.2), (0.15, 0.03, 0.025), col)   # red bottom paint
    th.out(th.principled(base_color=col, roughness=0.6, normal=th.bump(plank, 0.3, 0.02)))
    hull = geo.grid_mesh(name, P, material=hull_m)
    geo.add_modifier(hull, "SOLIDIFY", thickness=0.04 * scale, offset=1.0)
    objs = [hull]
    wood = hull_m
    if mast:
        mp = np.array([pos[0] + c * L * 0.18, pos[1] + s * L * 0.18, pos[2] + 0.1])
        objs.append(geo.tube_along(name + "Mast", np.stack([mp, mp + [0, 0, 4.2 * scale]]), 0.05 * scale,
                                   sides=8, material=wood))
        if sail:
            sail_m, ts = nodes.new_material(name + "Sail")
            ts.out(ts.principled(base_color=(0.55, 0.45, 0.33), roughness=0.9, sheen_weight=0.5))
            # furled sail: a lumpy roll along a boom
            bp = mp + [0, 0, 1.1 * scale]
            b1 = bp + np.array([-c * L * 0.5, -s * L * 0.5, 0.25 * scale])
            path = np.stack([bp + (b1 - bp) * k for k in np.linspace(0, 1, 30)])
            rad = 0.13 * scale * (1 + 0.25 * np.sin(np.linspace(0, 18, 30))) * (1 - 0.5 * np.linspace(0, 1, 30))
            objs.append(geo.tube_along(name + "Sail", path, rad, sides=10, material=sail_m))
    if lantern:
        lp = np.array([pos[0] - c * L * 0.3, pos[1] - s * L * 0.3, pos[2] + 1.3 * scale])
        lm, tl = nodes.new_material(name + "Lantern")
        tl.out(tl.node("ShaderNodeEmission", {"Color": (1.0, 0.45, 0.12), "Strength": lantern_strength}))
        bpy.ops.mesh.primitive_uv_sphere_add(radius=lantern_size * scale, location=tuple(lp))
        lo = bpy.context.active_object
        lo.data.materials.append(lm)
        ld = bpy.data.lights.new(name + "LanternLight", "POINT")
        ld.energy = lantern_strength * 1.5
        ld.color = (1.0, 0.6, 0.25)
        ld.shadow_soft_size = 0.1
        lob = bpy.data.objects.new(name + "LanternLight", ld)
        bpy.context.scene.collection.objects.link(lob)
        lob.location = tuple(lp + [0, 0, 0.01])
        objs += [lo, lob]
    return objs


def jetty(root=JETTY_ROOT, direction=(-0.55, 0.83), length=26.0, width=3.2, material=None):
    """Stone jetty: a long block with a rough top and stepped edges, from the shore out."""
    d = np.asarray(direction, float)
    d /= np.linalg.norm(d)
    n = np.array([-d[1], d[0]])
    us = np.linspace(0, length, 140)
    vs = np.linspace(-width / 2, width / 2, 20)
    U, V = np.meshgrid(us, vs, indexing="ij")
    X = root[0] + d[0] * U + n[0] * V
    Y = root[1] + d[1] * U + n[1] * V
    edge = np.abs(V) / (width / 2)
    Z = 1.6 + 0.06 * geo.fbm(np.stack([X * 2, Y * 2, X * 0], -1), 3, 2) - 2.4 * geo.smoothstep(0.85, 1.0, edge)
    P = np.stack([X, Y, Z], -1)
    ob = geo.grid_mesh("Jetty", P, material=material)
    geo.add_modifier(ob, "SOLIDIFY", thickness=3.0, offset=-1.0)
    return ob, root + d * (length - 4) + n * (width / 2 + 1.6)


def stone_material(name="JettyStone"):
    m, t = nodes.new_material(name)
    co = t.coord("Object")
    blocks = t.voronoi(t.mapping(co, scale=(1.0, 1.0, 1.6)), scale=1.4, feature="DISTANCE_TO_EDGE")
    joint = t.smoothstep(blocks, 0.06, 0.0)
    col = t.ramp(t.noise(co, scale=3, detail=5), [(0.3, (0.13, 0.12, 0.11)), (0.7, (0.25, 0.23, 0.20))])
    col = t.mix(t.mul(joint, 0.8), col, (0.03, 0.03, 0.03))
    _, _, z = t.sep(co)
    wet = t.smoothstep(z, 0.9, 0.2)
    col = t.mix(t.mul(wet, 0.6), col, (0.04, 0.05, 0.04))
    t.out(t.principled(base_color=col, roughness=t.mixf(wet, 0.8, 0.25),
                       normal=t.bump(t.sub(t.noise(co, scale=8, detail=4), joint), 0.5, 0.05)))
    return m


def _shade_smooth_modifier(ob):
    ng = bpy.data.node_groups.get("ShadeSmooth")
    if ng is None:
        ng = bpy.data.node_groups.new("ShadeSmooth", "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        gi = ng.nodes.new("NodeGroupInput")
        go = ng.nodes.new("NodeGroupOutput")
        ss = ng.nodes.new("GeometryNodeSetShadeSmooth")
        ng.links.new(gi.outputs[0], ss.inputs["Geometry"])
        ng.links.new(ss.outputs[0], go.inputs[0])
    gm = ob.modifiers.new("smooth", "NODES")
    gm.node_group = ng


def sea_view_grid(material, cam, view_az_deg, half_deg=40.0, r0=0.8, r1=7000.0, nr=900, na=700,
                  wind=18.0, size=320, resolution=16, choppiness=0.85, scale=3.0, t_sec=0.0, seed=3,
                  chop_size=36, chop_res=13, chop_wind=11.0, chop_scale=2.2, chop_chop=1.4):
    """A camera-centred polar grid (dense near the lens, coarse far away) displaced by the Ocean
    modifier: fine, unfaceted water close to a low camera, out to the horizon."""
    r = r0 * (r1 / r0) ** np.linspace(0, 1, nr)
    a = np.radians(view_az_deg) + np.radians(half_deg) * np.linspace(-1, 1, na)
    R, Aa = np.meshgrid(r, a, indexing="ij")
    P = np.stack([cam[0] + R * np.sin(Aa), cam[1] + R * np.cos(Aa), np.zeros_like(R)], -1)
    ob = geo.grid_mesh("Ocean", P, material=material, attrs={"sea_r": R})
    m = ob.modifiers.new("ocean", "OCEAN")
    m.geometry_mode = "DISPLACE"
    m.spatial_size = int(size)
    m.resolution = resolution
    m.viewport_resolution = 4
    m.wind_velocity = wind
    m.wave_scale = scale
    m.choppiness = choppiness
    m.spectrum = "JONSWAP"
    m.wave_direction = math.radians(view_az_deg + 160.0)
    m.wave_alignment = 0.35
    m.use_normals = True
    m.time = t_sec
    m.random_seed = seed
    m.depth = 200
    # a second, short-wavelength sea riding on the swell: wind chop
    m2 = ob.modifiers.new("chop", "OCEAN")
    m2.geometry_mode = "DISPLACE"
    m2.spatial_size = int(chop_size)
    m2.resolution = int(chop_res)
    m2.viewport_resolution = 4
    m2.wind_velocity = chop_wind
    m2.wave_scale = chop_scale
    m2.choppiness = chop_chop
    m2.spectrum = "PIERSON_MOSKOWITZ"
    m2.wave_direction = math.radians(view_az_deg + 150.0)
    m2.wave_alignment = 0.1
    m2.use_normals = True
    m2.time = t_sec
    m2.random_seed = seed + 7
    _shade_smooth_modifier(ob)
    return ob


def sea_close_material(name="SeaClose", deep=(0.006, 0.013, 0.022), crest=(0.02, 0.04, 0.06)):
    """Storm water seen up close: dark teal body, green translucence where crests thin,
    Fresnel sky reflection, fine wind ripples, soft noise-broken foam streaks on crests."""
    m, t = nodes.new_material(name)
    co = t.coord("Object")
    x, y, zz = t.sep(co)
    crest_m = t.smoothstep(zz, 0.6, 2.6)
    col = t.mix(crest_m, deep, crest)
    # foam: streaks combed along the wind, only on and just behind crests, broken by noise
    streak = t.noise(t.mapping(co, rot=(0, 0, 0.5), scale=(0.25, 1.8, 1.0)), scale=1.2, detail=8, rough=0.7)
    blot = t.noise(co, scale=0.35, detail=6)
    foam = t.mul(t.smoothstep(zz, 1.6, 3.0), t.smoothstep(t.add(streak, t.mul(blot, 0.4)), 0.66, 0.92))
    lace = t.voronoi(t.mapping(co, scale=(1.0, 1.0, 1.0)), scale=3.0, feature="DISTANCE_TO_EDGE")
    foam = t.mul(foam, t.add(0.45, t.mul(t.smoothstep(lace, 0.0, 0.08), 0.55)))
    col = t.mix(t.mul(foam, 0.6), col, (0.55, 0.60, 0.62))
    # fine wind ripples on top of the displaced swell
    rip = t.noise(t.mapping(co, rot=(0, 0, 0.4), scale=(1.0, 2.5, 1.0)), scale=0.9, detail=8, rough=0.6)
    rip2 = t.noise(co, scale=14.0, detail=3)
    rip3 = t.noise(co, scale=40.0, detail=2)
    nrm = t.bump(t.add(t.add(rip, t.mul(rip2, 0.4)), t.mul(rip3, 0.2)), strength=0.9, distance=0.25)
    bsdf = t.principled(base_color=col, roughness=t.mixf(foam, 0.03, 0.6), ior=1.333, spec=0.5,
                        normal=nrm, sss_weight=t.mul(crest_m, 0.0), sss_radius=(0.15, 0.6, 0.45),
                        sss_scale=0.25)
    t.out(bsdf)
    return m
