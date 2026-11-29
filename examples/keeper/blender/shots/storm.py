"""STYLE FRAME 1 - "Storm" (bible shot 4): the beam finds the lantern.

./render.sh storm [samples] [scale%] [engine] [key=val ...]
"""
import os
import sys
import math
import time
import numpy as np

T0 = time.time()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bpy
from mathutils import Vector
from lib import core, geo, light, nodes, coast as C, skies, grass as G  # noqa

opts = globals().get("FILM_OPTS") or core.parse_args()
C.HILL = float(opts.get("hill", 2.5))
C.HEADLAND = float(opts.get("headland", 5.0))
CLAY = opts.get("clay", "0") == "1"
TSEC = float(opts.get("t", 0.0))
scene = core.clear_scene()
rng = np.random.default_rng(11)


def f(k, d):
    return float(opts.get(k, d))


# ------------------------------------------------------------------ land
land_m = C.rock_turf(wet=0.8, dark=f("land_dark", 0.2))
land = C.terrain_mesh("Land", -160, 360, -40, 460, f("tstep", 0.6), material=land_m)
geo.add_modifier(land, "SUBSURF", levels=0, render_levels=int(f("land_sub", 1)))
C.rock_displace(land, strength=f("rock_disp", 2.4), scale=f("rock_scale", 3.0), fine=0.6)

# ------------------------------------------------------------------ lighthouse
lh, LAMP = C.lighthouse(lamp_on=True, lamp_strength=f("lens", 80.0))

# ------------------------------------------------------------------ sea
def _rgb(key, dflt):
    return tuple(float(v) for v in opts[key].split(",")) if key in opts else dflt


sea_m = C.sea_material(deep=_rgb("sdeep", (0.004, 0.012, 0.018)), crest=_rgb("screst", (0.012, 0.03, 0.038)),
                       foam=f("foam", 1.0),
                       rough=f("srough", 0.09), ripple=f("ripple", 0.5), cap_lo=f("cap_lo", 0.0), foam_col=(0.38, 0.33, 0.27))
if opts.get("sea_view", "0") == "1":
    # close-up sea: a camera-centred displaced grid (built after the camera is known, below)
    ocean = None
else:
  ocean = C.sea(sea_m, wind=f("wind", 17.0), t_sec=TSEC, size=int(f("osize", 180)), repeat=int(f("rep", 12)),
              resolution=int(f("ores", 12)), choppiness=f("chop", 1.6), center=(0, 420),
              scale=f("wscale", 4.5))
if ocean is not None and f("chop2", 0) > 0:
    # short wind chop riding on the swell: breaks a low sun's reflection into a glitter path
    m2 = ocean.modifiers.new("chop", "OCEAN")
    m2.geometry_mode = "DISPLACE"
    m2.spatial_size = int(f("chop2_size", 30))
    m2.resolution = int(f("chop2_res", 12))
    m2.viewport_resolution = 4
    m2.wind_velocity = f("chop2_wind", 9.0)
    m2.wave_scale = f("chop2", 0.6)
    m2.choppiness = f("chop2_chop", 0.8)
    m2.spectrum = "PIERSON_MOSKOWITZ"
    m2.wave_direction = math.radians(-20)
    m2.wave_alignment = 0.1
    m2.use_normals = True
    m2.time = TSEC
    m2.random_seed = 11
C.far_sea(C.far_sea_material(deep=(0.003, 0.035, 0.035), ripple=f("far_rip", 1.0), rough=f("frough", 0.32)))

# foam where the swell breaks on the rocks: a thin band following the coast
foam_m, tf = nodes.new_material("ShoreFoam")
co = tf.coord("Object")
fn = tf.noise(tf.mapping(co, scale=(0.3, 0.3, 1.0)), scale=1.0, detail=8, rough=0.7)
lace = tf.voronoi(tf.mapping(co, scale=(0.6, 0.6, 1.0)), scale=1.0, feature="DISTANCE_TO_EDGE")
band = tf.attr("band")
dens = tf.mul(tf.smoothstep(fn, 0.35, 0.65), tf.smoothstep(band, 1.0, 0.0))
dens = tf.mul(dens, tf.add(0.4, tf.mul(tf.smoothstep(lace, 0.0, 0.12), 0.6)))
fsh = tf.principled(base_color=(0.55, 0.6, 0.62), roughness=0.6, sss_weight=0.3, sss_radius=(0.5, 0.6, 0.7),
                    sss_scale=0.2)
tf.out(tf.mix_shader(dens, tf.node("ShaderNodeBsdfTransparent"), fsh))
cl = np.linspace(0, 1, 900)
path = C.COAST
lens_ = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
sd_ = cl * lens_[-1]
cx_ = np.interp(sd_, lens_, path[:, 0])
cy_ = np.interp(sd_, lens_, path[:, 1])
tg_ = np.stack([np.gradient(cx_), np.gradient(cy_)], 1)
nr_ = np.stack([-tg_[:, 1], tg_[:, 0]], 1)
nr_ /= np.linalg.norm(nr_, axis=1, keepdims=True) + 1e-9
rows = []
for w in np.linspace(-2.0, 26.0, 30):
    px = cx_ + nr_[:, 0] * w
    py = cy_ + nr_[:, 1] * w
    rows.append(np.stack([px, py, np.full_like(px, 1.2 + 0.8 * np.exp(-w / 6))], 1))
FP = np.stack(rows, 0)
geo.grid_mesh("ShoreFoam", FP, material=foam_m,
              attrs={"band": np.broadcast_to(np.linspace(0, 1, 30)[:, None], FP.shape[:2])})

# ------------------------------------------------------------------ the lost boat
BOAT = np.array([f("bx", 68.0), f("by", 820.0), 0.0])
C.small_boat(BOAT + [0, 0, -0.2], heading=0.6, lantern=True, lantern_strength=f("lantern", 300.0),
             scale=1.0, sail=False, lantern_size=f("lantern_r", 0.35))

# ------------------------------------------------------------------ sky + light
skies.storm_sky(scene.world, gap_az=f("gap_az", 9.0), gap_el=f("gap_el", 3.5), gap_width=f("gap_w", 0.09),
                lightning=(f("lt_az", 1.5), f("lt_el", 9.5), f("lt", 0.0)), strength=f("sky", 0.65),
                debug=opts.get("skydebug"), scud_cov=f("scud_cov", 0.86),
                gap_rag=f("gap_rag", 0.0), scud_lit=f("scud_lit", 0.0))
rim = light.sun_lamp(f("gap_el", 3.5) + 2, f("gap_az", 12.0), strength=f("rim", 0.35),
                     color=_rgb("rimcol", (0.85, 0.72, 0.75)), angle_deg=f("rim_ang", 4.0), name="DuskRim")
# the beam: a tight spot from the lantern aimed at the boat
bd = Vector(BOAT + [0, 0, f("aim_z", 22.0)]) - Vector(LAMP)
spot_d = bpy.data.lights.new("Beam", "SPOT")
spot_d.energy = f("beam", 2.4e9)
spot_d.color = (1.0, 0.42, 0.10)
spot_d.spot_size = math.radians(f("beam_deg", 7.0))
spot_d.spot_blend = f("beam_blend", 1.0)
spot_d.shadow_soft_size = 0.6
spot = bpy.data.objects.new("Beam", spot_d)
scene.collection.objects.link(spot)
spot.location = LAMP
spot.rotation_euler = bd.to_track_quat("-Z", "Y").to_euler()
# the pool where the beam lands: a separate soft, wide spot that only lights the sea,
# so the main beam can be aimed high for the shaft without a hard-edged cut on the water
pool_d = bpy.data.lights.new("BeamPool", "SPOT")
pool_d.energy = f("pool", 8e8)
pool_d.color = (1.0, 0.4, 0.09)
pool_d.spot_size = math.radians(f("pool_deg", 16.0))
pool_d.spot_blend = 1.0
pool_d.shadow_soft_size = 2.0
pool = bpy.data.objects.new("BeamPool", pool_d)
scene.collection.objects.link(pool)
pool.location = LAMP
pool.rotation_euler = (Vector(BOAT + [0, 0, -2]) - Vector(LAMP)).to_track_quat("-Z", "Y").to_euler()

# warm light thrown back off the lit sea onto the headland's face (motivated by the pool)
light.area_lamp((5.0, 330.0, 4.0), (45.0, 255.0, 25.0), size=40.0, energy=f("bounce_pool", 6e5),
                color=(1.0, 0.55, 0.25), name="PoolBounce")

# glow around the lantern room
pl = bpy.data.lights.new("LampGlow", "POINT")
pl.energy = f("glow", 16000.0)
pl.color = (1.0, 0.6, 0.28)
pl.shadow_soft_size = 0.8
plo = bpy.data.objects.new("LampGlow", pl)
scene.collection.objects.link(plo)
plo.location = LAMP

# cool fill from the open sea side: lets the cliff strata read in violet-blue shadow
light.area_lamp((-140.0, 120.0, 90.0), (40.0, 230.0, 25.0), size=80.0, energy=f("seafill", 4.5e5),
                color=(0.55, 0.55, 0.95), name="SeaFill")

# soft light from the bright low sky falling on the open sea (lifts foam and swell)
seasky = light.area_lamp((-120.0, 650.0, 260.0), (-120.0, 650.0, 0.0), size=700.0,
                         energy=f("seasky", 6e6), color=(0.42, 0.66, 0.70), name="SeaSky")
seasky.visible_glossy = opts.get("seasky_gloss", "0") == "1"   # soft sheen on the swell faces (shot 2)
light.link_light(seasky, [o for o in bpy.data.objects if o.name in ("Ocean", "FarSea", "ShoreFoam")])

# warm spill from the lantern room / beam across part of the near slope
light.area_lamp((f("spx", 40.0), f("spy", 30.0), f("spz", 62.0)),
                (f("spt_x", 0.0), f("spt_y", 30.0), f("spt_z", 40.0)), size=6.0, energy=f("spill", 6000.0), spread_deg=f("spill_spread", 30.0),
                color=(1.0, 0.62, 0.30), name="BeamSpill")

# ------------------------------------------------------------------ atmosphere
if not CLAY and opts.get("haze", "1") == "1":
    light.haze_box((-60, f("haze_cy", 480), f("haze_cz", 45)), (f("haze_sx", 900), f("haze_sy", 900), f("haze_sz", 110)), density=f("haze_d", 0.00032), anisotropy=0.6,
                   homogeneous=True, color=(0.5, 0.5, 0.5))

# denser rain-filled air along the beam's path (constant density, oriented box)
if not CLAY and opts.get("beambox", "0") == "1":
    mid = (np.array(LAMP) + BOAT + [0, 0, 6]) / 2
    Lb = np.linalg.norm(BOAT + [0, 0, 6] - np.array(LAMP))
    hb = light.haze_box(tuple(mid), (90, Lb * 1.25, 80), density=f("beam_haze", 0.006), anisotropy=0.5,
                        homogeneous=True, color=(0.22, 0.23, 0.25), name="BeamAir")
    hb.rotation_euler = (0, 0, math.atan2(-(BOAT[0] - LAMP[0]), BOAT[1] - LAMP[1]))

# rain: streaks around the beam's path (they light up inside it) and a few near camera
if opts.get("rain", "1") == "1":
    rain_m, tr = nodes.new_material("Rain")
    tr.out(tr.mix_shader(0.55, tr.node("ShaderNodeBsdfTranslucent", {"Color": (0.9, 0.93, 1.0)}),
                         tr.node("ShaderNodeBsdfTransparent")))
    N = int(f("rain_n", 60000))
    a = rng.uniform(0.06, 1, N)
    L0 = np.array(LAMP)
    L1 = BOAT + np.array([0, 0, 6])
    along = L0 + (L1 - L0) * a[:, None]
    spread = 6 + 70 * a
    off = rng.normal(0, 1, (N, 3)) * np.stack([spread, spread * 0.6, spread * 0.5], 1)
    P0 = along + off
    wind = np.array([-0.35, 0.15, -1.0])
    wind /= np.linalg.norm(wind)
    ln = rng.uniform(1.5, 3.5, N)
    strands = [np.stack([p, p + wind * l]) for p, l in zip(P0, ln)]
    radii = [np.array([0.018, 0.012])] * N
    rain = geo.hair_object("Rain", strands, radii, rain_m)
    rain.visible_shadow = False

# ------------------------------------------------------------------ foreground grass
CAM = np.array([f("cx", -3.0), f("cy", 10.0), 0.0])
zc, _ = C.terrain_height(np.array([CAM[0]]), np.array([CAM[1]]))
CAM[2] = zc[0] + f("ch", 2.0)
if opts.get("camz_abs") is not None:
    CAM[2] = float(opts["camz_abs"])
target = np.array([f("tx", 28.0), f("ty", 262.0), f("tz", 30.0)])
if opts.get("grass", "1") == "1":
    gm = G.grass_material_rich("GrassStorm", wet=0.8, dawn=False)
    fwd = (target - CAM)[:2]
    fwd /= np.linalg.norm(fwd)
    side = np.array([fwd[1], -fwd[0]])
    wind_dir = (-0.75, 0.6)

    def on_land(xy):
        _, s_ = C.terrain_height(xy[:, 0], xy[:, 1])
        return s_ > 4.5
    V, F, A, pts, hts = G.meadow(CAM, fwd, C.terrain_height, count=int(f("grass_n", 140000)),
                                 dmin=f("gmin", 2.2), dmax=f("gmax", 45.0), half_fov=f("gfov", 0.20), mask_fn=on_land,
                                 wind_dir=wind_dir, bend=f("bend", 0.9), t=TSEC, seed=3,
                                 h_range=(0.18, 0.65))
    gob = geo.mesh_from_arrays("Grass", V, F, attrs=A, material=gm)
    if f("near_n", 0) > 0:
        # macro: dense blades right at the lens, wet, with drops
        V6, F6, A6, pts6, _ = G.meadow(CAM, fwd, C.terrain_height, count=int(f("near_n", 0)),
                                       dmin=f("near_min", 0.15), dmax=f("near_max", 3.0), half_fov=0.45,
                                       mask_fn=on_land, wind_dir=wind_dir, bend=f("bend", 0.9), t=TSEC,
                                       seed=57, h_range=(f("near_hmin", 0.25), f("near_hmax", 0.6)), clump_r=0.05)
        geo.mesh_from_arrays("NearGrass", V6, F6, attrs=A6, material=gm)
        G.drops("Drops", pts6, rng, count=int(f("near_drops", 6000)), r_range=(0.0012, 0.003))
    # a coarser meadow further out so no bare ground shows between the near grass and the lip
    V4, F4, A4, _, _ = G.meadow(CAM, fwd, C.terrain_height, count=int(f("far_grass_n", 150000)),
                                dmin=40.0, dmax=150.0, half_fov=0.20, mask_fn=on_land,
                                wind_dir=wind_dir, bend=f("bend", 0.9), t=TSEC, seed=31,
                                h_range=(0.3, 0.75), clump_r=0.3, per_clump=8)
    geo.mesh_from_arrays("FarGrass", V4, F4, attrs=A4, material=gm)
    Ng = len(hts)
    G.drops("Drops", pts, rng, count=int(f("drops", 9000)))
    fm = G.flower_mats()
    stem_m, tsm = nodes.new_material("Stem")
    tsm.out(tsm.principled(base_color=(0.07, 0.11, 0.04), roughness=0.4))
    # flowers on stems rising just above the grass, mostly near the camera
    tips, dirs = G.tall_stems(CAM, fwd, C.terrain_height, rng, int(f("flowers_n", 130)), 2.4,
                              f("flower_d", 9.0), 0.2, on_land, (0.4, 0.75), wind_dir, f("bend", 0.9),
                              stem_m, "FlowerStems")
    nrm_f = dirs / np.linalg.norm(dirs, axis=1, keepdims=True) + np.array([0.0, -0.4, 0.3])
    G.flowers("Flower", tips, nrm_f, rng.choice([0, 0, 0, 1, 1, 2], len(tips)), fm[:3], rng, size=0.022)
    # oat-like seed heads on taller stems
    sh_tips, sh_dirs = G.tall_stems(CAM, fwd, C.terrain_height, rng, int(f("seeds_n", 500)), f("seed_min", 2.5),
                                    f("seed_d", 30.0), 0.2, on_land, (0.6, 0.95), wind_dir, f("bend", 0.9),
                                    stem_m, "SeedStems")
    # a band of taller grass along the cliff lip between camera and headland
    tq = rng.uniform(0, 1, int(f("edge_n", 60000)))
    seg = np.searchsorted(np.array([0, 1]), 0)  # noqa
    path = C.COAST[3:9]
    lens_ = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    sd = tq * lens_[-1]
    ex = np.interp(sd, lens_, path[:, 0])
    ey = np.interp(sd, lens_, path[:, 1])
    tang = np.stack([np.gradient(ex), np.gradient(ey)], 1)
    nrm2 = np.stack([tang[:, 1], -tang[:, 0]], 1)
    nrm2 /= np.linalg.norm(nrm2, axis=1, keepdims=True) + 1e-9
    inl = rng.uniform(3.0, 9.0, len(tq))
    exy = np.stack([ex, ey], 1) - nrm2 * inl[:, None]
    ze, se = C.terrain_height(exy[:, 0], exy[:, 1])
    keep = (se > 3.5) & (np.hypot(exy[:, 0] - CAM[0], exy[:, 1] - CAM[1]) > f("edge_clear", 14.0))
    roots_e = np.stack([exy[keep, 0], exy[keep, 1], ze[keep] - 0.03], 1)
    ne = len(roots_e)
    he = rng.uniform(0.25, 0.75, ne)
    V2, F2, A2, _ = G.blades(roots_e, None, he, rng.uniform(0.004, 0.01, ne), wind_dir,
                             bend=f("bend", 0.9), t=TSEC, seed=9, segs=5)
    geo.mesh_from_arrays("EdgeGrass", V2, F2, attrs=A2, material=gm)
    # tussock grass over the headland top around the tower
    def on_head(xy):
        _, s_ = C.terrain_height(xy[:, 0], xy[:, 1])
        return (s_ > 3.0) & (np.hypot(xy[:, 0] - C.LIGHTHOUSE[0], xy[:, 1] - C.LIGHTHOUSE[1]) > 3.5)
    hd = np.array(C.LIGHTHOUSE) - CAM[:2]
    dist_h = np.linalg.norm(hd)
    V3, F3, A3, _, _ = G.meadow(CAM, hd / dist_h, C.terrain_height, count=int(f("head_n", 160000)),
                                dmin=dist_h - 150, dmax=dist_h + 30, half_fov=0.22, mask_fn=on_head,
                                wind_dir=wind_dir, bend=f("bend", 0.9), t=TSEC, seed=21,
                                h_range=(0.35, 0.8), clump_r=0.35, per_clump=7)
    geo.mesh_from_arrays("HeadGrass", V3, F3, attrs=A3, material=gm)
    # sea pinks (thrift) in cushions along the lip: tight clusters of pink dots
    npk = int(f("pinks_n", 160))
    pi_ = rng.choice(len(roots_e), npk)
    C_, A_, R_ = [], [], []
    for p0 in roots_e[pi_]:
        for q in range(20):
            off = rng.normal(0, 0.06, 3) * np.array([1, 1, 0.3])
            C_.append(p0 + off + np.array([0, 0, 0.12 + rng.uniform(0, 0.08)]))
            A_.append(rng.normal(0, 1, 3))
            R_.append((0.012, 0.010, 0.010))
    G.ellipsoids("SeaPinks", np.array(C_), np.array(A_), np.array(R_), fm[3])
    # seed heads on the tallest stems
    tips, dirs = sh_tips, sh_dirs
    hm, th = nodes.new_material("SeedHead")
    th.out(th.principled(base_color=(0.42, 0.34, 0.18), roughness=0.45, sss_weight=0.3,
                         sss_radius=(1, 0.8, 0.5), sss_scale=0.003, coat_weight=0.5, coat_roughness=0.05))
    G.seed_heads("SeedHeads", tips, dirs, hm, rng, per=18, length=0.12)
    # a few wet rocks in the grass
    rk = C.rock_turf("WetRock", wet=1.0, dark=0.8)
    for k in range(int(f("rocks_n", 0))):
        dd = rng.uniform(7.0, 16.0)
        ll = rng.uniform(-0.8, 0.8) * dd * 0.18
        p = CAM[:2] + fwd * dd + side * ll
        zr, _ = C.terrain_height(np.array([p[0]]), np.array([p[1]]))
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=rng.uniform(0.3, 0.55),
                                              location=(p[0], p[1], zr[0] - 0.12))
        r = bpy.context.active_object
        r.scale = (1.0, rng.uniform(0.7, 1.3), rng.uniform(0.45, 0.7))
        tex = bpy.data.textures.new(f"rk{k}", "VORONOI")
        tex.noise_scale = 0.22
        tex.distance_metric = "DISTANCE"
        d = r.modifiers.new("d", "DISPLACE")
        d.texture = tex
        d.strength = 0.22
        tex2 = bpy.data.textures.new(f"rk2{k}", "CLOUDS")
        tex2.noise_scale = 0.08
        d2 = r.modifiers.new("d2", "DISPLACE")
        d2.texture = tex2
        d2.strength = 0.05
        r.data.materials.append(rk)

if opts.get("sea_view", "0") == "1":
    vaz = math.degrees(math.atan2(target[0] - CAM[0], target[1] - CAM[1]))
    sv_mat = sea_m if opts.get("sea_mat", "close") == "wide" else C.sea_close_material()
    ocean = C.sea_view_grid(sv_mat, CAM, vaz, wind=f("wind", 17.0), scale=f("wscale", 3.0),
                            choppiness=f("chop", 0.85), t_sec=TSEC, size=int(f("osize", 320)),
                            resolution=int(f("ores", 16)), r0=f("sv_r0", 0.8),
                            chop_size=f("chop2_size", 36), chop_res=f("chop2_res", 13),
                            chop_wind=f("chop2_wind", 11.0), chop_scale=f("chop2", 2.2),
                            chop_chop=f("chop2_chop", 1.4))

# rain near the lens (film shots): streaks across the view, lit by whatever light is there
if f("rain_near", 0) > 0 and opts.get("rain", "1") == "1":
    Nn = int(f("rain_near", 0))
    vd = (target - CAM)
    vd = vd / np.linalg.norm(vd)
    sd2 = np.cross(vd, [0, 0, 1.0])
    sd2 /= np.linalg.norm(sd2)
    up2 = np.cross(sd2, vd)
    dd = f("rain_near_min", 1.5) + rng.uniform(0, 1, Nn) ** 1.6 * f("rain_near_d", 120.0)
    P0 = CAM + vd * dd[:, None] + sd2 * (rng.uniform(-1, 1, Nn) * dd * 0.5)[:, None] \
        + up2 * (rng.uniform(-1, 1, Nn) * dd * 0.9)[:, None]
    wv = np.array([-0.35, 0.15, -1.0])
    wv /= np.linalg.norm(wv)
    ln = rng.uniform(0.3, 0.8, Nn) * (0.5 + dd / 50.0)
    strands = [np.stack([p_, p_ + wv * l_]) for p_, l_ in zip(P0, ln)]
    radii = [np.array([0.0007 + 0.00004 * d_, 0.0005 + 0.00004 * d_]) for d_ in dd]
    rmn, trn = nodes.new_material("RainNearMat")
    trn.out(trn.mix_shader(0.8, trn.node("ShaderNodeBsdfTranslucent", {"Color": (0.9, 0.93, 1.0)}),
                           trn.node("ShaderNodeBsdfTransparent")))
    rn = geo.hair_object("RainNear", strands, radii, rmn)
    rn.visible_shadow = False

# ------------------------------------------------------------------ camera + render
if opts.get("level", "1") == "1":
    target[2] = CAM[2] + f("pitch_m", 0.0)
core.look_at_camera(CAM, target, lens=f("lens_mm", 70.0), fstop=f("fstop", 8.0),
                    focus=Vector(CAM) + Vector(tuple((target - CAM) / np.linalg.norm(target - CAM) * f("focus_d", 24.0))),
                    shift=(f("sx", 0.0), f("sy", 0.0)))
core.setup_render(opts, clay=CLAY, exposure=f("exposure", 1.0),
                  bounces={"max": 6, "diffuse": 2, "glossy": 3, "transmission": 6, "volume": 1,
                           "transparent": 12})
try:
    scene.view_settings.look = opts.get("look", "AgX - Punchy")
except Exception as ex:
    print("[storm] look", ex)
sea_names = ("Ocean", "FarSea", "ShoreFoam")
light.link_light(bpy.data.objects["PoolBounce"], [o for o in bpy.data.objects
                                                 if o.name in ("Land", "HeadGrass", "Tower", "Plinth")])
light.link_light(bpy.data.objects["BeamPool"], [o for o in bpy.data.objects if o.name in sea_names]
                 + [o for o in bpy.data.objects if o.name.startswith("Boat")])
light.link_light(bpy.data.objects["Beam"], [o for o in bpy.data.objects
                                            if o.type in ("MESH", "CURVES") and o.name not in sea_names])
for pre in filter(None, opts.get("hide", "").split(",")):
    for ob in bpy.data.objects:
        if ob.name.startswith(pre):
            ob.hide_render = True
print(f"[storm] BUILD_SECONDS {time.time() - T0:.1f}")
if not globals().get("FILM"):
    core.render(scene)
