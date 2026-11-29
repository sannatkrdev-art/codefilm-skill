"""Example scene: a grass hill at golden hour. Far ridges in haze, a painted sky with drifting
cloud, a low sun off to the left. Two cameras: "wide" from the crest, "low" down in the grass.

Copy this file to start your own scene. Keep the contract: build(opts) -> ctx, update(ctx, t, lt, shot).
Blender is Z up; azimuth 0 = +Y (the view direction here), 90 = +X.
"""
import math
import numpy as np
import bpy
from mathutils import Vector

from lib import core, geo, light, nodes, skies, grass as G, anim as A, materials as M

POST = "dawn"
SUN_AZ, SUN_EL = -26.0, 4.5


def smooth(a, b, x):
    k = np.clip((x - a) / (b - a), 0, 1)
    return k * k * (3 - 2 * k)


def terrain(x, y):
    """Ground height (m) at (x, y), and a second value the grass helpers expect (unused here)."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    crest = 6.0 * np.exp(-((x - 3) ** 2) / (2 * 60 ** 2) - ((y + 2) ** 2) / (2 * 26 ** 2))
    fall = -14.0 * smooth(10, 220, y)
    p = np.stack([x * 0.018, y * 0.018, np.zeros_like(x)], -1)
    q = np.stack([x * 0.15, y * 0.15, np.full_like(x, 3.0)], -1)
    roll = geo.fbm(p, 4, 1) * 5.0 + geo.fbm(q, 3, 2) * 0.35
    z = crest + fall + roll * smooth(0, 30, np.hypot(x, y) + 8)
    return z, np.ones_like(z)


def az_vec(az, el=0.0):
    a, e = math.radians(az), math.radians(el)
    return np.array([math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)])


# camera per option: start and end position (x, y, height above ground), view azimuth/elevation,
# lens, f-stop, focus distance
CAMS = {
    "wide": dict(p0=(-1.2, -7.5, 1.7), p1=(-0.7, -5.0, 1.65), az=-6.0, el=-9.5, lens=24, fstop=8, focus=30),
    "low": dict(p0=(2.3, 1.2, 0.5), p1=(1.7, 1.2, 0.5), az=SUN_AZ + 9, el=-6.0, lens=50, fstop=2.8, focus=3.0),
}


def cam_at(c, k):
    k = A.ease(k)
    x = A.lerp(c["p0"][0], c["p1"][0], k)
    y = A.lerp(c["p0"][1], c["p1"][1], k)
    z, _ = terrain(np.array([x]), np.array([y]))
    return np.array([x, y, z[0] + A.lerp(c["p0"][2], c["p1"][2], k)])


def build(opts):
    f = lambda k, d: float(opts.get(k, d))   # noqa: E731
    scene = core.clear_scene()
    c = CAMS[opts.get("cam", "wide")]
    cam0 = cam_at(c, 0.0)
    fwd3 = az_vec(c["az"], c["el"])

    # ---- ground: a grid dense near the camera, coarse far away
    # 0.5 m spacing near the camera, then growing steps out to the far valley
    side = 60 * (900 / 60) ** np.linspace(0, 1, 60)[1:]
    xs = np.concatenate([-side[::-1], np.linspace(-60, 60, 241), side])
    ys = np.concatenate([np.linspace(-40, 80, 241), 80 * (1100 / 80) ** np.linspace(0, 1, 80)[1:]])
    X, Y = np.meshgrid(xs, ys)
    Z, _ = terrain(X, Y)
    geo.grid_mesh("Land", np.stack([X, Y, Z], -1), material=M.turf())

    # ---- far ridges: three layers, each paler in the haze (aerial perspective in the shader)
    for k, (D, H, sc) in enumerate(((320, 28, 0.02), (700, 60, 0.009), (1500, 130, 0.004))):
        rx = np.linspace(-3500, 3500, 400)
        pr = np.stack([rx * sc + k * 17, np.full_like(rx, k * 3.1), np.zeros_like(rx)], -1)
        top = H * (0.4 + 0.6 * (geo.fbm(pr, 6, 10 + k) * 0.5 + 0.5)) - 12
        rows = [(-40.0, D - 30), (0.6, D - 10), (1.0, D)]
        P = np.stack([np.stack([rx, np.full_like(rx, yy), top * zz if zz > 0 else np.full_like(rx, zz)], -1)
                      for zz, yy in rows], 0)
        mat = M.distance_haze(f"Ridge{k}", (0.04, 0.045, 0.055), haze_col=(0.95, 0.66, 0.50),
                              near=150, far=5000, emit=0.75)
        geo.grid_mesh(f"Ridge{k}", P, material=mat)

    # ---- sky, sun, haze
    skies.dawn_sky(scene.world, sun_az=SUN_AZ, sun_el=SUN_EL + 0.6, strength=f("sky", 0.9))
    light.sun_lamp(SUN_EL, SUN_AZ, strength=f("sun", 2.6), color=(1.0, 0.70, 0.42), angle_deg=0.8)
    if opts.get("haze", "1") == "1":
        # constant density only: noise-textured volumes are far too slow in Cycles
        light.haze_box((0, 600, 30), (2400, 1500, 90), density=f("haze_d", 0.0002), anisotropy=0.6,
                       homogeneous=True, color=(0.95, 0.85, 0.78))

    # ---- grass in the camera's view wedge (clumped, even density on screen)
    gm = G.grass_material_rich("Grass", wet=0.3, dawn=True)
    low = opts.get("cam") == "low"
    k = f("grass_k", 1.0)                       # scale every grass count (0.3 for quick previews)
    fwd2 = fwd3[:2] / np.linalg.norm(fwd3[:2])
    layers = [  # name, count, near, far, half angle, blade heights, clump radius
        ("NearGrass", 90000, 0.3, 5.0, 0.7, (0.10, 0.30), 0.05),
        ("Grass", 160000, 3.0, 40.0, 0.5, (0.15, 0.42), 0.08),
        ("FarGrass", 90000, 30.0, 160.0, 0.5, (0.25, 0.5), 0.3),
    ]
    grass = []
    for i, (name, cnt, d0, d1, hf, hr, cr) in enumerate(layers):
        if low and name == "NearGrass":
            d0 = 0.8                             # keep the lens clear in the low shot
        Vg, Fg, Ag, _, _ = G.meadow(cam0, fwd2, terrain, count=int(cnt * k), dmin=d0, dmax=d1, half_fov=hf,
                                    wind_dir=(0.6, 0.8), bend=0.3, seed=7 + i, h_range=hr, clump_r=cr)
        grass.append(geo.mesh_from_arrays(name, Vg, Fg, attrs=Ag, material=gm))
    wind = A.add_wind(grass, terrain, wind_dir=(0.6, 0.8), gust=0.08, whip=0.02)

    # ---- camera + render settings
    core.look_at_camera(tuple(cam0), tuple(cam0 + fwd3 * 100), lens=c["lens"], fstop=c["fstop"],
                        focus=tuple(cam0 + fwd3 * c["focus"]))
    core.setup_render(opts, res=opts.get("res", (1080, 1920)), exposure=f("exposure", 0.8),
                      bounces={"max": 6, "diffuse": 2, "glossy": 2, "transmission": 4, "volume": 1,
                               "transparent": 8})
    try:
        scene.view_settings.look = opts.get("look", "AgX - Punchy")
    except Exception:
        pass
    return dict(cam=c, wind=wind, grass=grass, cam_ob=scene.camera)


def update(ctx, t, lt, shot):
    """Everything here is a pure function of t: same t, same picture, in any order."""
    from lib.filmspec import SHOTS
    t0, t1 = SHOTS[shot][0], SHOTS[shot][1]
    c = ctx["cam"]
    k = lt / max(t1 - t0, 1e-6)
    pos = cam_at(c, k)
    pos[2] += A.smooth_noise(t, 1, 0.3) * 0.02             # a breathing hand-held drift
    fwd = az_vec(c["az"] + A.smooth_noise(t, 2, 0.2) * 0.3, c["el"])
    cam = ctx["cam_ob"]
    cam.location = Vector(tuple(pos))
    A.aim(cam, tuple(pos + fwd * 100))
    A.set_wind(*ctx["wind"], t, calm=1.0 + 0.3 * A.smooth_noise(t, 5, 0.25), objects=ctx["grass"])
    A.set_world_value("DawnDrift", 0.012 * t)               # clouds drift
