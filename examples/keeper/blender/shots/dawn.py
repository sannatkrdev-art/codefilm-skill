"""STYLE FRAME 2 - "Dawn" (bible shot 6, the poster): after the storm.

./render.sh dawn [samples] [scale%] [engine] [key=val ...]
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
rng = np.random.default_rng(23)


def f(k, d):
    return float(opts.get(k, d))


SUN_AZ, SUN_EL = f("sun_az", -78.0), f("sun_el", 4.0)

# ------------------------------------------------------------------ land, lighthouse
land_m = C.rock_turf("LandDawn", wet=0.5, dawn=True, dark=f("land_dark", 0.9))
land = C.terrain_mesh("Land", -160, 360, -40, 460, f("tstep", 0.6), material=land_m)
geo.add_modifier(land, "SUBSURF", levels=0, render_levels=int(f("land_sub", 1)))
C.rock_displace(land, strength=f("rock_disp", 1.0))
lh, LAMP = C.lighthouse(lamp_on=opts.get("lamp", "0") == "1", lamp_strength=f("lens", 6.0), dawn=True)

# ------------------------------------------------------------------ sea: calm, glassy
sea_m = C.sea_material("SeaDawn", deep=(0.006, 0.035, 0.05), crest=(0.02, 0.09, 0.09), foam=0.5,
                       rough=f("srough", 0.1), ripple=f("ripple", 0.75), cap_lo=4.0,
                       foam_col=(0.8, 0.8, 0.78))
C.sea(sea_m, wind=f("wind", 5.0), t_sec=TSEC, size=int(f("osize", 400)), repeat=int(f("rep", 12)), resolution=int(f("ores", 11)),
      choppiness=0.9, center=(0, 2200), scale=f("wscale", 0.5))
C.far_sea(C.far_sea_material("FarSeaDawn", deep=(0.008, 0.04, 0.055), rough=0.06, ripple=f("far_rip", 0.9)))

# ------------------------------------------------------------------ jetty + moored boat
JETTY = opts.get("jetty", "0") == "1"     # cut after review: read as a crude slab, boat hidden
stone = C.stone_material()
jroot = np.array([f("jx", 27.0), f("jy", 198.0)])
jd = np.array([-1.0, 0.08])
jet, moor = (None, np.zeros(2)) if not JETTY else C.jetty(root=jroot, direction=jd, length=f("jlen", 55.0), width=3.4, material=stone)
jn = jd / np.linalg.norm(jd)
heading = math.atan2(jn[1], jn[0])
if JETTY:
  C.small_boat(np.array([moor[0], moor[1], 0.0]), heading=heading, lantern=True,
             lantern_strength=f("lantern", 8.0), scale=1.0, sail=True, name="Moored")
# mooring line
if JETTY:
  geo.tube_along("MooringLine", np.array([[moor[0] + jn[0] * 2.4, moor[1] + jn[1] * 2.4, 1.0],
                                        [moor[0] + jn[0] * 3.0 - jn[1] * 1.2, moor[1] + jn[1] * 3.0 + jn[0] * 1.2, 0.9],
                                        [moor[0] + jn[0] * 3.2 - jn[1] * 1.9, moor[1] + jn[1] * 3.2 + jn[0] * 1.9, 1.7]]),
               0.02, sides=6)

# ------------------------------------------------------------------ distant headlands in mist
fl_m, tm = nodes.new_material("FarLand")
dist = tm.node("ShaderNodeCameraData").outputs["View Distance"]
fz = tm.pow(tm.maprange(dist, 1500, 9000), 0.6)
tm.out(tm.mix_shader(fz, tm.principled(base_color=(0.14, 0.16, 0.14), roughness=0.9),
                     tm.node("ShaderNodeEmission", {"Color": (0.95, 0.72, 0.62), "Strength": 1.0})))
for k, (cx, cy, w, h) in enumerate(((-2200, 3600, 2600, 120), (-700, 6200, 3200, 90), (2600, 5200, 2200, 150))):
    xs = np.linspace(-w / 2, w / 2, 120)
    ys = np.linspace(-200, 200, 6)
    X, Y = np.meshgrid(xs, ys)
    prof = geo.smoothstep(w / 2, w / 2 - 0.35 * w, np.abs(X)) ** 0.7
    Z = h * prof * (1 + 0.15 * geo.fbm(np.stack([X / w * 5, Y * 0, np.full_like(X, k)], -1), 3, k)) - 5
    geo.grid_mesh(f"FarHead{k}", np.stack([X + cx, Y + cy, Z], -1), material=fl_m)

# ------------------------------------------------------------------ camera placement
# stand at the lip of the west cliff, looking along the coast to the headland
CAM = np.array([0.0, f("cy", 115.0), 0.0])
xs_ = np.linspace(-30, 30, 601)
_, ss_ = C.terrain_height(xs_, np.full_like(xs_, CAM[1]))
CAM[0] = xs_[np.argmax(ss_ >= f("edge_s", 6.0))]
zc, _ = C.terrain_height(np.array([CAM[0]]), np.array([CAM[1]]))
CAM[2] = zc[0] + f("ch", 1.3)
_ta = math.radians(f("view_az", 4.0))
target = CAM + np.array([100 * math.sin(_ta), 100 * math.cos(_ta), f("pitch_m", -12.0)])
VIEW_AZ = math.degrees(_ta)
SUN_AZ = VIEW_AZ + f("sun_rel", -11.0)

# ------------------------------------------------------------------ sky + light
if opts.get("sky_mode", "dawn") == "blend":
    skies.storm_to_dawn_sky(scene.world,
                            dict(gap_az=SUN_AZ + 6.0, gap_el=3.5, gap_width=0.12,
                                 lightning=(SUN_AZ + 20.0, 9.0, 0.0)),
                            dict(sun_az=SUN_AZ, sun_el=SUN_EL + 0.6), strength_storm=0.65,
                            strength_dawn=f("sky", 0.9))
else:
    skies.dawn_sky(scene.world, sun_az=SUN_AZ, sun_el=SUN_EL + 0.6, strength=f("sky", 0.9),
                   debug=opts.get("skydebug"))
sun = light.sun_lamp(SUN_EL, SUN_AZ, strength=f("sun", 2.6), color=(1.0, 0.70, 0.42), angle_deg=0.8)
if not CLAY and opts.get("haze", "1") == "1":
    light.haze_box((0, 500, 40), (1600, 1300, 120), density=f("haze_d", 0.00008), anisotropy=0.6,
                   homogeneous=True, color=(0.9, 0.85, 0.8))

# rain (time-lapse shot only): streaks across the view, faded out by the film driver
if opts.get("rain", "0") == "1":
    rain_m, tr = nodes.new_material("Rain")
    tr.out(tr.mix_shader(0.55, tr.node("ShaderNodeBsdfTranslucent", {"Color": (0.9, 0.93, 1.0)}),
                         tr.node("ShaderNodeBsdfTransparent")))
    Nr = int(f("rain_n", 40000))
    vdir = np.array([math.sin(_ta), math.cos(_ta), 0.0])
    sd_ = np.array([vdir[1], -vdir[0], 0.0])
    dd = 4.0 + rng.uniform(0, 1, Nr) ** 1.5 * 250.0
    P0 = CAM + vdir * dd[:, None] + sd_ * (rng.uniform(-1, 1, Nr) * dd * 0.45)[:, None] \
        + np.array([0, 0, 1.0]) * (rng.uniform(-0.6, 1.0, Nr) * dd * 0.5 + 2.0)[:, None]
    wv = np.array([-0.35, 0.15, -1.0])
    wv /= np.linalg.norm(wv)
    ln = rng.uniform(0.4, 1.0, Nr) * (0.6 + dd / 60.0)
    strands = [np.stack([p_, p_ + wv * l_]) for p_, l_ in zip(P0, ln)]
    radii = [np.array([0.004 + 0.0001 * d_, 0.003 + 0.0001 * d_]) for d_ in dd]
    rain = geo.hair_object("Rain", strands, radii, rain_m)
    rain.visible_shadow = False
# a cloud shadow that slides off the land and sea so the first gold light races toward us
if opts.get("cloudshadow", "0") == "1":
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 300))
    cs = bpy.context.active_object
    cs.name = "CloudShadow"
    cs.scale = (3000, 3000, 1)
    cs.visible_camera = False
    cs.visible_glossy = False
    cs.visible_diffuse = False
    cs.visible_transmission = False
# a tiny boat with a sail far out in the sun path (the boat that was saved)
if opts.get("boat_far", "0") == "1":
    sa = math.radians(SUN_AZ)
    bp = CAM + np.array([math.sin(sa), math.cos(sa), 0.0]) * f("boat_d", 520.0)
    C.small_boat(np.array([bp[0], bp[1], 0.1]), heading=sa + 1.2, lantern=True, lantern_strength=4.0,
                 scale=1.6, sail=True, name="FarBoat")

# gulls: a few small dark V shapes far over the water
gull_m, tgm = nodes.new_material("Gull")
tgm.out(tgm.principled(base_color=(0.12, 0.11, 0.1), roughness=0.8))
for k in range(int(f("gulls", 5))):
    gp = np.array([rng.uniform(-40, 40), rng.uniform(140, 320), rng.uniform(55, 85)])
    span = rng.uniform(0.6, 0.8)
    flap = rng.uniform(0.1, 0.35)
    pts = np.array([[-span, 0, flap * 0.4], [-span * 0.45, 0, flap], [0, 0, 0],
                    [span * 0.45, 0, flap], [span, 0, flap * 0.4]])
    geo.tube_along(f"Gull{k}", pts + gp, 0.045, sides=6, material=gull_m)

# ------------------------------------------------------------------ camera + foreground
fwd = (target - CAM)[:2]
fwd /= np.linalg.norm(fwd)
wind_dir = (-0.6, 0.6)


def on_land(xy):
    _, s_ = C.terrain_height(xy[:, 0], xy[:, 1])
    return s_ > 4.5


if opts.get("grass", "1") == "1":
    gm = G.grass_material_rich("GrassDawn", wet=0.85, dawn=True)
    V, F, A, pts, hts = G.meadow(CAM, fwd, C.terrain_height, count=int(f("grass_n", 160000)),
                                 dmin=f("gmin", 0.6), dmax=f("gmax", 40.0), half_fov=0.32, mask_fn=on_land,
                                 wind_dir=wind_dir, bend=f("bend", 0.35), t=TSEC, seed=7,
                                 h_range=(0.12, 0.4), clump_r=0.08)
    geo.mesh_from_arrays("Grass", V, F, attrs=A, material=gm)
    # dense short sward right under the lens
    V5, F5, A5, pts5, _ = G.meadow(CAM, fwd, C.terrain_height, count=int(f("near_n", 90000)),
                                   dmin=0.4, dmax=5.0, half_fov=0.45, mask_fn=on_land, wind_dir=wind_dir,
                                   bend=0.3, t=TSEC, seed=37, h_range=(0.08, 0.3), clump_r=0.05)
    geo.mesh_from_arrays("NearGrass", V5, F5, attrs=A5, material=gm)
    pts = np.concatenate([pts, pts5[:, :pts.shape[1]] if pts5.shape[1] >= pts.shape[1] else pts5], 0) \
        if pts5.shape[1] == pts.shape[1] else pts
    V4, F4, A4, _, _ = G.meadow(CAM, fwd, C.terrain_height, count=int(f("far_grass_n", 150000)),
                                dmin=35.0, dmax=160.0, half_fov=0.32, mask_fn=on_land, wind_dir=wind_dir,
                                bend=0.35, t=TSEC, seed=17, h_range=(0.3, 0.6), clump_r=0.3, per_clump=8)
    geo.mesh_from_arrays("FarGrass", V4, F4, attrs=A4, material=gm)
    # headland turf
    hd = np.array(C.LIGHTHOUSE) - CAM[:2]
    dh = np.linalg.norm(hd)

    def on_head(xy):
        _, s_ = C.terrain_height(xy[:, 0], xy[:, 1])
        return (s_ > 3.0) & (np.hypot(xy[:, 0] - C.LIGHTHOUSE[0], xy[:, 1] - C.LIGHTHOUSE[1]) > 3.5)
    V3, F3, A3, _, _ = G.meadow(CAM, hd / dh, C.terrain_height, count=int(f("head_n", 150000)),
                                dmin=dh - 150, dmax=dh + 30, half_fov=0.2, mask_fn=on_head, wind_dir=wind_dir,
                                bend=0.35, t=TSEC, seed=27, h_range=(0.3, 0.7), clump_r=0.35, per_clump=7)
    geo.mesh_from_arrays("HeadGrass", V3, F3, attrs=A3, material=gm)
    # a few tall blades right in front of the lens (soft), dew on them turns into sun bokeh
    Vn, Fn, An, ptsn, _ = G.meadow(CAM, fwd, C.terrain_height, count=int(f("lens_n", 1500)),
                                   dmin=0.7, dmax=2.0, half_fov=0.4, mask_fn=on_land, wind_dir=wind_dir,
                                   bend=0.3, t=TSEC, seed=47, h_range=(0.6, 1.0), clump_r=0.06,
                                   per_clump=5)
    geo.mesh_from_arrays("LensGrass", Vn, Fn, attrs=An, material=gm)
    G.drops("LensDew", ptsn, rng, count=int(f("lens_drops", 2500)), r_range=(0.0015, 0.004))
    # dew: many beads near the camera, each a tiny sun glint
    near = np.where(np.linalg.norm(pts[:, 0, :2] - CAM[:2], axis=1) < f("dew_d", 9.0))[0]
    G.drops("Dew", pts[near], rng, count=int(f("drops", 40000)), r_range=(0.0012, 0.0035))
    fm = G.flower_mats()
    stem_m, tsm = nodes.new_material("Stem")
    tsm.out(tsm.principled(base_color=(0.08, 0.14, 0.04), roughness=0.4))
    tips, dirs = G.tall_stems(CAM, fwd, C.terrain_height, rng, int(f("flowers_n", 260)), 1.2,
                              f("flower_d", 9.0), 0.3, on_land, (0.2, 0.45), wind_dir, 0.3, stem_m,
                              "FlowerStems")
    nrm_f = dirs / np.linalg.norm(dirs, axis=1, keepdims=True) + np.array([0.0, -0.5, 0.2])
    G.flowers("Flower", tips, nrm_f, rng.choice([0, 0, 0, 1, 1, 2], len(tips)), fm[:3], rng, size=0.018)
    sh_tips, sh_dirs = G.tall_stems(CAM, fwd, C.terrain_height, rng, int(f("seeds_n", 300)), 1.2,
                                    f("seed_d", 20.0), 0.3, on_land, (0.4, 0.7), wind_dir, 0.3, stem_m,
                                    "SeedStems")
    hm, th = nodes.new_material("SeedHead")
    th.out(th.principled(base_color=(0.55, 0.45, 0.25), roughness=0.4, sss_weight=0.3,
                         sss_radius=(1, 0.8, 0.5), sss_scale=0.003, coat_weight=0.6, coat_roughness=0.05))
    G.seed_heads("SeedHeads", sh_tips, sh_dirs, hm, rng, per=18, length=0.12)

# ------------------------------------------------------------------ camera + render
core.look_at_camera(CAM, target, lens=f("lens_mm", 40.0), fstop=f("fstop", 11.0),
                    focus=Vector(CAM) + Vector(tuple((target - CAM) / np.linalg.norm(target - CAM)
                                                    * f("focus_d", 4.0))),
                    shift=(f("sx", 0.0), f("sy", 0.0)))
# shot 5 opening: a cool storm fill so the cliff and turf read before the sun lands (faded by film.py)
if f("cliff_fill", 0.0) > 0:
    cf_loc = CAM + np.array([-40.0, -30.0, 35.0])
    cf_tgt = np.array([C.LIGHTHOUSE[0], C.LIGHTHOUSE[1], CAM[2] - 10.0])
    cf = light.area_lamp(tuple(cf_loc), tuple(cf_tgt), size=60.0, energy=f("cliff_fill", 0.0),
                         color=(0.45, 0.6, 1.0), name="CliffFill")
    light.link_light(cf, [o for o in bpy.data.objects
                          if o.name in ("Land", "Grass", "NearGrass", "FarGrass", "HeadGrass", "LensGrass")])
core.setup_render(opts, clay=CLAY, exposure=f("exposure", 0.4),
                  bounces={"max": 6, "diffuse": 3, "glossy": 3, "transmission": 6, "volume": 1,
                           "transparent": 12})
try:
    scene.view_settings.look = opts.get("look", "AgX - Punchy")
except Exception as ex:
    print("[dawn] look", ex)
for pre in filter(None, opts.get("hide", "").split(",")):
    for ob in bpy.data.objects:
        if ob.name.startswith(pre):
            ob.hide_render = True
print(f"[dawn] BUILD_SECONDS {time.time() - T0:.1f}")
if not globals().get("FILM"):
    core.render(scene)
