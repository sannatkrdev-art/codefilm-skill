"""Geometry helpers: fast numpy -> mesh, grid surfaces, hair curves, tubes."""
import bpy
import numpy as np


def link(ob, collection=None):
    (collection or bpy.context.scene.collection).objects.link(ob)
    return ob


def mesh_from_arrays(name, verts, faces, smooth=True, attrs=None, material=None):
    """verts (N,3) float, faces (F,k) int (all faces same arity). attrs: {name: (N,) float}."""
    verts = np.asarray(verts, dtype=np.float32).reshape(-1, 3)
    faces = np.asarray(faces, dtype=np.int32)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.ravel())
    k = faces.shape[1]
    me.loops.add(faces.size)
    me.loops.foreach_set("vertex_index", faces.ravel())
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", np.arange(0, faces.size, k, dtype=np.int32))
    me.update(calc_edges=True)
    me.validate(clean_customdata=False)
    if smooth:
        me.polygons.foreach_set("use_smooth", np.ones(len(faces), dtype=bool))
    if attrs:
        for an, av in attrs.items():
            av = np.asarray(av, dtype=np.float32)
            a = me.attributes.new(an, "FLOAT", "POINT")
            a.data.foreach_set("value", av.ravel())
    ob = bpy.data.objects.new(name, me)
    link(ob)
    if material is not None:
        me.materials.append(material)
    return ob


def grid_faces(h, w, wrap_u=False):
    """Quad indices for an (h, w) vertex grid (row-major)."""
    ww = w if wrap_u else w - 1
    i, j = np.meshgrid(np.arange(h - 1), np.arange(ww), indexing="ij")
    j2 = (j + 1) % w
    a = i * w + j
    b = i * w + j2
    c = (i + 1) * w + j2
    d = (i + 1) * w + j
    return np.stack([a, b, c, d], axis=-1).reshape(-1, 4)


def grid_mesh(name, P, wrap_u=False, attrs=None, material=None, smooth=True, uv=None):
    """P (h, w, 3) grid of points -> mesh. uv: optional (h, w, 2)."""
    h, w, _ = P.shape
    faces = grid_faces(h, w, wrap_u)
    flat_attrs = {k: np.asarray(v).reshape(-1) for k, v in (attrs or {}).items()}
    ob = mesh_from_arrays(name, P.reshape(-1, 3), faces, smooth=smooth, attrs=flat_attrs,
                          material=material)
    if uv is not None:
        me = ob.data
        layer = me.uv_layers.new(name="UVMap")
        uvf = uv.reshape(-1, 2)[faces.ravel()]
        layer.data.foreach_set("uv", uvf.astype(np.float32).ravel())
    return ob


def add_modifier(ob, kind, **props):
    m = ob.modifiers.new(kind.lower(), kind)
    for k, v in props.items():
        setattr(m, k, v)
    return m


def hair_object(name, strands, radii, material=None):
    """strands: list of (n_i, 3) arrays; radii: list of (n_i,) arrays (metres)."""
    cv = bpy.data.hair_curves.new(name)
    sizes = [len(s) for s in strands]
    cv.add_curves(sizes)
    pos = np.concatenate([np.asarray(s, dtype=np.float32) for s in strands])
    rad = np.concatenate([np.asarray(r, dtype=np.float32) for r in radii])
    cv.position_data.foreach_set("vector", pos.ravel())
    try:
        cv.attributes["radius"].data.foreach_set("value", rad)
    except KeyError:
        a = cv.attributes.new("radius", "FLOAT", "POINT")
        a.data.foreach_set("value", rad)
    ob = bpy.data.objects.new(name, cv)
    link(ob)
    if material is not None:
        cv.materials.append(material)
    return ob


def tube_along(name, path, radius, sides=12, material=None, cap=True, radius_fn=None):
    """A swept circular tube along a polyline path (n,3). radius scalar or (n,)."""
    path = np.asarray(path, dtype=np.float64)
    n = len(path)
    rad = np.broadcast_to(np.asarray(radius, dtype=np.float64), (n,)).copy()
    T = np.gradient(path, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    ref = np.array([0, 0, 1.0]) if abs(T[0, 2]) < 0.9 else np.array([1.0, 0, 0])
    N = np.cross(T, ref)
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    B = np.cross(T, N)
    ang = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    P = (path[:, None, :] + rad[:, None, None] *
         (np.cos(ang)[None, :, None] * N[:, None, :] + np.sin(ang)[None, :, None] * B[:, None, :]))
    return grid_mesh(name, P, wrap_u=True, material=material)


def scatter_spheres(name, centers, radii, material=None, subdiv=1):
    """Many small icospheres in one mesh (dust motes, rivets...)."""
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    bv = np.array([v.co[:] for v in bm.verts])
    bf = np.array([[v.index for v in f.verts] for f in bm.faces])
    bm.free()
    centers = np.asarray(centers)
    radii = np.broadcast_to(np.asarray(radii), (len(centers),))
    V = (bv[None, :, :] * radii[:, None, None] + centers[:, None, :]).reshape(-1, 3)
    F = (bf[None, :, :] + (np.arange(len(centers)) * len(bv))[:, None, None]).reshape(-1, 3)
    return mesh_from_arrays(name, V, F, smooth=True, material=material)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def smax(a, b, k):
    """Polynomial smooth maximum."""
    h = np.clip(0.5 + 0.5 * (a - b) / k, 0.0, 1.0)
    return b + (a - b) * h + k * h * (1 - h)


def smin(a, b, k):
    return -smax(-a, -b, k)


def vnoise(p, seed=0):
    """Cheap smooth 3D value noise in numpy, p (...,3). Range about -1..1."""
    p = np.asarray(p, dtype=np.float64)
    rng = np.random.default_rng(seed)
    perm = rng.permutation(256)
    perm = np.concatenate([perm, perm])
    vals = rng.uniform(-1, 1, 256)
    pi = np.floor(p).astype(np.int64)
    pf = p - pi
    f = pf * pf * (3 - 2 * pf)
    out = 0.0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                ix = (pi[..., 0] + dx) & 255
                iy = (pi[..., 1] + dy) & 255
                iz = (pi[..., 2] + dz) & 255
                h = perm[perm[perm[ix] + iy] + iz] & 255
                w = ((f[..., 0] if dx else 1 - f[..., 0]) *
                     (f[..., 1] if dy else 1 - f[..., 1]) *
                     (f[..., 2] if dz else 1 - f[..., 2]))
                out = out + w * vals[h]
    return out


def fbm(p, octaves=4, seed=0, lac=2.0, gain=0.5):
    p = np.asarray(p, dtype=np.float64)
    amp, tot, norm = 1.0, 0.0, 0.0
    for o in range(octaves):
        tot = tot + amp * vnoise(p, seed + o * 17)
        norm += amp
        amp *= gain
        p = p * lac
    return tot / norm


def tubes_merged(name, paths, radii, sides=5, material=None):
    """Many thin tubes in one mesh (stems): paths list of (n,3), radii list of (n,)."""
    Vs, Fs = [], []
    off = 0
    ang = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    for path, rad in zip(paths, radii):
        path = np.asarray(path, float)
        T = np.gradient(path, axis=0)
        T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-12
        ref = np.array([1.0, 0, 0]) if abs(T[0, 0]) < 0.9 else np.array([0, 1.0, 0])
        N = np.cross(T, ref)
        N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
        B = np.cross(T, N)
        P = (path[:, None, :] + np.asarray(rad)[:, None, None] *
             (np.cos(ang)[None, :, None] * N[:, None, :] + np.sin(ang)[None, :, None] * B[:, None, :]))
        h, w = P.shape[:2]
        Vs.append(P.reshape(-1, 3))
        Fs.append(grid_faces(h, w, wrap_u=True) + off)
        off += h * w
    return mesh_from_arrays(name, np.concatenate(Vs), np.concatenate(Fs), material=material)
