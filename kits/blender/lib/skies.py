"""Painted procedural skies as world shaders (no volumes: they cost almost nothing).

Clouds are several layers projected onto horizontal 'ceilings' at different heights, so
they compress toward the horizon with real perspective. Each layer is shaded by sampling
its density again a little toward the light (a cheap self-shadow), which gives lit
edges and dark bases. A gap, lightning, rain curtains and sun rays are added in
direction space."""
import math
import bpy

from . import nodes


def _dir(t):
    D = t.vmath("NORMALIZE", t.node("ShaderNodeTexCoord").outputs["Generated"])
    return D


def _vec_toward(t, az_deg, el_deg):
    a, e = math.radians(az_deg), math.radians(el_deg)
    return (math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))


def _ang_dist(t, D, v):
    """1 - dot(D, v): 0 at the direction, grows away from it."""
    return t.sub(1.0, t.vmath("DOT_PRODUCT", D, v))


def cloud_layer(t, D, height, scale, coverage, seed, warp=0.6, light_uv=(0.0, 0.0),
                stretch=(1.0, 1.0), detail=7, sharp=0.10, gap_mask=None, drift=(0, 0)):
    """Returns (density, lit) sockets for one cloud layer."""
    x, y, z = t.sep(D)
    zc = t.add(t.math("MAXIMUM", z, 0.0), 0.045)
    u = t.mul(t.math("DIVIDE", x, zc), height * stretch[0])
    v = t.mul(t.math("DIVIDE", y, zc), height * stretch[1])
    u = t.add(u, drift[0])
    v = t.add(v, drift[1])
    P = t.comb(u, v, float(seed))
    wn = t.node("ShaderNodeTexNoise", {"Vector": P, "Scale": scale * 0.5, "Detail": 3.0})
    Pw = t.add_vec(P, t.vmath("SCALE", t.vmath("SUBTRACT", wn.outputs["Color"], (0.5, 0.5, 0.5)),
                                scale=warp / max(scale, 1e-3) * 2.0)) if hasattr(t, "add_vec") else \
        t.vmath("ADD", P, t.vmath("SCALE", t.vmath("SUBTRACT", wn.outputs["Color"], (0.5, 0.5, 0.5)),
                                  scale=warp / max(scale, 1e-3) * 2.0))
    n1 = t.noise(Pw, scale=scale, detail=detail, rough=0.62, lac=2.1)
    Pl = t.vmath("ADD", Pw, (light_uv[0] / scale, light_uv[1] / scale, 0.0))
    n2 = t.noise(Pl, scale=scale, detail=detail, rough=0.62, lac=2.1)
    cov = coverage
    if gap_mask is not None:
        cov = t.sub(coverage, gap_mask)
    lo = t.sub(1.0, cov)
    dens = t.smoothstep(n1, t.sub(lo, sharp * 0.5), t.add(lo, sharp * 0.5))
    dens_l = t.smoothstep(n2, t.sub(lo, sharp * 0.5), t.add(lo, sharp * 0.5))
    # lit where the density toward the light is lower (we see the cloud's lit flank)
    lit = t.math("MAXIMUM", t.sub(dens, t.mul(dens_l, 0.9)), 0.0)
    lit = t.smoothstep(lit, 0.0, 0.2)
    # fade layer toward the horizon (haze) and overhead
    fade = t.smoothstep(z, -0.004, 0.025)
    dens = t.mul(dens, fade)
    return dens, lit, n1


def cloud_wall(t, D, seed, scale=10.0, base_el=0.0, top_el=0.25, top_var=0.12, coverage=0.55,
               light_dir=(0.0, 1.0), light_eps=0.06, detail=8, billow=True):
    """Towering cloud masses in (azimuth, elevation) space: a silhouette that rises and
    falls with azimuth, billowy inside, shaded by sampling toward the light."""
    x, y, z = t.sep(D)
    az = t.math("ARCTAN2", x, y)
    el = t.math("ARCSINE", t.math("MINIMUM", t.math("MAXIMUM", z, -1.0), 1.0))

    def dens_at(daz, del_):
        a = t.add(az, daz)
        e = t.add(el, del_)
        P = t.comb(t.mul(a, scale), t.mul(e, scale * 1.4), float(seed))
        wn = t.node("ShaderNodeTexNoise", {"Vector": P, "Scale": 0.6, "Detail": 3.0})
        Pw = t.vmath("ADD", P, t.vmath("SCALE", t.vmath("SUBTRACT", wn.outputs["Color"], (0.5, 0.5, 0.5)), scale=1.2))
        n = t.noise(Pw, scale=1.0, detail=detail, rough=0.6)
        if billow:
            n = t.sub(1.0, t.math("ABSOLUTE", t.sub(t.mul(n, 2.0), 1.0)))
            n = t.mul(n, n)
        top = t.add(top_el, t.mul(t.sub(t.noise(t.comb(t.mul(a, scale * 0.25), float(seed), 0.0),
                                               scale=1.0, detail=4), 0.5), top_var * 2))
        h = t.smoothstep(e, top, t.sub(top, 0.06))            # 1 below the top line
        h = t.mul(h, t.smoothstep(e, base_el - 0.02, base_el + 0.01))
        d = t.smoothstep(t.mul(n, h), 1.0 - coverage - 0.08, 1.0 - coverage + 0.08)
        return d, n
    d0, n0 = dens_at(0.0, 0.0)
    d1, _ = dens_at(light_dir[0] * light_eps, light_dir[1] * light_eps)
    lit = t.smoothstep(t.math("MAXIMUM", t.sub(d0, d1), 0.0), 0.0, 0.5)
    return d0, lit, n0


def _soft_layer(t, P, scale, coverage, soft, detail=8, seed=0.0):
    wn = t.node("ShaderNodeTexNoise", {"Vector": P, "Scale": scale * 0.35, "Detail": 2.0})
    Pw = t.vmath("ADD", P, t.vmath("SCALE", t.vmath("SUBTRACT", wn.outputs["Color"], (0.5, 0.5, 0.5)),
                                    scale=1.6 / scale))
    n = t.noise(Pw, scale=scale, detail=detail, rough=0.58, lac=2.2)
    lo = 1.0 - coverage
    return t.smoothstep(n, lo - soft, lo + soft), n, Pw


def _value(t, name, v):
    n = t.node("ShaderNodeValue")
    n.name = name
    n.label = name
    n.outputs[0].default_value = v
    return n.outputs[0]


def storm_sky(world, gap_az=8.0, gap_el=4.0, lightning=(-35.0, 12.0, 6.0), strength=1.0,
              gap_width=0.2, wall_top=0.28, debug=None, tree=None, return_col=False, scud_cov=0.86,
              gap_rag=0.0, scud_lit=0.0):
    """Dusk storm: a dark towering wall of cloud with a torn band of cold light low behind
    the lighthouse, softer ragged layers overhead, lightning glowing inside one bank, rain
    curtains under the base."""
    if tree is None:
        world.use_nodes = True
        t = nodes.Tree(world.node_tree)
        for n in list(t.N):
            t.N.remove(n)
    else:
        t = tree
    D = _dir(t)
    x, y, z = t.sep(D)
    az0 = t.math("ARCTAN2", x, y)
    el = t.math("ARCSINE", t.math("MINIMUM", t.math("MAXIMUM", z, -1.0), 1.0))
    drift = _value(t, "StormDrift", 0.0)        # radians of cloud travel (animated per frame)
    flash = _value(t, "Flash", 0.0)             # lightning flash 0..1 (animated per frame)
    az = t.add(az0, drift)
    ga, ge = math.radians(gap_az), math.radians(gap_el)
    daz = t.sub(az0, ga)
    # ---- clear dusk sky behind everything
    sky = t.ramp(t.math("MAXIMUM", el, 0.0), [(0.0, (0.30, 0.34, 0.42)), (0.05, (0.14, 0.16, 0.30)),
                                               (0.25, (0.05, 0.05, 0.14)), (1.0, (0.02, 0.02, 0.06))])
    # ---- the torn gap: a ragged lens of clear sky low over the horizon
    rag = t.noise(t.comb(t.mul(az, 7.0), t.mul(el, 22.0), 31.0), scale=1.0, detail=7, rough=0.62)
    rag2 = t.noise(t.comb(t.mul(az, 25.0), t.mul(el, 60.0), 7.0), scale=1.0, detail=4)
    az_f = t.math("EXPONENT", t.mul(t.mul(daz, daz), -1.0 / gap_width ** 2))
    gtop = t.add(ge, t.mul(t.sub(rag, 0.5), 0.10))
    gap = t.mul(t.smoothstep(el, t.add(gtop, 0.006), t.sub(gtop, 0.014)), t.smoothstep(el, -0.004, 0.006))
    # gap_rag > 0 tears the gap's side edges so they are never a vertical line
    gap = t.mul(gap, t.smoothstep(t.add(az_f, t.mul(t.sub(rag2, 0.5), gap_rag)), 0.05, 0.4))
    holes = t.smoothstep(t.noise(t.comb(t.mul(az, 14.0), t.mul(el, 40.0), 3.0), scale=1.0, detail=5), 0.38, 0.55)
    gap = t.mul(gap, t.mul(holes, t.add(0.75, t.mul(rag2, 0.5))))
    gap = t.math("MINIMUM", gap, 1.0)
    gap_col = t.ramp(t.mul(gap, t.smoothstep(el, t.add(gtop, 0.01), t.sub(gtop, 0.05))),
                     [(0.0, (0.42, 0.32, 0.72)), (0.3, (0.95, 0.42, 0.46)), (0.65, (1.0, 0.66, 0.36)),
                      (1.0, (1.0, 0.86, 0.58))])
    sky = t.mix(gap, sky, t.mul(gap_col, 1.6) if False else gap_col)
    # ---- the wall: big billowing masses, darker cores, rims lit from the gap
    P = t.comb(t.mul(az, 4.2), t.mul(el, 6.5), 3.0)
    top = t.add(wall_top, t.mul(t.sub(t.noise(t.comb(t.mul(az, 1.6), 5.0, 0.0), scale=1.0, detail=5), 0.5), 0.35))
    hmask = t.smoothstep(el, top, t.sub(top, 0.12))
    dw, nw, Pw = _soft_layer(t, P, 1.0, 0.86, 0.3, detail=9)
    dw = t.mul(dw, hmask)
    # light from the gap: sample density a little toward the gap (down / toward ga)
    Pl = t.vmath("ADD", Pw, t.comb(t.mul(t.math("SINE", t.mul(daz, -1.0)), 0.06), -0.10, 0.0))
    nl = t.noise(Pl, scale=1.0, detail=9, rough=0.58, lac=2.2)
    rim = t.smoothstep(t.sub(nw, nl), 0.0, 0.25)
    prox = t.math("EXPONENT", t.mul(t.add(t.mul(daz, daz), t.mul(el, el)), -1.0 / 0.035))
    rim = t.mul(rim, t.add(0.02, t.mul(prox, 0.9)))
    # shading from the billow structure: lumps facing down/out are lighter, folds dark
    shade = t.smoothstep(nw, 0.25, 0.8)
    fine = t.noise(t.vmath("SCALE", Pw, scale=3.0), scale=1.0, detail=6, rough=0.6)
    shade = t.add(shade, t.mul(t.sub(fine, 0.5), 0.35))
    low = t.smoothstep(el, 0.0, 0.12)                       # far/low = hazier
    wcol = t.ramp(shade, [(0.0, (0.006, 0.005, 0.02)), (0.45, (0.022, 0.018, 0.06)),
                          (0.8, (0.07, 0.055, 0.14)), (1.0, (0.13, 0.10, 0.22))])
    rim_col = t.mix(prox, (0.26, 0.22, 0.46), (0.95, 0.62, 0.55))
    wcol = t.mix(rim, wcol, rim_col)
    wcol = t.mix(t.mul(t.sub(1.0, low), 0.55), wcol, (0.04, 0.12, 0.14))
    col = t.mix(t.mul(dw, t.sub(1.0, gap)), sky, wcol)
    # a second, more distant wall in front of the gap glow: depth layering
    P2 = t.comb(t.mul(az, 9.0), t.mul(el, 16.0), 17.0)
    d2, n2, _ = _soft_layer(t, P2, 1.0, 0.5, 0.18, detail=8)
    top2 = t.add(0.03, t.mul(t.sub(t.noise(t.comb(t.mul(az, 5.0), 9.0, 0.0), scale=1.0, detail=4), 0.5), 0.05))
    d2 = t.mul(d2, t.smoothstep(el, top2, t.sub(top2, 0.01)))
    col = t.mix(t.mul(d2, 0.85), col, t.mix(t.smoothstep(n2, 0.4, 0.8), (0.10, 0.20, 0.22), (0.04, 0.09, 0.11)))
    # ---- overhead scud: soft ragged layer projected on a ceiling (perspective)
    zc = t.add(t.math("MAXIMUM", z, 0.0), 0.06)
    Pc = t.comb(t.add(t.mul(t.math("DIVIDE", x, zc), 1.0), t.mul(drift, 8.0)),
                t.mul(t.math("DIVIDE", y, zc), 0.5), 9.0)
    dc, nc, _ = _soft_layer(t, Pc, 0.5, scud_cov, 0.35, detail=9)
    dc = t.mul(dc, t.smoothstep(el, 0.10, 0.30))
    ccol = t.mix(t.smoothstep(nc, 0.4, 0.9), (0.06, 0.045, 0.12), (0.012, 0.01, 0.035))
    if scud_lit > 0:
        # lit undersides and edges for racing overhead cloud (sampled toward the gap / flash)
        Pc2 = t.comb(t.add(t.add(t.mul(t.math("DIVIDE", x, zc), 1.0), t.mul(drift, 8.0)), 0.06),
                     t.add(t.mul(t.math("DIVIDE", y, zc), 0.5), 0.06), 9.0)
        _, nc2, _ = _soft_layer(t, Pc2, 0.5, scud_cov, 0.35, detail=9)
        rimc = t.smoothstep(t.sub(nc, nc2), 0.0, 0.08)
        fine = t.noise(t.vmath("SCALE", Pc, scale=3.0), scale=1.0, detail=6)
        ccol = t.mix(t.mul(t.smoothstep(fine, 0.4, 0.8), 0.5 * scud_lit), ccol, (0.09, 0.08, 0.17))
        ccol = t.mix(t.mul(rimc, scud_lit), ccol, (0.30, 0.28, 0.48))
        ccol = t.mix(t.math("MINIMUM", t.mul(flash, t.mul(rimc, 2.0)), 1.0), ccol, (0.75, 0.82, 1.0), blend="ADD")
    col = t.mix(dc, col, ccol)
    # ---- lightning inside a bank
    if lightning is not None:
        la, le = math.radians(lightning[0]), math.radians(lightning[1])
        dd = t.add(t.mul(t.sub(az, la), t.sub(az, la)), t.mul(t.mul(t.sub(el, le), t.sub(el, le)), 2.0))
        blob = t.math("EXPONENT", t.mul(dd, -1.0 / 0.0005))
        veins = t.smoothstep(t.noise(t.vmath("SCALE", Pw, scale=2.0), scale=1.0, detail=6), 0.45, 0.7)
        inner = t.mul(t.mul(blob, t.add(0.1, t.mul(veins, 0.9))), lightning[2])
        inner = t.mul(inner, dw)
        col = t.mix(t.math("MINIMUM", inner, 1.0), col, (0.55, 0.72, 1.0), blend="ADD")
    # a flash lights the whole cloud deck from inside for a few frames
    deck = t.mul(flash, t.add(0.15, t.mul(t.smoothstep(nw, 0.35, 0.8), 0.6)))
    col = t.mix(t.math("MINIMUM", deck, 1.0), col, (0.55, 0.62, 0.95), blend="ADD")
    # ---- rain curtains below the base: slanted, soft
    slant = t.add(t.mul(az, 30.0), t.mul(el, 14.0))
    curtain = t.noise(t.comb(slant, t.mul(el, 2.0), 5.0), scale=1.0, detail=5)
    band = t.mul(t.smoothstep(el, -0.002, 0.01), t.smoothstep(el, 0.14, 0.04))
    rain = t.mul(t.smoothstep(curtain, 0.52, 0.72), band)
    col = t.mix(t.mul(rain, t.mul(0.45, t.sub(1.0, gap))), col, (0.07, 0.13, 0.15))
    col = t.mix(t.mul(rain, t.mul(gap, 0.4)), col, (0.85, 0.62, 0.55))
    # teal cast in the low cloud and rain near the horizon (away from the gap)
    lowband = t.mul(t.smoothstep(el, 0.07, 0.0), t.sub(1.0, gap))
    col = t.mix(t.mul(lowband, 0.45), col, t.mul(col, (0.55, 1.25, 1.25)) if False else
                t.node("ShaderNodeMix", {6: col, 7: (0.45, 1.3, 1.25), 0: 1.0}, data_type="RGBA",
                       blend_type="MULTIPLY").outputs[2])
    below = t.smoothstep(el, 0.0, -0.02)
    col = t.mix(below, col, (0.01, 0.015, 0.018))
    if debug:
        col = {"wall": dw, "hmask": hmask, "gap": gap, "scud": dc, "rim": rim}[debug]
    if return_col:
        return col
    bg = t.node("ShaderNodeBackground", {"Color": col, "Strength": strength})
    out = t.node("ShaderNodeOutputWorld")
    t.set(out.inputs["Surface"], bg.outputs[0])
    return t


def dawn_sky(world, sun_az=-14.0, sun_el=3.0, strength=1.0, debug=None, tree=None, return_col=False):
    """Clearing dawn: soft blue above, peach and gold low around the sun, broken cloud lit
    pink and gold from below, crepuscular rays fanning from a gap, a small sun disc."""
    if tree is None:
        world.use_nodes = True
        t = nodes.Tree(world.node_tree)
        for n in list(t.N):
            t.N.remove(n)
    else:
        t = tree
    D = _dir(t)
    x, y, z = t.sep(D)
    az = t.math("ARCTAN2", x, y)
    ddrift = _value(t, "DawnDrift", 0.0)
    el = t.math("ARCSINE", t.math("MINIMUM", t.math("MAXIMUM", z, -1.0), 1.0))
    sa, se = math.radians(sun_az), math.radians(sun_el)
    sv = _vec_toward(t, sun_az, sun_el)
    sd = _ang_dist(t, D, sv)                     # 0 at the sun
    near = t.math("EXPONENT", t.mul(sd, -40.0))  # warm region around the sun
    glow = t.math("EXPONENT", t.mul(sd, -700.0))
    core = t.math("EXPONENT", t.mul(sd, -5000.0))
    zpos = t.math("MAXIMUM", el, 0.0)
    blue = t.ramp(zpos, [(0.0, (0.75, 0.52, 0.55)), (0.05, (0.50, 0.45, 0.66)), (0.18, (0.22, 0.36, 0.70)),
                         (1.0, (0.10, 0.22, 0.56))])
    warm = t.ramp(zpos, [(0.0, (1.0, 0.62, 0.30)), (0.08, (1.0, 0.52, 0.40)), (0.3, (0.75, 0.48, 0.60)),
                         (1.0, (0.40, 0.45, 0.70))])
    col = t.mix(near, blue, warm)
    col = t.mix(t.mul(glow, 0.45), col, (1.0, 0.78, 0.5), blend="ADD")
    # broken clouds: two layers, lit from below by the low sun
    P = t.comb(t.mul(t.add(az, ddrift), 3.2), t.mul(el, 5.0), 41.0)
    d1, n1, Pw = _soft_layer(t, P, 1.0, 0.56, 0.14, detail=8)
    band = t.mul(t.smoothstep(el, 0.03, 0.08), t.smoothstep(el, 0.55, 0.3))
    d1 = t.mul(d1, band)
    Pl = t.vmath("ADD", Pw, (0.0, -0.08, 0.0))                  # toward the sun = downward
    nl = t.noise(Pl, scale=1.0, detail=8, rough=0.58, lac=2.2)
    under = t.smoothstep(t.sub(n1, nl), 0.0, 0.12)               # undersides catch the light
    thick = t.smoothstep(n1, 0.45, 0.85)
    c_sh = t.mix(near, (0.13, 0.13, 0.21), (0.34, 0.20, 0.24))  # shadowed cloud body
    near2 = t.math("EXPONENT", t.mul(sd, -10.0))
    c_lit = t.mix(near2, (0.95, 0.50, 0.58), (1.0, 0.62, 0.25))  # pink -> gold edges
    ccol = c_sh
    ccol = t.mix(t.mul(under, t.add(0.6, t.mul(near, 0.6))), ccol, c_lit)
    ccol = t.mix(t.mul(glow, 0.7), ccol, (1.0, 0.86, 0.6), blend="ADD")   # silver-gold lining near sun
    col = t.mix(d1, col, ccol)
    # high thin streaks catching pink
    P2 = t.comb(t.mul(t.add(az, t.mul(ddrift, 0.6)), 1.2), t.mul(el, 9.0), 13.0)
    d2, n2, _ = _soft_layer(t, P2, 1.0, 0.4, 0.2, detail=6)
    d2 = t.mul(d2, t.smoothstep(el, 0.25, 0.45))
    col = t.mix(t.mul(d2, 0.3), col, t.mix(near, (0.55, 0.45, 0.58), (1.0, 0.70, 0.55)))
    # crepuscular rays fanning up from the sun through the gap
    ang = t.math("ARCTAN2", t.sub(el, se), t.sub(az, sa))
    rays = t.noise(t.comb(t.mul(ang, 5.0), 3.0, 0.0), scale=1.0, detail=1)
    rays = t.mul(t.smoothstep(rays, 0.5, 0.75), t.mul(t.math("EXPONENT", t.mul(sd, -14.0)),
                                                       t.smoothstep(el, se, se + 0.05)))
    # (crepuscular ray streaks cut after review: read as lens scratches)
    # the sun itself, sitting just above a low bank
    core2 = t.math("EXPONENT", t.mul(sd, -60000.0))
    col = t.mix(t.math("MINIMUM", t.add(t.mul(core2, 6.0), t.mul(core, 0.6)), 1.0), col, (1.0, 0.95, 0.85), blend="ADD")
    below = t.smoothstep(el, 0.0, -0.02)
    col = t.mix(below, col, (0.05, 0.06, 0.07))
    if debug:
        col = {"clouds": d1, "rays": rays}[debug]
    if return_col:
        return col
    bg = t.node("ShaderNodeBackground", {"Color": col, "Strength": strength})
    out = t.node("ShaderNodeOutputWorld")
    t.set(out.inputs["Surface"], bg.outputs[0])
    return t


def storm_to_dawn_sky(world, storm_kw, dawn_kw, strength_storm=0.65, strength_dawn=0.9):
    """One world holding both skies, mixed by the Value node 'SkyBlend' (0 storm, 1 dawn).
    The clear dawn shows through first where the storm cover is thinnest (a torn opening)."""
    world.use_nodes = True
    t = nodes.Tree(world.node_tree)
    for n in list(t.N):
        t.N.remove(n)
    cs = storm_sky(world, tree=t, return_col=True, **storm_kw)
    cd = dawn_sky(world, tree=t, return_col=True, **dawn_kw)
    blend = _value(t, "SkyBlend", 0.0)
    D = _dir(t)
    x, y, z = t.sep(D)
    tear = t.noise(t.comb(t.mul(t.math("ARCTAN2", x, y), 3.0), t.mul(z, 6.0), 77.0), scale=1.0, detail=4)
    # the opening spreads from the torn areas as blend rises
    f = t.smoothstep(t.add(t.mul(tear, 0.6), t.mul(blend, 1.3)), 0.75, 1.05)
    cs_s = t.mul(cs, strength_storm) if False else t.node("ShaderNodeMix", {6: cs, 7: (strength_storm,) * 3, 0: 1.0},
                                                         data_type="RGBA", blend_type="MULTIPLY").outputs[2]
    cd_s = t.node("ShaderNodeMix", {6: cd, 7: (strength_dawn,) * 3, 0: 1.0},
                  data_type="RGBA", blend_type="MULTIPLY").outputs[2]
    col = t.mix(f, cs_s, cd_s)
    bg = t.node("ShaderNodeBackground", {"Color": col, "Strength": 1.0})
    out = t.node("ShaderNodeOutputWorld")
    t.set(out.inputs["Surface"], bg.outputs[0])
    return t
