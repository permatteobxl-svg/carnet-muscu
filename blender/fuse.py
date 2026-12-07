# Fusion « Bicep Pose » (bras droit) + « Fist from sphere » (poing) dans Blender, pour le Carnet de muscu.
# Lancer : Blender --background --factory-startup --python fuse.py -- <bicep scene.gltf> <fist scene.gltf> <sortie.glb> [aperçu]
import bpy, bmesh, sys, math
import numpy as np
from mathutils import Vector, Quaternion, Matrix

a = sys.argv[sys.argv.index("--") + 1:]
BICEP, FIST, OUT = a[0], a[1], a[2]
PREV = a[3] if len(a) > 3 else None
CUT_X = -2.05          # plan de découpe de l'épaule (x < CUT_X gardé : bras droit du personnage)

def clear():
    for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
def import_join(path, name):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    ms = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    bpy.context.view_layer.update()
    bm = bmesh.new()
    for o in ms:
        m = o.data.copy(); m.transform(o.matrix_world); bm.from_mesh(m); bpy.data.meshes.remove(m)
    for o in [o for o in bpy.data.objects if o not in before]: bpy.data.objects.remove(o, do_unlink=True)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    return bm
def ellipse(P, c, n):
    Q = P - c; Q = Q - np.outer(Q @ n, n)
    u, s, vt = np.linalg.svd(Q, full_matrices=False)
    maj = vt[0]; pr = Q @ vt[:2].T
    return float(np.abs(pr[:, 0]).max()), float(np.abs(pr[:, 1]).max()), Vector(maj)
def loops(bm):
    """Bords ouverts regroupés en boucles : [(centre, normale sortante approx, rayon, verts)]"""
    edges = [e for e in bm.edges if e.is_boundary]
    seen = set(); out = []
    adj = {}
    for e in edges:
        for v in e.verts: adj.setdefault(v, []).append(e)
    for e0 in edges:
        if e0 in seen: continue
        stack = [e0]; vs = set()
        while stack:
            e = stack.pop()
            if e in seen: continue
            seen.add(e); vs.update(e.verts)
            for v in e.verts: stack.extend(adj[v])
        P = np.array([v.co for v in vs]); c = P.mean(0)
        u, s, vt = np.linalg.svd(P - c); n = vt[2]
        out.append((Vector(c), Vector(n), float(np.linalg.norm(P - c, axis=1).mean()), vs))
    return out

clear()
# ---------- bras ----------
arm = import_join(BICEP, "arm")
# l'avant-bras finit par un bouchon : axe estimé par tranches, puis coupe perpendiculaire juste sous le bouchon
P = np.array([v.co for v in arm.verts])
FA = P[(P[:, 0] < -3.2)]
cs = []
for z in np.linspace(-1.0, -0.2, 9):
    sl = FA[np.abs(FA[:, 2] - z) < .04]
    if len(sl) > 20: cs.append(sl.mean(0))
cs = np.array(cs); cm = cs.mean(0); _, _, vt = np.linalg.svd(cs - cm); ax = vt[0]
if ax[2] < 0: ax = -ax
zt = FA[:, 2].max()
cut_c = cm + ax * ((zt - .32 - cm[2]) / ax[2])
bmesh.ops.bisect_plane(arm, geom=arm.verts[:] + arm.edges[:] + arm.faces[:], plane_co=tuple(cut_c), plane_no=tuple(ax), clear_outer=True)
L = loops(arm)
top = max([l for l in L if l[0].x < -2.5], key=lambda l: l[0].z)       # ouverture du haut de l'avant-bras droit
Cw, nw, rw = top[0], Vector(ax), top[2]
LP = np.array([v.co for v in top[3]]); aw_maj, aw_min, maj_w = ellipse(LP, np.array(Cw), np.array(ax))
print("FOREARM ellipse", aw_maj, aw_min)
P = np.array([v.co for v in arm.verts])
right = P[P[:, 0] < CUT_X]
# coude : point le plus extérieur, ramené vers l'intérieur ; épaule : sur le plan de coupe
ext = right[np.argmin(right[:, 0])]
El = Vector((ext[0] + .45, float(np.median(right[:, 1])), ext[2] + .35))
band = right[np.abs(right[:, 0] - (CUT_X - .3)) < .15]
Sh = Vector(band.mean(0))
if nw.dot(Cw - El) < 0: nw = -nw                                       # normale vers l'extérieur (vers le haut)
print("WRIST", Cw, "r", rw, "ELBOW", El, "SHOULDER", Sh, "nw", nw)
SHN = Vector((1, 0, -.55)).normalized()          # coupe inclinée : plus près du bras en bas (pas de morceau d'aisselle)
bmesh.ops.bisect_plane(arm, geom=arm.verts[:] + arm.edges[:] + arm.faces[:], plane_co=(CUT_X, 0, Sh.z), plane_no=tuple(SHN), clear_outer=True)
# ne garder que la partie connectée au bras (au cas où un morceau de torse resterait)
arm.verts.ensure_lookup_table()
seed = min(arm.verts, key=lambda v: (v.co - El).length)
keep = set(); stack = [seed]
while stack:
    v = stack.pop()
    if v in keep: continue
    keep.add(v); stack.extend(e.other_vert(v) for e in v.link_edges)
bmesh.ops.delete(arm, geom=[v for v in arm.verts if v not in keep], context="VERTS")
# épaule : au lieu d'un couvercle plat, un cône vers le torse, arrondi ensuite en dôme par lissage
SL = min(loops(arm), key=lambda l: abs((l[0] - Vector((CUT_X, 0, Sh.z))).dot(SHN)) + (0 if l[0].x > -3 else 9))
shC, shR = SL[0], SL[2]
# ordre cyclique de la boucle
bverts = SL[3]; start = next(iter(bverts)); ring = [start]; prev = None; cur = start
while True:
    nxt = [e.other_vert(cur) for e in cur.link_edges if e.is_boundary and e.other_vert(cur) in bverts and e.other_vert(cur) is not prev]
    if not nxt or nxt[0] is start: break
    prev, cur = cur, nxt[0]; ring.append(cur)
D = .62 * shR; K = 7; rings = [ring]
for k in range(1, K):
    ph = k / K * math.pi / 2
    rings.append([arm.verts.new(shC + (v.co - shC) * math.cos(ph) + SHN * D * math.sin(ph)) for v in ring])
apex = arm.verts.new(shC + SHN * D)
n = len(ring)
for k in range(K - 1):
    A_, B_ = rings[k], rings[k + 1]
    for i in range(n):
        try: arm.faces.new((A_[i], A_[(i + 1) % n], B_[(i + 1) % n], B_[i]))
        except ValueError: pass
for i in range(n):
    try: arm.faces.new((rings[-1][i], rings[-1][(i + 1) % n], apex))
    except ValueError: pass
bmesh.ops.recalc_face_normals(arm, faces=arm.faces[:])
print("SHOULDER ring", n, "verts")
bmesh.ops.holes_fill(arm, edges=arm.edges[:], sides=0)
print("SHOULDER cap r", shR)

# ---------- poing ----------
fist = import_join(FIST, "fist")
# le modèle est une main gauche : miroir en X (paume -Y et axe du poignet inchangés) pour en faire une main droite,
# sinon le pouce se retrouve côté caméra au lieu du petit doigt
for v in fist.verts: v.co.x = -v.co.x
bmesh.ops.reverse_faces(fist, faces=fist.faces[:])
FPa = np.array([v.co for v in fist.verts]); z0 = FPa[:, 2].min(); Hz = FPa[:, 2].max() - z0
cs = []
for z in np.linspace(z0 + .08 * Hz, z0 + .3 * Hz, 8):
    sl = FPa[np.abs(FPa[:, 2] - z) < Hz * .01]
    if len(sl) > 20: cs.append(sl.mean(0))
cs = np.array(cs); cm = cs.mean(0); _, _, vt = np.linalg.svd(cs - cm); fax = vt[0]
if fax[2] < 0: fax = -fax
cut_f = cm + fax * ((z0 + .05 * Hz - cm[2]) / fax[2])
bmesh.ops.bisect_plane(fist, geom=fist.verts[:] + fist.edges[:] + fist.faces[:], plane_co=tuple(cut_f), plane_no=tuple(-fax), clear_outer=True)
LF = loops(fist)
bot = min(LF, key=lambda l: l[0].z)
Cf, nf, rf = bot[0], bot[1], bot[2]
FP = np.array([v.co for v in fist.verts]); fc = Vector(FP.mean(0))
ax_f = (fc - Cf); ax_f.normalize()
# section la plus fine (poignet) entre 10 % et 55 % de la hauteur
h = (FP - np.array(Cf)) @ np.array(ax_f); H = h.max()
best = None
for t in np.linspace(.08, .55, 30):
    sl = FP[np.abs(h - t * H) < H * .02]
    if len(sl) < 20: continue
    c = sl.mean(0); rad = np.linalg.norm((sl - c) - np.outer((sl - c) @ np.array(ax_f), ax_f), axis=1).mean()
    if best is None or rad < best[1]: best = (t * H, rad, sl, c)
wrist_h, wrist_r, wsl, wc = best
af_maj, af_min, maj_f = ellipse(wsl, wc, np.array(ax_f))
print("FIST wrist ellipse", af_maj, af_min)
print("FIST bottom", Cf, "r", rf, "wrist at", wrist_h, "r", wrist_r, "H", H)
s = (aw_maj + aw_min) / (af_maj + af_min) * 1.06
# orientation : axe du poing -> axe de l'avant-bras ; paume vers la tête (+X) et un peu vers la caméra (-Y)
q1 = ax_f.rotation_difference(nw)
# aligner le grand axe du poignet du poing sur celui de l'avant-bras ; des deux sens possibles, garder la paume vers la tête
mf = q1 @ maj_f; mf = (mf - nw * mf.dot(nw)).normalized(); mw = (maj_w - nw * maj_w.dot(nw)).normalized()
base = math.atan2(nw.dot(mf.cross(mw)), mf.dot(mw))
best_q = None
for extra in (0, math.pi):
    qq = Quaternion(nw, base + extra); palm = (qq @ q1) @ Vector((0, -1, 0))
    sc_ = palm.dot(Vector((.75, -.66, 0)).normalized())
    if best_q is None or sc_ > best_q[0]: best_q = (sc_, qq)
q2 = best_q[1]
R = (q2 @ q1).to_matrix().to_4x4()
print("PALM", (q2 @ q1) @ Vector((0, -1, 0)), "THUMB", (q2 @ q1) @ Vector((1, 0, 0)))
# le poignet du poing se pose juste au-dessus de l'ouverture : tout le bout d'avant-bras rentre dans le bras
sink = wrist_h * s
# le bas du poignet épouse exactement l'ovale de l'avant-bras, puis retour progressif à l'échelle uniforme vers la main
af = np.array(ax_f); mjf = np.array(maj_f); mjf = mjf - af * mjf.dot(af); mjf /= np.linalg.norm(mjf); mnf = np.cross(af, mjf)
kx, ky = aw_maj / (af_maj * s), aw_min / (af_min * s)
for v in fist.verts:
    q = np.array(v.co) - np.array(Cf); hh = q @ af
    w = 1 - min(1, max(0, (hh - wrist_h) / (.18 * H)))
    w = w * w * (3 - 2 * w)
    x, y = q @ mjf, q @ mnf
    q2 = af * hh + mjf * x * (1 + (kx - 1) * w) + mnf * y * (1 + (ky - 1) * w)
    v.co = Vector(q2 + np.array(Cf))
M = Matrix.Translation(Cw - nw * sink) @ R @ Matrix.Scale(s, 4) @ Matrix.Translation(-Cf)
bmesh.ops.transform(fist, matrix=M, verts=fist.verts)
bmesh.ops.holes_fill(fist, edges=fist.edges[:], sides=0)

# ---------- soudure ----------
me = bpy.data.meshes.new("Fused"); arm.to_mesh(me)
tmp = bpy.data.meshes.new("F"); fist.to_mesh(tmp)
bm = bmesh.new(); bm.from_mesh(me); bm.from_mesh(tmp); bm.to_mesh(me); bm.free()
ob = bpy.data.objects.new("Fused", me); bpy.context.collection.objects.link(ob)
bpy.context.view_layer.objects.active = ob
VOX = rw / 30
r = ob.modifiers.new("R", "REMESH"); r.mode = "VOXEL"; r.voxel_size = VOX; r.use_smooth_shade = True
bpy.ops.object.modifier_apply(modifier="R")
print("REMESH faces", len(ob.data.polygons))
# lissage local de la jonction
vg = ob.vertex_groups.new(name="seam")
for v in ob.data.vertices:
    dz = abs((v.co - Cw).dot(nw)); dr = ((v.co - Cw) - nw * (v.co - Cw).dot(nw)).length
    if dz < 1.6 * rw and dr < 2.2 * rw: vg.add([v.index], (1 - dz / (1.6 * rw)) ** .6, "REPLACE")
sm = ob.modifiers.new("S", "SMOOTH"); sm.factor = 1.0; sm.iterations = 120; sm.vertex_group = "seam"
bpy.ops.object.modifier_apply(modifier="S")
# dôme de l'épaule : lissage fort près du plan de coupe
vs = ob.vertex_groups.new(name="shoulder")
for v in ob.data.vertices:
    dd = (v.co - shC).dot(SHN)
    if dd > -.5 * shR: vs.add([v.index], min(1., (dd + .5 * shR) / (.8 * shR)), "REPLACE")
sm2 = ob.modifiers.new("S2", "SMOOTH"); sm2.factor = .8; sm2.iterations = 40; sm2.vertex_group = "shoulder"
bpy.ops.object.modifier_apply(modifier="S2")
d = ob.modifiers.new("D", "DECIMATE"); d.ratio = min(1., 26000 / len(ob.data.polygons))
bpy.ops.object.modifier_apply(modifier="D")
for p in ob.data.polygons: p.use_smooth = True
print("FINAL faces", len(ob.data.polygons))

# ---------- repère de l'appli : coude à l'origine, épaule vers (1.55, 0, 0.05) ----------
k = 1.55 / (Sh - El).length
Rr = (Sh - El).normalized().rotation_difference(Vector((1.55, 0, .05)).normalized()).to_matrix().to_4x4()
T = Matrix.Scale(k, 4) @ Rr @ Matrix.Translation(-El)
ob.data.transform(T)
Sh2, El2, Wr2 = T @ Sh, T @ El, T @ Cw
nw2 = (Rr.to_3x3() @ nw).normalized()
X = np.array([v.co for v in ob.data.vertices])

# ---------- formes et poids ----------
def seg(p, a, b):
    ab = b - a; t = np.clip(((p - a) @ ab) / ab.dot(ab), 0, 1); q = np.array(a) + np.outer(t, ab)
    return t, p - q, np.linalg.norm(p - q, axis=1)
A_, B_ = np.array(Sh2), np.array(El2); W_ = np.array(Wr2)
tu, du, nu = seg(X, Vector(A_), Vector(B_))
tf, df, nf_ = seg(X, Vector(B_), Vector(W_ + np.array(nw2) * 1.2))
fore_w = 1 / (1 + np.exp(-(nu - nf_) / .06))                 # plus proche de l'avant-bras -> os « fore »
up_dir = np.array([0, -.35, 1.0]); up_dir /= np.linalg.norm(up_dir)
# contracté : pic du biceps (dessus du bras, plus près du coude)
ru = du / (nu[:, None] + 1e-9)
peak = np.exp(-((tu - .62) ** 2) / (2 * .17 ** 2)) * np.clip(ru @ up_dir, 0, None) ** 1.4 * (1 - fore_w)
FLEX = X + ru * (peak * .16)[:, None]
# maigre : tout se rapproche de l'os, le poing un peu moins
rf_ = df / (nf_[:, None] + 1e-9)
hand = np.clip((tf - .78) / .12, 0, 1)
shr_u = .42 * (1 - fore_w); shr_f = (.38 * (1 - hand) + .18 * hand) * fore_w
THIN = X - du * shr_u[:, None] - df * shr_f[:, None]
ob.shape_key_add(name="Basis", from_mix=False)
for nm, Y in (("flex", FLEX), ("thin", THIN)):
    kb = ob.shape_key_add(name=nm, from_mix=False); kb.data.foreach_set("co", Y.astype(np.float32).ravel())
gu = ob.vertex_groups.new(name="upper"); gf = ob.vertex_groups.new(name="fore")
for i, w in enumerate(fore_w):
    if w < .999: gu.add([i], float(1 - w), "REPLACE")
    if w > .001: gf.add([i], float(w), "REPLACE")
amt = bpy.data.armatures.new("Rig"); rig = bpy.data.objects.new("Rig", amt); bpy.context.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="EDIT")
up = amt.edit_bones.new("upper"); up.head = Sh2; up.tail = El2
fo = amt.edit_bones.new("fore"); fo.head = El2; fo.tail = Wr2; fo.parent = up; fo.use_connect = True
bpy.ops.object.mode_set(mode="OBJECT")
mo = ob.modifiers.new("Armature", "ARMATURE"); mo.object = rig; ob.parent = rig
mat = bpy.data.materials.new("Skin"); mat.use_nodes = True
mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (.27, .16, .75, 1)
ob.data.materials.append(mat)
print("JOINTS app", Sh2, El2, Wr2, "forearm angle", math.degrees(math.atan2(-(Wr2 - El2).x, (Wr2 - El2).z)))
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=False, export_skins=True, export_morph=True,
                          export_morph_normal=True, export_animations=False, export_apply=False)
import os; print("EXPORT_OK", OUT, os.path.getsize(OUT))
