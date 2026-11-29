"""Tiny helper for building shader node trees from Python.

    m, t = new_material("Felt")
    n = t.noise(t.coord("Object"), scale=40, detail=6)
    t.out(t.principled(base_color=t.ramp(n, [...])))

Any input value may be a number, a tuple, a NodeSocket or a Node (its first
output is used). Keyword names map to socket names: base_color -> "Base Color".
"""
import bpy

SOCKET_ALIASES = {
    "ior": "IOR",
    "sss_weight": "Subsurface Weight",
    "sss_radius": "Subsurface Radius",
    "sss_scale": "Subsurface Scale",
    "sss_ior": "Subsurface IOR",
    "sss_aniso": "Subsurface Anisotropy",
    "spec": "Specular IOR Level",
}


def sock_name(k):
    if k in SOCKET_ALIASES:
        return SOCKET_ALIASES[k]
    return " ".join("IOR" if w == "ior" else w.capitalize() for w in k.split("_"))


def new_material(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    return m, Tree(nt)


class Tree:
    def __init__(self, nt):
        self.nt = nt
        self.N = nt.nodes
        self.L = nt.links

    # ---------------------------------------------------------------- basics
    def _sock_out(self, v, prefer=None):
        if isinstance(v, bpy.types.Node):
            if prefer and prefer in v.outputs:
                return v.outputs[prefer]
            for o in v.outputs:
                if o.enabled:
                    return o
            return v.outputs[0]
        return v

    def set(self, sock, v):
        v = self._sock_out(v)
        if isinstance(v, bpy.types.NodeSocket):
            self.L.new(v, sock)
            return
        dv = sock.default_value
        try:
            n = len(dv)
        except TypeError:
            n = 0
        if n and not hasattr(v, "__len__"):
            v = [v] * n
        if n == 4 and len(v) == 3:
            v = (v[0], v[1], v[2], 1.0)
        sock.default_value = v

    def node(self, typ, inputs=None, **props):
        n = self.N.new(typ)
        for k, val in props.items():
            setattr(n, k, val)
        if inputs:
            for k, val in inputs.items():
                if val is None:
                    continue
                if isinstance(k, int):
                    self.set(n.inputs[k], val)
                else:
                    self.set(n.inputs[k], val)
        return n

    def inp(self, node, **kw):
        for k, v in kw.items():
            if v is None:
                continue
            self.set(node.inputs[sock_name(k)], v)
        return node

    # ------------------------------------------------------------ coordinates
    def coord(self, kind="Object"):
        return self.node("ShaderNodeTexCoord").outputs[kind]

    def geometry(self, out):
        return self.node("ShaderNodeNewGeometry").outputs[out]

    def attr(self, name, out="Fac"):
        n = self.node("ShaderNodeAttribute", attribute_name=name)
        return n.outputs[out]

    def mapping(self, vec, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
        return self.node("ShaderNodeMapping", {"Vector": vec, "Location": loc,
                                                "Rotation": rot, "Scale": scale}).outputs[0]

    # ---------------------------------------------------------------- textures
    def noise(self, vec=None, scale=5.0, detail=2.0, rough=0.5, lac=2.0, dist=0.0,
              dims="3D", ntype="FBM", w=None, out="Fac", normalize=True):
        n = self.node("ShaderNodeTexNoise", noise_dimensions=dims, noise_type=ntype,
                      normalize=normalize)
        self.inp(n, vector=vec, scale=scale, detail=detail, roughness=rough,
                 lacunarity=lac, distortion=dist)
        if w is not None:
            self.set(n.inputs["W"], w)
        return n.outputs[out]

    def voronoi(self, vec=None, scale=5.0, rand=1.0, feature="F1", metric="EUCLIDEAN",
                dims="3D", out="Distance", detail=0.0, smooth=1.0, exponent=0.5, w=None):
        n = self.node("ShaderNodeTexVoronoi", voronoi_dimensions=dims, feature=feature,
                      distance=metric)
        self.inp(n, vector=vec, scale=scale, randomness=rand, detail=detail)
        if feature == "SMOOTH_F1":
            self.set(n.inputs["Smoothness"], smooth)
        if metric == "MINKOWSKI":
            self.set(n.inputs["Exponent"], exponent)
        if w is not None:
            self.set(n.inputs["W"], w)
        return n.outputs[out]

    def wave(self, vec=None, scale=5.0, dist=0.0, detail=2.0, dscale=1.0, droughness=0.5,
             wtype="BANDS", direction="X", profile="SIN", phase=0.0, out="Color"):
        n = self.node("ShaderNodeTexWave", wave_type=wtype, wave_profile=profile)
        if wtype == "BANDS":
            n.bands_direction = direction
        else:
            n.rings_direction = direction
        self.inp(n, vector=vec, scale=scale, distortion=dist, detail=detail,
                 detail_scale=dscale, detail_roughness=droughness, phase_offset=phase)
        return n.outputs[out]

    def gradient(self, vec, gtype="LINEAR"):
        return self.node("ShaderNodeTexGradient", {"Vector": vec}, gradient_type=gtype).outputs["Fac"]

    # ------------------------------------------------------------------- math
    def math(self, op, a, b=None, c=None, clamp=False):
        n = self.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        self.set(n.inputs[0], a)
        if b is not None:
            self.set(n.inputs[1], b)
        if c is not None:
            self.set(n.inputs[2], c)
        return n.outputs[0]

    def add(self, a, b, clamp=False):
        return self.math("ADD", a, b, clamp=clamp)

    def sub(self, a, b, clamp=False):
        return self.math("SUBTRACT", a, b, clamp=clamp)

    def mul(self, a, b, clamp=False):
        return self.math("MULTIPLY", a, b, clamp=clamp)

    def madd(self, a, b, c, clamp=False):
        return self.math("MULTIPLY_ADD", a, b, c, clamp=clamp)

    def pow(self, a, b):
        return self.math("POWER", a, b)

    def smoothstep(self, x, lo, hi):
        n = self.node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP")
        self.set(n.inputs["Value"], x)
        self.set(n.inputs["From Min"], lo)
        self.set(n.inputs["From Max"], hi)
        return n.outputs["Result"]

    def maprange(self, x, fmin, fmax, tmin=0.0, tmax=1.0, clamp=True, interp="LINEAR"):
        n = self.node("ShaderNodeMapRange", interpolation_type=interp, clamp=clamp)
        self.set(n.inputs["Value"], x)
        self.set(n.inputs["From Min"], fmin)
        self.set(n.inputs["From Max"], fmax)
        self.set(n.inputs["To Min"], tmin)
        self.set(n.inputs["To Max"], tmax)
        return n.outputs["Result"]

    def vmath(self, op, a, b=None, c=None, scale=None, out=None):
        n = self.node("ShaderNodeVectorMath", operation=op)
        self.set(n.inputs[0], a)
        if b is not None:
            self.set(n.inputs[1], b)
        if c is not None:
            self.set(n.inputs[2], c)
        if scale is not None:
            self.set(n.inputs["Scale"], scale)
        if out:
            return n.outputs[out]
        return n.outputs["Value"] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else n.outputs["Vector"]

    def sep(self, vec):
        n = self.node("ShaderNodeSeparateXYZ", {"Vector": vec})
        return n.outputs["X"], n.outputs["Y"], n.outputs["Z"]

    def comb(self, x, y, z):
        return self.node("ShaderNodeCombineXYZ", {"X": x, "Y": y, "Z": z}).outputs[0]

    # ------------------------------------------------------------------ colour
    def ramp(self, fac, stops, interp="LINEAR", out="Color"):
        n = self.node("ShaderNodeValToRGB")
        cr = n.color_ramp
        cr.interpolation = interp

        def rgba(col):
            if not hasattr(col, "__len__"):
                col = (col, col, col)
            return (col[0], col[1], col[2], col[3] if len(col) > 3 else 1.0)
        stops = sorted(stops, key=lambda s: s[0])
        # the two default elements take the first and last stop; new() inserts the rest
        # in sorted order, so no element ever moves while we assign colours
        cr.elements[0].position = stops[0][0]
        cr.elements[0].color = rgba(stops[0][1])
        cr.elements[-1].position = stops[-1][0]
        cr.elements[-1].color = rgba(stops[-1][1])
        for pos, col in stops[1:-1]:
            el = cr.elements.new(pos)
            el.color = rgba(col)
        self.set(n.inputs["Fac"], fac)
        return n.outputs[out]

    def mix(self, fac, a, b, blend="MIX", clamp=True):
        n = self.node("ShaderNodeMix", data_type="RGBA", blend_type=blend, clamp_result=clamp)
        self.set(n.inputs[0], fac)
        self.set(n.inputs[6], a)
        self.set(n.inputs[7], b)
        return n.outputs[2]

    def mixf(self, fac, a, b):
        n = self.node("ShaderNodeMix", data_type="FLOAT")
        self.set(n.inputs[0], fac)
        self.set(n.inputs[2], a)
        self.set(n.inputs[3], b)
        return n.outputs[0]

    def hsv(self, col, h=0.5, s=1.0, v=1.0, fac=1.0):
        return self.node("ShaderNodeHueSaturation", {"Hue": h, "Saturation": s, "Value": v,
                                                      "Fac": fac, "Color": col}).outputs[0]

    def bright(self, col, bright=0.0, contrast=0.0):
        return self.node("ShaderNodeBrightContrast", {"Color": col, "Bright": bright,
                                                       "Contrast": contrast}).outputs[0]

    # ----------------------------------------------------------------- shading
    def bump(self, height, strength=1.0, distance=0.001, normal=None, invert=False):
        n = self.node("ShaderNodeBump", invert=invert)
        self.set(n.inputs["Height"], height)
        self.set(n.inputs["Strength"], strength)
        self.set(n.inputs["Distance"], distance)
        if normal is not None:
            self.set(n.inputs["Normal"], normal)
        return n.outputs["Normal"]

    def ao(self, distance=0.01, samples=8, inside=False, only_local=True):
        n = self.node("ShaderNodeAmbientOcclusion", samples=samples, inside=inside,
                      only_local=only_local)
        self.set(n.inputs["Distance"], distance)
        return n.outputs["AO"]

    def bevel(self, radius=0.002, samples=8):
        n = self.node("ShaderNodeBevel", samples=samples)
        self.set(n.inputs["Radius"], radius)
        return n.outputs["Normal"]

    def edge_mask(self, radius=0.002, lo=0.0, hi=0.3, samples=8):
        """1 on sharp convex/concave edges: compares the bevel normal with the true normal."""
        bn = self.bevel(radius, samples)
        dot = self.vmath("DOT_PRODUCT", bn, self.geometry("Normal"))
        return self.smoothstep(self.sub(1.0, dot), lo, hi)

    def principled(self, **kw):
        n = self.node("ShaderNodeBsdfPrincipled")
        sss_method = kw.pop("sss_method", "BURLEY")
        n.subsurface_method = sss_method
        for k, v in kw.items():
            if v is None or sock_name(k) not in n.inputs:
                continue
            self.set(n.inputs[sock_name(k)], v)
        return n

    def out(self, surface=None, volume=None, displacement=None):
        o = self.node("ShaderNodeOutputMaterial", target="ALL")
        if surface is not None:
            self.set(o.inputs["Surface"], self._sock_out(surface))
        if volume is not None:
            self.set(o.inputs["Volume"], self._sock_out(volume))
        if displacement is not None:
            self.set(o.inputs["Displacement"], displacement)
        return o

    def displacement(self, height, scale=0.001, mid=0.5):
        return self.node("ShaderNodeDisplacement", {"Height": height, "Scale": scale,
                                                     "Midlevel": mid}).outputs[0]

    def mix_shader(self, fac, a, b):
        n = self.node("ShaderNodeMixShader")
        self.set(n.inputs[0], fac)
        self.set(n.inputs[1], self._sock_out(a))
        self.set(n.inputs[2], self._sock_out(b))
        return n.outputs[0]

    def add_shader(self, a, b):
        n = self.node("ShaderNodeAddShader")
        self.set(n.inputs[0], self._sock_out(a))
        self.set(n.inputs[1], self._sock_out(b))
        return n.outputs[0]
