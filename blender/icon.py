# Icône de l'appli : le bras 3D (biceps.glb) en mauve, coude à 90°, sur le fond aubergine de l'appli.
# Lancer : Blender --background --factory-startup --python icon.py -- <biceps.glb> <sortie.png> [taille]
import bpy, sys, math
import numpy as np
from mathutils import Vector, Quaternion, Matrix

a = sys.argv[sys.argv.index("--") + 1:]
GLB, OUT = a[0], a[1]
SIZE = int(a[2]) if len(a) > 2 else 1024

for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.import_scene.gltf(filepath=GLB)
arm = next(o for o in bpy.data.objects if o.type == "MESH")
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
kb = arm.data.shape_keys.key_blocks; kb["flex"].value = .35; kb["thin"].value = 0
# avant-bras redressé à la verticale (comme dans l'appli)
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="POSE")
pb = rig.pose.bones["fore"]; bpy.context.view_layer.update()
d = (pb.tail - pb.head).normalized()
ang = math.atan2(d.x, d.z if abs(d.z) > 1e-6 else 1e-6)       # inclinaison dans le plan du bras
h = pb.head.copy()
pb.matrix = Matrix.Translation(h) @ Quaternion((0, 1, 0), -ang).to_matrix().to_4x4() @ Matrix.Translation(-h) @ pb.matrix
bpy.ops.object.mode_set(mode="OBJECT"); bpy.context.view_layer.update()
for p in arm.data.polygons: p.use_smooth = True

m = bpy.data.materials.new("Mauve"); m.use_nodes = True
b = m.node_tree.nodes.get("Principled BSDF")
b.inputs["Base Color"].default_value = (0.20, 0.10, 0.74, 1)
b.inputs["Roughness"].default_value = 0.42
for k, v in (("Coat Weight", 0.35), ("Coat Roughness", 0.3)):
    if k in b.inputs: b.inputs[k].default_value = v
arm.data.materials.clear(); arm.data.materials.append(m)

sc = bpy.context.scene
sc.render.engine = "CYCLES"; sc.cycles.samples = 96; sc.cycles.use_denoising = True
sc.render.film_transparent = True
sc.render.resolution_x = sc.render.resolution_y = SIZE
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.05, 0.03, 0.09, 1); w.node_tree.nodes["Background"].inputs[1].default_value = .5

# cadrage sur le bras (maillage évalué, pose appliquée)
dg = bpy.context.evaluated_depsgraph_get(); ev = arm.evaluated_get(dg); me = ev.to_mesh()
P = np.array([arm.matrix_world @ v.co for v in me.vertices]); ev.to_mesh_clear()
mn, mx = P.min(0), P.max(0); ctr = Vector(((mn + mx) / 2).tolist()); span = float(max(mx[0] - mn[0], mx[2] - mn[2]))
def area(loc, energy, size, col=(1, 1, 1)):
    l = bpy.data.lights.new("L", "AREA"); l.energy = energy; l.size = size; l.color = col
    o = bpy.data.objects.new("L", l); sc.collection.objects.link(o); o.location = ctr + Vector(loc)
    o.rotation_euler = (ctr - o.location).to_track_quat("-Z", "Y").to_euler()
area((-4, -5, 5), 1500, 4)                       # principale, en haut à gauche
area((5, -3, 1), 500, 4, (1, .78, .9))           # remplissage rosé
area((1, 5, 3), 1400, 3, (.85, .78, 1))          # contre-jour lavande
cd = bpy.data.cameras.new("C"); cam = bpy.data.objects.new("C", cd); sc.collection.objects.link(cam); sc.camera = cam
cd.type = "ORTHO"; cd.ortho_scale = span * 1.32
cam.location = ctr + Vector((math.sin(-.25), -math.cos(-.25), .12)) * 10
cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
tmp = OUT + ".arm.png"; sc.render.filepath = tmp; bpy.ops.render.render(write_still=True)

# fond aubergine en dégradé radial (couleurs de l'appli) + composition
img = bpy.data.images.load(tmp); A = np.array(img.pixels[:], dtype=np.float32).reshape(SIZE, SIZE, 4)
srgb = lambda c: (np.array(c) / 255.0)
yy, xx = np.mgrid[0:SIZE, 0:SIZE] / (SIZE - 1)
r = np.sqrt((xx - .62) ** 2 + ((1 - yy) - .3) ** 2)                 # lumière douce en haut à droite (image en bas -> haut)
t = np.clip(r / .95, 0, 1)[..., None]
bg = srgb((52, 34, 86)) * (1 - t) + srgb((19, 12, 30)) * t
al = A[..., 3:4]
out = A[..., :3] + bg * (1 - al)                                     # rendu déjà prémultiplié
res = np.concatenate([np.clip(out, 0, 1), np.ones((SIZE, SIZE, 1), np.float32)], -1)
o = bpy.data.images.new("icon", SIZE, SIZE, alpha=False); o.pixels.foreach_set(res.astype(np.float32).ravel())
o.filepath_raw = OUT; o.file_format = "PNG"; o.save()
print("ICON_OK", OUT)
