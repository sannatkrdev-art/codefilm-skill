"""Grass, seed heads, wild flowers and water beads, all generated as numpy meshes.

Blades are folded strips (a raised midrib), tapered to a point, bent by wind as a pure
function of time. Per-blade attributes drive colour (green -> straw) and wetness."""
import math
import numpy as np
import bpy

from . import geo, nodes


def blades(roots, normals_up, heights, widths, wind_dir, bend, t=0.0, seed=0, segs=7,
           gust=0.0):
    """roots (N,3); returns verts, faces, attrs, plus centreline points for beads/heads."""
    rng = np.random.default_rng(seed)
    N = len(roots)
    wd = np.array([wind_dir[0], wind_dir[1], 0.0])
    wd /= np.linalg.norm(wd)
    # blade facing: random, but blades tend to turn edge-on to the wind a little
    face = rng.uniform(0, 2 * np.pi, N)
    fdir = np.stack([np.cos(face), np.sin(face), np.zeros(N)], 1)
    side = np.cross(fdir, np.array([0, 0, 1.0]))
    # lean = static random + wind bend + gust (pure function of t and position)
    phase = roots[:, 0] * 0.9 + roots[:, 1] * 0.7
    wobble = 0.5 + 0.5 * np.sin(t * 2.3 - phase) * np.sin(t * 0.7 - phase * 0.3)
    lean = bend * (0.6 + 0.4 * wobble) * (1 + gust) * rng.uniform(0.6, 1.3, N)
    rand_lean = rng.normal(0, 0.25, (N, 3)) * np.array([1, 1, 0])
    s = np.linspace(0, 1, segs + 1)
    # centreline: start up, bend toward wind progressively (quadratic) + droop of tall blades
    up = np.array([0, 0, 1.0])
    pts = np.zeros((N, segs + 1, 3))
    pts[:, 0] = roots
    d = np.broadcast_to(up, (N, 3)).copy() + rand_lean * 0.6
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    L = heights / segs
    for k in range(1, segs + 1):
        sk = s[k]
        d = d + (wd * lean[:, None] * 0.9 + rand_lean * 0.3) * (sk * 1.6 / segs) \
            - up * (0.15 * sk / segs) * (heights[:, None] > 0.35)
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        pts[:, k] = pts[:, k - 1] + d * L[:, None]
    # width profile, pointed tip
    w = widths[:, None] * (1 - s[None, :] ** 1.6) * (0.85 + 0.3 * s[None, :] * (1 - s[None, :]))
    w[:, -1] = 0.0004
    twist = rng.normal(0, 0.6, N)[:, None] * s[None, :]
    sd = side[:, None, :] * np.cos(twist)[..., None] + fdir[:, None, :] * np.sin(twist)[..., None]
    fold = fdir[:, None, :] * np.cos(twist)[..., None] - side[:, None, :] * np.sin(twist)[..., None]
    left = pts - sd * w[..., None]
    right = pts + sd * w[..., None]
    mid = pts + fold * (w[..., None] * 0.35)
    V = np.stack([left, mid, right], 2)            # (N, segs+1, 3, 3)
    # faces: 2 quads per segment
    base = (np.arange(N) * (segs + 1) * 3)[:, None]
    k = np.arange(segs)[None, :]
    i00 = base + k * 3
    F = np.concatenate([
        np.stack([i00, i00 + 1, i00 + 4, i00 + 3], -1),
        np.stack([i00 + 1, i00 + 2, i00 + 5, i00 + 4], -1)], 1).reshape(-1, 4)
    attrs = {
        "g_rand": np.repeat(rng.uniform(0, 1, N), (segs + 1) * 3),
        "g_s": np.tile(np.repeat(s, 3), N),
    }
    return V.reshape(-1, 3), F, attrs, pts


def grass_material(name="Grass", wet=0.5, dawn=False, dry=0.35):
    m, t = nodes.new_material(name)
    r = t.attr("g_rand")
    s = t.attr("g_s")
    co = t.coord("Object")
    green = (0.05, 0.10, 0.025) if not dawn else (0.07, 0.15, 0.03)
    col = t.ramp(r, [(0.0, (green[0] * 0.7, green[1] * 0.8, green[2] * 0.7)), (0.45, green),
                     (1.0 - dry, (0.10, 0.13, 0.04)), (1.0 - dry * 0.5, (0.30, 0.25, 0.12)),
                     (1.0, (0.42, 0.36, 0.20))])
    # darker base, paler drying tips
    col = t.mix(t.smoothstep(s, 0.0, 0.25), (0.015, 0.025, 0.01), col)
    col = t.mix(t.mul(t.smoothstep(s, 0.7, 1.0), 0.5), col, (0.36, 0.33, 0.18))
    spots = t.smoothstep(t.noise(co, scale=180, detail=2), 0.62, 0.72)
    col = t.mix(t.mul(spots, 0.3), col, (0.18, 0.12, 0.05))
    veins = t.wave(t.mapping(co, scale=(1, 1, 0.05)), scale=900, direction="X", out="Fac")
    rough = t.mixf(wet, 0.55, 0.18)
    bsdf = t.principled(base_color=col, roughness=rough, spec=0.5, sss_weight=0.0,
                        normal=t.bump(veins, 0.15, 0.0003),
                        coat_weight=wet * 0.6, coat_roughness=0.05)
    trans = t.node("ShaderNodeBsdfTranslucent", {"Color": t.mul(t.hsv(col, s=1.3, v=2.2), 1.0)})
    t.out(t.mix_shader(0.35, bsdf, trans))
    m.blend_method = "OPAQUE" if hasattr(m, "blend_method") else None
    return m


def ellipsoids(name, centers, axes, radii, material, subdiv=1):
    """Many small ellipsoids: axes (N,3) long-axis direction, radii (N,3) = (long, r, r)."""
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    bv = np.array([v.co[:] for v in bm.verts])
    bf = np.array([[v.index for v in f.verts] for f in bm.faces])
    bm.free()
    a = axes / np.linalg.norm(axes, axis=1, keepdims=True)
    ref = np.where(np.abs(a[:, 2:3]) < 0.9, np.array([[0, 0, 1.0]]), np.array([[1.0, 0, 0]]))
    b = np.cross(a, ref)
    b /= np.linalg.norm(b, axis=1, keepdims=True)
    c = np.cross(a, b)
    V = (centers[:, None, :] + bv[None, :, 2:3] * radii[:, None, 0:1] * a[:, None, :]
         + bv[None, :, 0:1] * radii[:, None, 1:2] * b[:, None, :]
         + bv[None, :, 1:2] * radii[:, None, 2:3] * c[:, None, :]).reshape(-1, 3)
    F = (bf[None] + (np.arange(len(centers)) * len(bv))[:, None, None]).reshape(-1, 3)
    return geo.mesh_from_arrays(name, V, F, material=material)


def seed_heads(name, tips, dirs, material, rng, per=14, length=0.06):
    """Oat/fescue-like panicles: spikelets hanging along the top of a stem."""
    C, A, R = [], [], []
    for p, d in zip(tips, dirs):
        d = d / np.linalg.norm(d)
        for k in range(per):
            f = k / per
            off = rng.normal(0, 0.006, 3)
            c = p - d * length * f + off
            hang = d * 0.4 + np.array([0, 0, -1.0]) * 0.6 + rng.normal(0, 0.3, 3)
            C.append(c)
            A.append(hang)
            R.append((0.008 * (1 - 0.4 * f), 0.0022, 0.0018))
    return ellipsoids(name, np.array(C), np.array(A), np.array(R), material)


def flowers(name, centers, normals, colors_idx, materials, rng, size=0.008):
    """Tiny 5-petal flowers: petals as flattened ellipsoids around a centre."""
    out = []
    for ci, mat in enumerate(materials):
        sel = colors_idx == ci
        if not np.any(sel):
            continue
        C, A, R = [], [], []
        for p, n in zip(centers[sel], normals[sel]):
            n = n / np.linalg.norm(n)
            ref = np.array([1.0, 0, 0]) if abs(n[0]) < 0.9 else np.array([0, 1.0, 0])
            u = np.cross(n, ref); u /= np.linalg.norm(u)
            v = np.cross(n, u)
            sz = size * rng.uniform(0.7, 1.3)
            a0 = rng.uniform(0, 2 * np.pi)
            for k in range(5):
                a = a0 + 2 * np.pi * k / 5
                dirp = math.cos(a) * u + math.sin(a) * v + n * 0.25
                C.append(p + dirp * sz * 0.55)
                A.append(dirp)
                R.append((sz * 0.55, sz * 0.32, sz * 0.06))
        out.append(ellipsoids(f"{name}{ci}", np.array(C), np.array(A), np.array(R), mat))
    return out


def meadow(cam, fwd, terrain_fn, count=100000, dmin=2.0, dmax=40.0, half_fov=0.16, mask_fn=None,
           wind_dir=(-0.75, 0.6), bend=0.9, t=0.0, seed=5, h_range=(0.15, 0.7), clump_r=0.10,
           per_clump=9):
    """Clumped grass in the camera's view wedge. Distances are sampled so that the blade
    density on screen stays even (more blades far, where each covers fewer pixels).
    Returns verts, faces, attrs, centrelines, heights."""
    rng = np.random.default_rng(seed)
    dmin = max(dmin, 0.3)
    dmax = max(dmax, dmin + 1.0)
    n_cl = max(count // per_clump, 1)
    # sample distance ~ uniform in area of the wedge
    u = rng.uniform(0, 1, n_cl)
    dist = np.sqrt(dmin ** 2 + u * (dmax ** 2 - dmin ** 2))
    lat = rng.uniform(-1, 1, n_cl) * np.tan(half_fov) * dist * 1.15
    side = np.array([fwd[1], -fwd[0]])
    cxy = cam[:2] + fwd * dist[:, None] + side * lat[:, None]
    if mask_fn is not None:
        keep = mask_fn(cxy)
        cxy, dist = cxy[keep], dist[keep]
        n_cl = len(cxy)
    clump_h = rng.uniform(*h_range, n_cl) * (1 + 0.5 * rng.uniform(0, 1, n_cl) ** 4)
    clump_kind = rng.uniform(0, 1, n_cl)                     # colour family of the clump
    k = np.repeat(np.arange(n_cl), per_clump)
    ang = rng.uniform(0, 2 * np.pi, len(k))
    rr = clump_r * np.sqrt(rng.uniform(0, 1, len(k))) * (0.6 + 0.02 * dist[k])
    xy = cxy[k] + np.stack([np.cos(ang) * rr, np.sin(ang) * rr], 1)
    z, _ = terrain_fn(xy[:, 0], xy[:, 1])
    roots = np.stack([xy[:, 0], xy[:, 1], z - 0.02], 1)
    hts = clump_h[k] * rng.uniform(0.55, 1.1, len(k))
    wid = rng.uniform(0.0022, 0.0065, len(k)) * (1 + 0.004 * dist[k])
    V, F, A, pts = blades(roots, None, hts, wid, wind_dir, bend=bend, t=t, seed=seed + 1)
    # colour family per clump + jitter per blade
    A["g_rand"] = np.clip(np.repeat(clump_kind[k] * 0.8 + rng.uniform(0, 0.2, len(k)),
                                    A["g_s"].size // len(k)), 0, 1)
    return V, F, A, pts, hts


def grass_material_rich(name="Grass", wet=0.6, dawn=False):
    """Varied greens: blue-green, green, olive, yellow-green, with straw-gold dry blades."""
    m, t = nodes.new_material(name)
    r = t.attr("g_rand")
    s = t.attr("g_s")
    co = t.coord("Object")
    k = 1.0 if not dawn else 1.25
    col = t.ramp(r, [(0.0, (0.03 * k, 0.09 * k, 0.07 * k)), (0.2, (0.05 * k, 0.13 * k, 0.05 * k)),
                     (0.4, (0.08 * k, 0.17 * k, 0.03 * k)), (0.58, (0.12 * k, 0.14 * k, 0.04 * k)),
                     (0.72, (0.18 * k, 0.21 * k, 0.05 * k)), (0.82, (0.30, 0.26, 0.10)),
                     (1.0, (0.50, 0.40, 0.19))], interp="CONSTANT")
    col = t.mix(t.smoothstep(s, 0.0, 0.2), (0.01, 0.02, 0.008), col)          # dark base
    col = t.mix(t.mul(t.smoothstep(s, 0.75, 1.0), 0.45), col, (0.40, 0.34, 0.18))  # drying tips
    var = t.noise(co, scale=40, detail=3)
    col = t.hsv(col, h=t.maprange(var, 0, 1, 0.48, 0.52), v=t.maprange(var, 0, 1, 0.8, 1.2))
    veins = t.wave(t.mapping(co, scale=(1, 1, 0.05)), scale=900, direction="X", out="Fac")
    rough = 0.55 - 0.4 * wet
    bsdf = t.principled(base_color=col, roughness=rough, spec=0.6, normal=t.bump(veins, 0.15, 0.0003),
                        coat_weight=wet * 0.7, coat_roughness=0.04)
    trans = t.node("ShaderNodeBsdfTranslucent", {"Color": t.hsv(col, s=1.3, v=2.2)})
    t.out(t.mix_shader(0.42 if dawn else 0.3, bsdf, trans))
    return m


def drops(name, pts, rng, count=4000, r_range=(0.0006, 0.0018), material=None):
    """Water beads sitting on blades (sampled along centrelines)."""
    N = len(pts)
    bi = rng.integers(0, N, count)
    si = rng.integers(2, pts.shape[1] - 1, count)
    c = pts[bi, si] + rng.normal(0, 0.0012, (count, 3))
    rad = rng.uniform(*r_range, count)
    if material is None:
        material, t = nodes.new_material("WaterDrop")
        t.out(t.principled(base_color=(1, 1, 1), roughness=0.0, ior=1.333, transmission_weight=1.0))
    ob = geo.scatter_spheres(name, c, rad, material=material, subdiv=2)
    ob.visible_shadow = False
    return ob


def flower_mats():
    out = []
    for nm, c in (("FlowerWhite", (0.85, 0.85, 0.80)), ("FlowerYellow", (0.85, 0.62, 0.08)),
                  ("FlowerPurple", (0.38, 0.16, 0.55)), ("SeaPink", (0.80, 0.36, 0.52))):
        m, t = nodes.new_material(nm)
        bs = t.principled(base_color=c, roughness=0.5, sss_weight=0.4, sss_radius=(1, 0.6, 0.5),
                          sss_scale=0.002)
        tr = t.node("ShaderNodeBsdfTranslucent", {"Color": c})
        t.out(t.mix_shader(0.25, bs, tr))
        out.append(m)
    return out


def tall_stems(cam, fwd, terrain_fn, rng, count, dmin, dmax, half_fov, mask_fn, h_range,
               wind_dir, bend, stem_mat, name="Stems"):
    """Thin stems rising above the grass (for flowers and seed heads). Returns tips, dirs."""
    u = rng.uniform(0, 1, count)
    dist = np.sqrt(dmin ** 2 + u * (dmax ** 2 - dmin ** 2))
    lat = rng.uniform(-1, 1, count) * np.tan(half_fov) * dist * 1.1
    side = np.array([fwd[1], -fwd[0]])
    xy = cam[:2] + fwd * dist[:, None] + side * lat[:, None]
    if mask_fn is not None:
        xy = xy[mask_fn(xy)]
    n = len(xy)
    z, _ = terrain_fn(xy[:, 0], xy[:, 1])
    h = rng.uniform(*h_range, n)
    wd = np.array([wind_dir[0], wind_dir[1], 0.0])
    wd /= np.linalg.norm(wd)
    strands, radii, tips, dirs = [], [], [], []
    for i in range(n):
        p = np.array([xy[i, 0], xy[i, 1], z[i]])
        lean = bend * rng.uniform(0.25, 0.6)
        pts = [p]
        d = np.array([0, 0, 1.0]) + rng.normal(0, 0.08, 3)
        for k in range(1, 9):
            d = d + wd * lean * 0.18 + rng.normal(0, 0.02, 3)
            d /= np.linalg.norm(d)
            pts.append(pts[-1] + d * h[i] / 8)
        pts = np.array(pts)
        strands.append(pts)
        radii.append(np.linspace(0.0012, 0.0006, 9))
        tips.append(pts[-1])
        dirs.append(pts[-1] - pts[-2])
    geo.tubes_merged(name, strands, radii, sides=5, material=stem_mat)
    return np.array(tips), np.array(dirs)
