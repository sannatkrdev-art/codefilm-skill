"""Procedural materials (no image textures). Scales are in metres (object coords).

Every builder returns a bpy Material. Add your own here; keep them procedural
(noise, voronoi, wave, geometry masks) so the film stays code only.
"""
import bpy
from .nodes import new_material, Tree


def _obj(t, scale=1.0):
    return t.coord("Object") if scale == 1.0 else t.vmath("SCALE", t.coord("Object"), scale=scale)


def updown(t):
    """+1 on faces pointing up, -1 down (world normal z)."""
    _, _, nz = t.sep(t.geometry("Normal"))
    return nz



# -------------------------------------------------------------- background
def distance_haze(name, color, haze_col=(1.0, 0.70, 0.42), near=50.0, far=3000.0, emit=1.0,
                  rough=0.9):
    """Distant silhouettes fading into warm air (aerial perspective faked in-shader)."""
    m, t = new_material(name)
    dist = t.node("ShaderNodeCameraData").outputs["View Distance"]
    f = t.pow(t.maprange(dist, near, far), 0.7)
    diff = t.principled(base_color=color, roughness=rough)
    em = t.node("ShaderNodeEmission", {"Color": haze_col, "Strength": emit})
    t.out(t.mix_shader(f, diff, em))
    return m


def dirt_ground(name="Dirt", color=(0.42, 0.31, 0.20)):
    m, t = new_material(name)
    co = t.coord("Object")
    n = t.noise(co, scale=3, detail=6)
    n2 = t.noise(co, scale=40, detail=4)
    col = t.mix(n, (color[0] * 0.7, color[1] * 0.7, color[2] * 0.7), (color[0] * 1.15, color[1] * 1.1, color[2] * 1.05))
    col = t.mix(t.mul(n2, 0.4), col, (0.30, 0.22, 0.15))
    nrm = t.bump(t.add(n2, t.noise(co, scale=400, detail=2)), 0.5, 0.01)
    t.out(t.principled(base_color=col, roughness=0.95, normal=nrm))
    return m


def turf(name="Turf", green=(0.05, 0.09, 0.025), straw=(0.30, 0.24, 0.11), earth=(0.20, 0.16, 0.12)):
    """Ground under grass: mottled greens, dry straw patches, bare earth on steep faces."""
    m, t = new_material(name)
    co = _obj(t)
    n = t.noise(co, scale=0.08, detail=6)
    n2 = t.noise(co, scale=0.9, detail=4)
    col = t.mix(t.smoothstep(n, 0.35, 0.65), (green[0] * 0.7, green[1] * 0.7, green[2] * 0.7),
                (green[0] * 2.2, green[1] * 1.6, green[2] * 1.4))
    col = t.mix(t.mul(t.smoothstep(n2, 0.55, 0.75), 0.5), col, straw)
    steep = t.sub(1.0, t.sep(t.geometry("Normal"))[2])
    col = t.mix(t.smoothstep(steep, 0.25, 0.5), col, earth)
    nrm = t.bump(t.noise(co, scale=40, detail=3), 0.3, 0.02)
    t.out(t.principled(base_color=col, roughness=0.9, normal=nrm))
    return m
