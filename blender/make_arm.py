# Génère le bras « Ton biceps » pour le Carnet de muscu : surface paramétrique fermée,
# squelette (upper, fore), formes « flex » et « thin », texture de relief (veines, pores, fibres).
# Lancer : Blender --background --factory-startup --python make_arm.py -- <sortie.glb>
import bpy, math, sys, os
import numpy as np

OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "/tmp/biceps.glb"

LU, LF, LH, LS = 1.55, 1.15, 0.66, 0.5
L = LU + LF
ANG0 = -0.22                      # pose de repos : avant-bras presque vertical
SH = np.array([1.55, 0.05]); EL = np.array([0.0, 0.0])
dU = (EL - SH) / np.linalg.norm(EL - SH)
dF = np.array([-math.sin(ANG0), math.cos(ANG0)])
S0, S1 = -LS, L + LH
NR, NC = 190, 72

def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def g(x, m, w): return np.exp(-((x - m) ** 2) / (2 * w * w))
def dA(a, b): return (a - b + np.pi) % (2 * np.pi) - np.pi

def center(s):
    s = np.asarray(s, float)
    w = sstep(LU - .22, LU + .22, s)[..., None]
    up = SH + dU * s[..., None]; fp = EL + dF * (s[..., None] - LU)
    return up + (fp - up) * w

def radius(s, th, A):
    """Rayon du bras ; θ=0 intérieur (biceps), π/2 face caméra, π arrière (triceps)."""
    sc = np.clip(s, 0, None)            # l'épaule se referme pour s < 0
    sa = np.clip(sc, None, L)           # la main prolonge le poignet pour s > L
    u = sa / LU; f = (sa - LU) / LF
    upper = sa < LU
    r = np.where(upper, .27 + .09 * g(u, 0, .16) - .02 * u,
                 .25 - .07 * sstep(.15, 1, f) + .03 * g(f, .18, .12))
    r = r - .03 * g(sa, LU, .09)                                   # creux du coude
    # bras
    delt = .08 * g(u, .12, .12) * (.6 + .4 * np.cos(dA(th, np.pi * .6)))
    bz = g(u, .55, .14) * np.clip(np.cos(dA(th, .08)), 0, None)
    bic = A["b"] * bz ** 1.3 * (1 - .12 * g(dA(th, .08), 0, .06))  # deux chefs séparés par un sillon
    brach = (.035 + .025 * A["flex"]) * g(u, .72, .1) * np.clip(np.cos(dA(th, 1.35)), 0, None)  # brachial
    tri = .075 * g(u, .45, .2) * np.clip(np.cos(dA(th, np.pi)), 0, None) * (1 - .12 * g(dA(th, np.pi), 0, .1))
    r = r + np.where(upper, delt + bic + brach + tri, 0)
    # avant-bras
    br = (.075 + .03 * A["flex"]) * g(f, .22, .16) * np.clip(np.cos(dA(th, .75)), 0, None)
    flx = .035 * g(f, .3, .22) * np.clip(np.cos(dA(th, -.3)), 0, None)
    ext = .03 * g(f, .35, .2) * np.clip(np.cos(dA(th, 2.2)), 0, None)
    r = r + np.where(upper, 0, br + flx + ext)
    r = r * (1 + .06 * np.cos(2 * th))
    # fermeture de l'épaule
    r = np.where(s < 0, r * np.sqrt(np.clip(1 - (s / LS) ** 2, 0, 1)) ** .8, r)  # l'épaule sort du cadre
    # poing
    hf = (s - L) / LH
    rw = r
    fist = rw + (.31 - rw) * sstep(0, .3, hf)
    tq = th - .55
    fist = fist * .9 / (np.abs(np.cos(tq)) ** 4 + np.abs(np.sin(tq)) ** 4) ** .25        # section carrée
    front = sstep(.25, .35, hf) * (1 - sstep(.8, .9, hf))
    fist = fist - .013 * front * sum(g(dA(th, .78 + k * .32), 0, .035) for k in range(3))  # sillons entre les doigts
    fist = fist + .03 * g(hf, .8, .06) * sum(g(dA(th, .62 + k * .32), 0, .1) for k in range(4))  # jointures
    fist = fist + .065 * g(hf, .4, .08) * g(dA(th, 1.95), 0, .45)                         # pouce replié devant
    fist = np.where(hf > .72, fist * np.clip(1 - ((hf - .72) / .28) ** 4, 0, 1) ** .25, fist)  # dessus du poing plat
    r = np.where(s > L, fist, r)
    return r * (1 - .5 * A["thin"])

def ring_points(A):
    s = np.linspace(S0, S1, NR + 2)[1:-1]
    th = np.arange(NC) / NC * 2 * np.pi
    P = center(s); P2 = center(np.minimum(s + .01, S1 + .01))
    T = P2 - P; T /= np.linalg.norm(T, axis=1, keepdims=True)
    N = np.stack([T[:, 1], -T[:, 0]], 1)                   # T × Z
    S, TH = np.meshgrid(s, th, indexing="ij")
    R = radius(S, TH, A)
    x = P[:, None, 0] + R * np.cos(TH) * N[:, None, 0]
    y = P[:, None, 1] + R * np.cos(TH) * N[:, None, 1]
    zj = R * np.sin(TH)
    pts = np.stack([x, -zj, y], -1).reshape(-1, 3)        # repère three (x, y, z) -> Blender (x, -z, y)
    c0 = center(np.array([S0]))[0]; c1 = center(np.array([S1]))[0]
    poles = np.array([[c0[0], 0, c0[1]], [c1[0], 0, c1[1]]])
    return np.vstack([pts, poles]), s

for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)

BASE = dict(b=.3, flex=0, thin=0)
FLEX = dict(b=.56, flex=1, thin=0)
THIN = dict(b=.03, flex=0, thin=1)
verts, s_arr = ring_points(BASE)
nv = NR * NC; P0, P1 = nv, nv + 1
faces, uvs = [], []
V = lambda i, j: i * NC + (j % NC)
for i in range(NR - 1):
    for j in range(NC):
        faces.append((V(i, j), V(i, j + 1), V(i + 1, j + 1), V(i + 1, j)))
        v0 = (i + 1) / (NR + 1); v1 = (i + 2) / (NR + 1)
        uvs.append([(j / NC, v0), ((j + 1) / NC, v0), ((j + 1) / NC, v1), (j / NC, v1)])
for j in range(NC):
    faces.append((P0, V(0, j + 1), V(0, j)))
    uvs.append([((j + .5) / NC, 0), ((j + 1) / NC, 1 / (NR + 1)), (j / NC, 1 / (NR + 1))])
    faces.append((P1, V(NR - 1, j), V(NR - 1, j + 1)))
    uvs.append([((j + .5) / NC, 1), (j / NC, NR / (NR + 1)), ((j + 1) / NC, NR / (NR + 1))])

me = bpy.data.meshes.new("Arm")
me.from_pydata([tuple(v) for v in verts], [], faces)
me.update()
uvl = me.uv_layers.new(name="UVMap")
for poly, uv in zip(me.polygons, uvs):
    for li, (uu, vv) in zip(poly.loop_indices, uv): uvl.data[li].uv = (uu, vv)
for p in me.polygons: p.use_smooth = True
arm_obj = bpy.data.objects.new("Arm", me)
bpy.context.collection.objects.link(arm_obj)

# orientation des faces vers l'extérieur
import bmesh
bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()

# formes
arm_obj.shape_key_add(name="Basis", from_mix=False)
for name, A in (("flex", FLEX), ("thin", THIN)):
    kb = arm_obj.shape_key_add(name=name, from_mix=False)
    pts, _ = ring_points(A)
    kb.data.foreach_set("co", pts.astype(np.float32).ravel())

# squelette
amt = bpy.data.armatures.new("Rig"); rig = bpy.data.objects.new("Rig", amt)
bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
B = lambda p: (p[0], 0.0, p[1])
wr = center(np.array([L]))[0]
up = amt.edit_bones.new("upper"); up.head = B(SH); up.tail = B(EL)
fo = amt.edit_bones.new("fore"); fo.head = B(EL); fo.tail = B(wr); fo.parent = up; fo.use_connect = True
for b in (up, fo): b.roll = 0
bpy.ops.object.mode_set(mode="OBJECT")

vg_u = arm_obj.vertex_groups.new(name="upper"); vg_f = arm_obj.vertex_groups.new(name="fore")
sv = np.concatenate([np.repeat(s_arr, NC), [S0, S1]])
wf = sstep(LU - .2, LU + .2, sv)
for i, w in enumerate(wf):
    if w < .999: vg_u.add([i], float(1 - w), "REPLACE")
    if w > .001: vg_f.add([i], float(w), "REPLACE")
mod = arm_obj.modifiers.new("Armature", "ARMATURE"); mod.object = rig
arm_obj.parent = rig

# texture de relief : veines, pores, fibres, pli du coude
W, H = 512, 1024
uu = (np.arange(W) + .5) / W; vv = (np.arange(H) + .5) / H
U, Vv = np.meshgrid(uu, vv)                      # lignes = v (bas -> haut)
TH = U * 2 * np.pi
Sg = S0 + (Vv * (NR + 1) - 1) / (NR - 1) * (S1 - S0) * (NR - 1) / (NR + 1) + (S1 - S0) / (NR + 1) * 0
Sg = S0 + Vv * (S1 - S0)
rng = np.random.default_rng(7)
def blur_noise(sig):
    n = rng.standard_normal((H, W))
    fy = np.fft.fftfreq(H)[:, None]; fx = np.fft.fftfreq(W)[None, :]
    k = np.exp(-2 * (np.pi * sig) ** 2 * (fx ** 2 + fy ** 2))
    o = np.real(np.fft.ifft2(np.fft.fft2(n) * k)); return o / (o.std() + 1e-9)
h = .025 * blur_noise(.8) + .05 * blur_noise(3.5)          # pores et grain de peau
def vein(theta_fn, s_a, s_b, A=1.0, w=.016):
    global h
    th_c = theta_fn(Sg)
    d = dA(TH, th_c) * .27
    m = sstep(s_a, s_a + .12, Sg) * (1 - sstep(s_b - .12, s_b, Sg))
    h += A * np.exp(-(d / w) ** 2) * m
vein(lambda s: 1.0 + .25 * np.sin(s * 3.1) + .08 * np.sin(s * 11), .35, 1.45, 1.0, .018)        # céphalique
vein(lambda s: .55 + .35 * (s - .75) + .05 * np.sin(s * 13), .75, 1.35, .8, .014)              # branche du biceps
vein(lambda s: 1.25 - .55 * (s - LU) + .06 * np.sin(s * 9), LU + .1, LU + 1.05, 1.0, .017)     # avant-bras
vein(lambda s: .45 + .25 * np.sin((s - LU) * 5), LU + .3, LU + .95, .75, .013)                 # branche
vein(lambda s: 1.7 - .35 * (s - LU), LU + .45, LU + 1.1, .6, .012)
vein(lambda s: .9 + .4 * (s - L), L + .02, L + .3, .7, .012)                                    # dos de la main
bzm = g(Sg / LU, .55, .14) * np.clip(np.cos(dA(TH, .08)), 0, None) * (Sg < LU)
h += .08 * np.sin(TH * 110 + np.sin(Sg * 7)) * bzm                                              # fibres du biceps
h -= .7 * np.exp(-((Sg - LU) / .02) ** 2) * g(dA(TH, 0), 0, .45)                                # pli du coude
kn = (Sg > L) * g((Sg - L) / LH, .8, .05) * np.clip(np.cos(dA(TH, .9)), 0, None)
h -= .4 * kn                                                                                     # plis des doigts
# normale tangente (u autour, v le long)
dx = 2 * np.pi * .27 / W; dy = (S1 - S0) / H; k = .0035
gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2 * dx)
gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / (2 * dy); gy[0] = gy[-1] = 0
n = np.stack([-k * gx, -k * gy, np.ones_like(h)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
rgba = np.concatenate([(n + 1) / 2, np.ones((H, W, 1))], -1).astype(np.float32)
img = bpy.data.images.new("arm_normal", W, H, alpha=False)
img.pixels.foreach_set(rgba.ravel())
img.filepath_raw = os.path.join(os.path.dirname(OUT), "arm_normal.png"); img.file_format = "PNG"; img.save()
img.colorspace_settings.name = "Non-Color"

mat = bpy.data.materials.new("Skin"); mat.use_nodes = True
nt = mat.node_tree; bsdf = nt.nodes.get("Principled BSDF")
bsdf.inputs["Base Color"].default_value = (0.27, 0.16, 0.75, 1)
bsdf.inputs["Roughness"].default_value = .5
tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img
nm = nt.nodes.new("ShaderNodeNormalMap")
nt.links.new(tex.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
me.materials.append(mat)

kw = dict(filepath=OUT, export_format="GLB", use_selection=False, export_skins=True, export_morph=True,
          export_morph_normal=True, export_animations=False, export_image_format="JPEG", export_apply=False)
try:
    bpy.ops.export_scene.gltf(**kw, export_jpeg_quality=88)
except TypeError:
    bpy.ops.export_scene.gltf(**kw)
print("EXPORT_OK", OUT, os.path.getsize(OUT), "verts", len(me.vertices))
