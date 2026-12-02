# Bras réaliste pour le Carnet de muscu, à partir du corps MakeHuman (CC0, données du module MPFB).
# Pose « biceps » (bras horizontal, coude plié, vrai poing), formes « flex » (très musclé) et « thin » (maigre),
# squelette simplifié upper/fore pour l'appli. Lancer :
#   Blender --background --factory-startup --python make_arm_mh.py -- <dossier data MPFB> <sortie.glb>
import bpy, bmesh, sys, os, json, gzip, math
import numpy as np
from mathutils import Vector, Matrix, Quaternion

args = sys.argv[sys.argv.index("--") + 1:]
DATA, OUT = args[0], args[1]

# ---------- corps de base ----------
V = []; F = []; groups = {}; cur = None
for line in open(os.path.join(DATA, "3dobjs/base.obj")):
    if line.startswith("v "):
        V.append([float(x) for x in line.split()[1:4]])
    elif line.startswith("g "):
        cur = line.split()[1]; groups.setdefault(cur, [])
    elif line.startswith("f "):
        idx = [int(p.split("/")[0]) - 1 for p in line.split()[1:]]
        groups[cur].append(idx)
V = np.array(V)
body_faces = groups["body"]
def joint_mean(name, X):
    ids = sorted({i for f in groups.get(name, []) for i in f})
    return X[ids].mean(0) if ids else None

def target(rel, w=1.0):
    d = np.zeros_like(V)
    with gzip.open(os.path.join(DATA, "targets", rel), "rt") as fh:
        for line in fh:
            p = line.split()
            if len(p) == 4 and not line.startswith("#"):
                d[int(p[0])] += np.array([float(p[1]), float(p[2]), float(p[3])])
    return d * w
M = "macrodetails/universal-male-young-"
A = "arms/"
# pic du biceps : bosse sur la face avant du bras (repos MakeHuman : avant = +Z obj)
def biceps_peak(Amp):
    sj = joint_mean("joint-r-shoulder", V); ej = joint_mean("joint-r-elbow", V)
    ax = ej - sj; Lx = np.linalg.norm(ax); ax /= Lx
    rel = V - sj; t = rel @ ax / Lx
    rad = rel - np.outer(rel @ ax, ax); rn = np.linalg.norm(rad, axis=1, keepdims=True) + 1e-9; ru = rad / rn
    front = np.array([0, 0, 1.0]); front = front - ax * front.dot(ax); front /= np.linalg.norm(front)
    c = np.clip(ru @ front, 0, None) ** 1.6
    gt = np.exp(-((t - .58) ** 2) / (2 * .17 ** 2)) * (t > 0) * (t < 1.05)
    near = (rn[:, 0] < .9)                       # seulement la peau du bras (pas le torse)
    return (ru * (Amp * gt * c * near)[:, None])
VARIANTS = {
    "base": V + target(M + "averagemuscle-averageweight.target.gz", .35) + target(M + "maxmuscle-averageweight.target.gz", .65)
              + target(A + "r-upperarm-muscle-incr.target.gz", 1.0) + target(A + "r-lowerarm-muscle-incr.target.gz", .7)
              + target(A + "r-upperarm-shoulder-muscle-incr.target.gz", .7) + target(A + "measure-upperarm-circ-incr.target.gz", .5) + biceps_peak(.3),
    "flex": V + target(M + "maxmuscle-minweight.target.gz", 1.0)
              + target(A + "r-upperarm-muscle-incr.target.gz", 1.8) + target(A + "r-lowerarm-muscle-incr.target.gz", 1.2)
              + target(A + "r-upperarm-shoulder-muscle-incr.target.gz", 1.0) + target(A + "measure-upperarm-circ-incr.target.gz", 1.1) + biceps_peak(.75),
    "thin": V + target(M + "minmuscle-minweight.target.gz", 1.0)
              + target(A + "r-upperarm-muscle-decr.target.gz", 1.0) + target(A + "r-upperarm-fat-decr.target.gz", 1.0)
              + target(A + "r-lowerarm-muscle-decr.target.gz", .8) + target(A + "r-lowerarm-fat-decr.target.gz", .8),
}
toB = lambda X: np.stack([X[:, 0], -X[:, 2], X[:, 1]], 1) * 0.1     # obj (Y haut) -> Blender (Z haut), en mètres
toB1 = lambda p: Vector((p[0] * .1, -p[2] * .1, p[1] * .1))

for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
me = bpy.data.meshes.new("Body")
me.from_pydata(toB(VARIANTS["base"]).tolist(), [], body_faces); me.update()
body = bpy.data.objects.new("Body", me); bpy.context.collection.objects.link(body)

# ---------- squelette MakeHuman (chaîne du bras droit) ----------
rig = json.load(open(os.path.join(DATA, "rigs/standard/rig.default.json")))
W = json.load(open(os.path.join(DATA, "rigs/standard/weights.default.json")))["weights"]
CH = ["clavicle.R", "shoulder01.R", "upperarm01.R", "upperarm02.R", "lowerarm01.R", "lowerarm02.R", "wrist.R"] + \
     [f"metacarpal{i}.R" for i in range(1, 5)] + [f"finger{i}-{j}.R" for i in range(1, 6) for j in range(1, 4)]
CH = [b for b in CH if b in rig]
XB = VARIANTS["base"]
def jpos(spec):
    st = spec.get("strategy")
    if st == "CUBE" and spec.get("cube_name") in groups: return toB1(joint_mean(spec["cube_name"], XB))
    if st == "VERTEX" and "vertex_index" in spec: return toB1(XB[spec["vertex_index"]])
    if st == "MEAN" and "vertex_indices" in spec: return toB1(XB[spec["vertex_indices"]].mean(0))
    return Vector(spec["default_position"])
amt = bpy.data.armatures.new("MH"); arm = bpy.data.objects.new("MH", amt); bpy.context.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm; bpy.ops.object.mode_set(mode="EDIT")
for n in CH:
    b = amt.edit_bones.new(n); b.head = jpos(rig[n]["head"]); b.tail = jpos(rig[n]["tail"]); b.roll = rig[n].get("roll", 0)
for n in CH:
    p = rig[n].get("parent")
    if p in CH: amt.edit_bones[n].parent = amt.edit_bones[p]
bpy.ops.object.mode_set(mode="OBJECT")
print("CHECK clavicle", jpos(rig["clavicle.R"]["head"]), rig["clavicle.R"]["head"].get("default_position"))
nb = len(me.vertices)
wsum = {}
for n in CH:
    vg = body.vertex_groups.new(name=n)
    for vi, w in W.get(n, []):
        if vi < nb: vg.add([vi], w, "REPLACE"); wsum.setdefault(n, {})[vi] = w
mod = body.modifiers.new("Arm", "ARMATURE"); mod.object = arm

# ---------- pose « biceps » ----------
bpy.context.view_layer.objects.active = arm; bpy.ops.object.mode_set(mode="POSE")
P = arm.pose.bones
def upd(): bpy.context.view_layer.update()
def rot_world(pb, q):
    h = pb.head.copy()
    pb.matrix = Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ pb.matrix; upd()
def align(pb, cur_dir, tgt_dir): rot_world(pb, cur_dir.normalized().rotation_difference(tgt_dir.normalized()))
upd()
S = P["upperarm01.R"].head.copy()
# bras à l'horizontale, sur le côté
up_dir = lambda: (P["lowerarm01.R"].head - P["upperarm01.R"].head).normalized()
qa = up_dir().rotation_difference(Vector((-1, 0, -.032)).normalized()); rot_world(P["upperarm01.R"], qa)
# rotation du bras sur lui-même : la face avant (biceps, pli du coude) vers le haut
u = up_dir(); a1 = qa @ Vector((0, -1, 0)); a1 = (a1 - u * a1.dot(u)).normalized(); tz = Vector((0, 0, 1)); tz = (tz - u * tz.dot(u)).normalized()
rot_world(P["upperarm01.R"], Quaternion(u, math.atan2(u.dot(a1.cross(tz)), a1.dot(tz))))
# flexion du coude dans son plan
ANG0 = -0.22
dF = Vector((-math.sin(ANG0), 0, math.cos(ANG0)))
fd = (P["wrist.R"].head - P["lowerarm01.R"].head).normalized()
hinge = up_dir().cross(Vector((0, 0, 1))).normalized()
cur = math.atan2(hinge.dot(fd.cross(dF)), fd.dot(dF))
rot_world(P["lowerarm01.R"], Quaternion(hinge, cur))
fd = (P["wrist.R"].head - P["lowerarm01.R"].head).normalized(); rot_world(P["lowerarm01.R"], fd.rotation_difference(dF))
def palm():
    w = P["wrist.R"].head; d = (P["finger3-1.R"].head - w).normalized()
    t = P["finger1-1.R"].head - w; t = (t - d * t.dot(d)).normalized()
    return d.cross(t).normalized()   # vers l'intérieur de la paume
# avant-bras : paume vers la tête, dos de la main vers la caméra et le côté (photos de référence)
axis = (P["wrist.R"].head - P["lowerarm01.R"].head).normalized()
tgt = Vector((.75, .55, 0)); tgt = (tgt - axis * tgt.dot(axis)).normalized()
n0 = palm(); n0p = (n0 - axis * n0.dot(axis)).normalized()
rot_world(P["lowerarm01.R"], Quaternion(axis, math.atan2(axis.dot(n0p.cross(tgt)), n0p.dot(tgt))))
print("PALM", palm())
# poignet légèrement fléchi, puis chaque phalange repliée autour de son axe réel
def bend(name, deg, npal):
    pb = P[name]; d = (pb.tail - pb.head).normalized(); ax = d.cross(npal).normalized()
    best = None
    for sgn in (1, -1):
        q = Quaternion(ax, math.radians(deg) * sgn); tip = pb.head + q @ (pb.tail - pb.head)
        sc = (tip - pb.tail).dot(npal)
        if best is None or sc > best[0]: best = (sc, q)
    rot_world(pb, best[1])
bend("wrist.R", 18, palm())
for i in range(2, 6):
    for j, deg in ((1, 88), (2, 100), (3, 75)):
        n = f"finger{i}-{j}.R"
        if n in P: bend(n, deg, palm())
# pouce : vient se poser en travers des phalanges moyennes de l'index et du majeur
npal = palm()
tp = (P["finger2-2.R"].head + P["finger3-2.R"].head) / 2 - npal * .012
t1 = P["finger1-1.R"]; cur = (P["finger1-3.R"].tail - t1.head)
rot_world(t1, cur.normalized().rotation_difference((tp - t1.head).normalized()))
for j, deg in ((2, 20), (3, 25)):
    bend(f"finger1-{j}.R", deg, palm())

# ---------- formes dans la pose ----------
def posed(X):
    me.vertices.foreach_set("co", toB(X).astype(np.float32).ravel()); me.update(); upd()
    ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = ev.to_mesh()
    out = np.empty(len(m.vertices) * 3, np.float32); m.vertices.foreach_get("co", out); ev.to_mesh_clear()
    return out.reshape(-1, 3)
POSED = {k: posed(X) for k, X in VARIANTS.items()}
Sh = P["upperarm01.R"].head.copy(); El = P["lowerarm01.R"].head.copy(); Wr = P["wrist.R"].head.copy()
bpy.ops.object.mode_set(mode="OBJECT")

# ---------- découpe du bras ----------
ARMB = [b for b in CH if b not in ("clavicle.R", "shoulder01.R")]
FORE = [b for b in CH if b.startswith(("lowerarm", "wrist", "metacarpal", "finger"))]
aw = np.zeros(nb); fw = np.zeros(nb); sw = np.zeros(nb)
for n in ARMB:
    for vi, w in wsum.get(n, {}).items(): aw[vi] += w
for n in FORE:
    for vi, w in wsum.get(n, {}).items(): fw[vi] += w
for vi, w in wsum.get("shoulder01.R", {}).items(): sw[vi] += w
cw = np.zeros(nb)
for vi, w in wsum.get("clavicle.R", {}).items(): cw[vi] += w
keep = (aw + .8 * sw) >= .5   # bras + deltoïde, sans le torse
faces = [f for f in body_faces if all(keep[i] for i in f)]
used = sorted({i for f in faces for i in f}); remap = {o: n for n, o in enumerate(used)}
# repère de l'appli : coude à l'origine, épaule vers (1.55, 0, 0.05) en Blender
k = 1.55 / (Sh - El).length
R = (Sh - El).normalized().rotation_difference(Vector((1.55, 0, .05)).normalized()).to_matrix()
def tr(X):
    Y = (X - np.array(El)) @ np.array(R).T * k; return Y
pts = {kname: tr(POSED[kname][used]) for kname in POSED}
mesh = bpy.data.meshes.new("Arm")
mesh.from_pydata(pts["base"].tolist(), [], [[remap[i] for i in f] for f in faces]); mesh.update()
bm = bmesh.new(); bm.from_mesh(mesh)
bmesh.ops.holes_fill(bm, edges=bm.edges, sides=0)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(mesh); bm.free()
for p in mesh.polygons: p.use_smooth = True
# lissage par subdivision (même topologie pour les trois formes)
SUB = 2
def subdiv(co, groups_from=None):
    m = mesh.copy(); n0 = len(mesh.vertices)
    full = np.array([v.co for v in mesh.vertices], np.float32); full[:len(co)] = co
    m.vertices.foreach_set("co", full.ravel()); m.update()
    o = bpy.data.objects.new("tmp", m); bpy.context.collection.objects.link(o)
    if groups_from:
        for name, wmap in groups_from.items():
            g = o.vertex_groups.new(name=name)
            for vi, w in wmap.items(): g.add([vi], w, "REPLACE")
    sm = o.modifiers.new("S", "SUBSURF"); sm.levels = SUB; sm.render_levels = SUB; upd()
    nm = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()), preserve_all_data_layers=True,
                                          depsgraph=bpy.context.evaluated_depsgraph_get())
    return o, nm
GW = {"upper": {}, "fore": {}}
for o_, n_ in remap.items():
    f = float(np.clip(fw[o_] / max(aw[o_] + sw[o_], 1e-6), 0, 1))
    GW["upper"][n_] = 1 - f; GW["fore"][n_] = f
ob, nm_base = subdiv(pts["base"], GW)
armo = bpy.data.objects.new("Arm", nm_base); bpy.context.collection.objects.link(armo)
for g in ob.vertex_groups: armo.vertex_groups.new(name=g.name)
bpy.data.objects.remove(ob, do_unlink=True)
armo.shape_key_add(name="Basis", from_mix=False)
for kname in ("flex", "thin"):
    o2, nm2 = subdiv(pts[kname]); co = np.empty(len(nm2.vertices) * 3, np.float32); nm2.vertices.foreach_get("co", co)
    kb = armo.shape_key_add(name=kname, from_mix=False); kb.data.foreach_set("co", co)
    bpy.data.objects.remove(o2, do_unlink=True)
mesh = nm_base
for p in mesh.polygons: p.use_smooth = True

# squelette simplifié pour l'appli
toS = lambda v: Vector(tr(np.array([v]))[0])
amt2 = bpy.data.armatures.new("Rig"); rig2 = bpy.data.objects.new("Rig", amt2); bpy.context.collection.objects.link(rig2)
bpy.context.view_layer.objects.active = rig2; bpy.ops.object.mode_set(mode="EDIT")
up = amt2.edit_bones.new("upper"); up.head = toS(Sh); up.tail = toS(El)
fo = amt2.edit_bones.new("fore"); fo.head = toS(El); fo.tail = toS(Wr); fo.parent = up; fo.use_connect = True
bpy.ops.object.mode_set(mode="OBJECT")
m2 = armo.modifiers.new("Armature", "ARMATURE"); m2.object = rig2; armo.parent = rig2
bpy.data.objects.remove(body, do_unlink=True); bpy.data.objects.remove(arm, do_unlink=True)

mat = bpy.data.materials.new("Skin"); mat.use_nodes = True
mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (.27, .16, .75, 1)
mesh.materials.append(mat)
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=False, export_skins=True, export_morph=True,
                          export_morph_normal=True, export_animations=False, export_apply=False)
print("EXPORT_OK", OUT, os.path.getsize(OUT), "verts", len(mesh.vertices), "faces", len(mesh.polygons), "scale", k)
