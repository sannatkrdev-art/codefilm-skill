"""Low golden sun, procedural sky, haze volumes and dust motes."""
import bpy
import math
import numpy as np
from mathutils import Vector, Euler

from . import nodes, geo


def sun_vector(elevation_deg, azimuth_deg):
    """Unit vector pointing FROM the scene TOWARD the sun.
    azimuth 0 = +Y, 90 = +X (clockwise seen from above)."""
    e = math.radians(elevation_deg)
    a = math.radians(azimuth_deg)
    return Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))


def sky_world(elevation_deg=6.0, azimuth_deg=0.0, strength=0.25, air=1.0, aerosol=3.0,
              ozone=1.0, sun_disc=False, ground_tint=(0.35, 0.22, 0.12), haze_mix=0.25,
              haze_color=(1.0, 0.62, 0.32)):
    """Blender Sky Texture (multiple scattering) as the world.

    The sky's own sun disc is off by default: a Sun lamp lights the scene so
    shadows are clean and sampling is fast. `haze_mix` blends a warm dust colour
    into the low sky so the horizon reads as hazy desert air, not clear blue.
    """
    world = bpy.context.scene.world
    world.use_nodes = True
    t = nodes.Tree(world.node_tree)
    for n in list(t.N):
        t.N.remove(n)
    sky = t.node("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_disc = sun_disc
    sky.sun_elevation = math.radians(elevation_deg)
    # Sky Texture rotation: measured from +Y going counter-clockwise? We match the
    # lamp by using the same direction vector (checked visually in round 1).
    sky.sun_rotation = math.radians(-azimuth_deg) % (2 * math.pi)
    sky.air_density = air
    sky.aerosol_density = aerosol
    sky.ozone_density = ozone
    try:
        sky.altitude = 200.0
    except Exception:
        pass
    # Height above horizon of the view direction -> haze band near the horizon.
    view = t.coord("Generated")
    _, _, z = t.sep(t.vmath("NORMALIZE", t.node("ShaderNodeTexCoord").outputs["Generated"]))
    band = t.math("POWER", t.sub(1.0, t.math("ABSOLUTE", z), clamp=True), 6.0)
    hz = t.mul(band, haze_mix)
    # Below the horizon: warm dusty ground colour instead of black.
    below = t.smoothstep(z, 0.02, -0.03)
    col = t.mix(hz, sky.outputs["Color"], t.mul(t.bright(haze_color, 0, 0), 0.6), blend="SCREEN")
    col = t.mix(below, col, ground_tint)
    bg = t.node("ShaderNodeBackground", {"Color": col, "Strength": strength})
    out = t.node("ShaderNodeOutputWorld")
    t.set(out.inputs["Surface"], bg.outputs[0])
    return world, sky


def sun_lamp(elevation_deg, azimuth_deg, strength=5.0, color=(1.0, 0.62, 0.30), angle_deg=0.6,
             name="Sun"):
    ld = bpy.data.lights.new(name, "SUN")
    ld.energy = strength
    ld.color = color
    ld.angle = math.radians(angle_deg)
    ob = bpy.data.objects.new(name, ld)
    bpy.context.scene.collection.objects.link(ob)
    d = sun_vector(elevation_deg, azimuth_deg)
    # A sun lamp shines along its local -Z.
    ob.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    return ob


def area_lamp(loc, target, size=0.5, size_y=None, energy=10.0, color=(1, 1, 1), name="Area",
              spread_deg=180.0, visible=False, shape=None):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.color = color
    ld.shape = shape or ("RECTANGLE" if size_y else "SQUARE")
    ld.size = size
    if size_y:
        ld.size_y = size_y
    ld.spread = math.radians(spread_deg)
    ob = bpy.data.objects.new(name, ld)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = Vector(loc)
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    ob.visible_camera = visible
    ob.visible_glossy = True
    return ob


def haze_box(center, size, density=0.02, anisotropy=0.7, color=(1.0, 0.9, 0.8),
             noise_scale=1.5, noise_amount=0.6, name="Haze", absorption=0.0, homogeneous=False):
    """A box of Principled Volume with drifting noise clumps (forward scattering)."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=center)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = size
    m, t = nodes.new_material(name + "_vol")
    if homogeneous:
        # constant density: Cycles samples it analytically (no ray marching) -> cheap
        dens = density
    else:
        n = t.noise(t.coord("Object"), scale=noise_scale, detail=3, rough=0.55)
        clump = t.maprange(n, 0.3, 0.75, 1.0 - noise_amount, 1.0 + noise_amount)
        dens = t.mul(clump, density)
    vol = t.node("ShaderNodeVolumePrincipled", {"Color": color, "Density": dens,
                                                "Anisotropy": anisotropy,
                                                "Absorption Color": (0.8, 0.6, 0.4)})
    t.out(volume=vol)
    ob.data.materials.append(m)
    ob.visible_shadow = False
    return ob


def dust_motes(name, center, size, count=300, r_range=(0.00008, 0.00025), seed=1,
               brightness=1.0, avoid=None):
    """Tiny pale specks; the sun backlights them and the lens turns them into bokeh."""
    rng = np.random.default_rng(seed)
    c = np.asarray(center)
    s = np.asarray(size)
    pts = c + (rng.uniform(-0.5, 0.5, (count * 2, 3)) * s)
    if avoid is not None:
        pts = pts[~avoid(pts)]
    pts = pts[:count]
    rad = np.exp(rng.uniform(np.log(r_range[0]), np.log(r_range[1]), len(pts)))
    m, t = nodes.new_material(name + "_mat")
    # Dust is translucent, forward-scattering: translucent + a little diffuse.
    tr = t.node("ShaderNodeBsdfTranslucent", {"Color": (0.95 * brightness, 0.82 * brightness,
                                                        0.62 * brightness)})
    df = t.node("ShaderNodeBsdfDiffuse", {"Color": (0.6, 0.5, 0.38)})
    t.out(t.mix_shader(0.35, tr, df))
    ob = geo.scatter_spheres(name, pts, rad, material=m, subdiv=1)
    ob.visible_shadow = False
    return ob


def link_light(light_ob, receivers, name=None):
    """Light linking: the lamp only lights `receivers` (e.g. an eye glint lamp)."""
    coll = bpy.data.collections.new(name or (light_ob.name + "_recv"))
    for r in receivers:
        coll.objects.link(r)
    light_ob.light_linking.receiver_collection = coll
    return coll
