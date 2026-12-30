"""Offline studio comparisons of four MPFB builds with the GLB skin material."""

import hashlib
import math
import sys
from io import BytesIO
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image, ImageChops

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mpfb_surface import recover

source, data, output, angle, quality = sys.argv[sys.argv.index("--") + 1 :]
source = Path(source).resolve()
data = Path(data)
who = {
    "fbf6558ff408b6c5d12c82a5aaa506e07ec796f963a9ac1d4b9c88a39b0fd429": "sam",
    "3c22e60a599526d264f7cbb744e5bc1f6b1e93a79daade322942c49e7aac6ab3": "maya",
}[hashlib.sha256(source.read_bytes()).hexdigest()]
mode = "portrait" if angle == "portrait" else "full"
if angle not in ("portrait", "0", "60"):
    raise ValueError("Choose portrait, 0 or 60")
angle = 0 if mode == "portrait" else int(angle)
quality = max(1, int(quality))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(source))
scene = bpy.context.scene
arm = next(o for o in scene.objects if o.type == "ARMATURE")
arm.data.pose_position = "REST"
original = next(o for o in scene.objects if o.name.endswith("anatomical body"))
mat = original.data.materials[0]
tex = next(
    n
    for n in mat.node_tree.nodes
    if n.type == "TEX_IMAGE"
    and n.outputs["Color"].is_linked
    and n.outputs["Color"].links[0].to_socket.name == "Base Color"
)
raw = Image.open(BytesIO(tex.image.packed_file.data)).convert("RGB")
if raw.size != (2048, 2048):
    raise ValueError("Unexpected skin resolution")
# Accept the separate source PNG only when RGB agrees with the GLB.
src = source.with_name(who + "-skin.png")
if src.is_file():
    if ImageChops.difference(raw, Image.open(src).convert("RGB")).getbbox() is not None:
        raise ValueError("Skin PNG differs from embedded albedo")
    tex.image = bpy.data.images.load(str(src))
params = {
    k: obj[k]
    for obj in (original, original.data, arm, arm.data)
    for k in obj.keys()  # noqa: SIM118 - Blender RNA iteration differs from ID property keys
    if k.startswith("MPFB_HUM_")
}


def material(name, color):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = m.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (*color, 1)
    bs.inputs["Roughness"].default_value = 0.62
    return m


shorts = material("Training shorts", (0.027, 0.045, 0.072))
top = material("Training top", (0.045, 0.122, 0.136))


def fitted_kit(mat, H):
    # In the A-pose the arms are clear of the hips. Use the same opaque
    # sportswear for each sample without imposing a garment's own silhouette.
    tree = mat.node_tree

    def node(kind):
        return tree.nodes.new("ShaderNode" + kind)

    def feed(socket, value):
        if isinstance(value, (float, int)):
            socket.default_value = value
        else:
            tree.links.new(value, socket)

    def calc(op, a, b=0):
        t = node("Math")
        t.operation = op
        feed(t.inputs[0], a)
        feed(t.inputs[1], b)
        return t.outputs[0]

    sep = node("SeparateXYZ")
    feed(sep.inputs[0], node("TexCoord").outputs["Object"])
    x = calc("ABSOLUTE", sep.outputs["X"])
    z = sep.outputs["Z"]

    def between(v, a, b):
        return calc("MULTIPLY", calc("GREATER_THAN", v, a * H), calc("LESS_THAN", v, b * H))

    def cover(mask, material):
        out = next(n for n in tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
        original = out.inputs[0].links[0].from_socket
        mixer = node("MixShader")
        feed(mixer.inputs[0], mask)
        feed(mixer.inputs[1], original)
        cloth = node("BsdfPrincipled")
        cloth.inputs["Base Color"].default_value = (
            material.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value
        )
        cloth.inputs["Roughness"].default_value = 0.65
        feed(mixer.inputs[2], cloth.outputs[0])
        feed(out.inputs[0], mixer.outputs[0])

    cover(calc("MULTIPLY", between(z, 0.305, 0.544), between(x, -1, 0.18)), shorts)
    if who == "maya":
        strap = calc("MULTIPLY", between(z, 0.754, 0.869), between(x, 0.047, 0.076))
        body = calc("MULTIPLY", between(z, 0.61, 0.772), between(x, -1, 0.112))
        cover(calc("MAXIMUM", strap, body), top)


s = arm.matrix_world.to_scale().x
H = 1.771 if who == "sam" else 1.668
pitch = 1.24 if angle == 0 else 0.85
for o in list(scene.objects):
    if o.type != "MESH":
        continue
    if o.name in ("Phone", "Icosphere") or "accessory" in o.name.lower():
        o.hide_render = True
        continue
    if mode == "portrait":
        continue
    if "casualsuit" in o.name or o == original or "shoes" in o.name or "ankle" in o.name:
        o.hide_render = True
        continue
    o.hide_render = True
    for index in range(4):
        dupe = o.copy()
        scene.collection.objects.link(dupe)
        dupe.hide_render = False
        dupe.matrix_world = (
            Matrix.Translation(((index - 1.5) * pitch, 0, 0))
            @ Matrix.Rotation(math.radians(angle), 4, "Z")
            @ o.matrix_world
        )
if mode != "portrait":

    def generate(p):
        a, uv, faces, _ = recover(data, p)
        a = a[: 1 + max(i for f in faces for i, t in f)] * s
        a[:, 1] -= a[:, 1].min()
        return a, uv, faces

    base, uv, faces = generate(params)
    H = base[:, 1].max()
    fitted_kit(mat, H)
    # Align the reference crown with the original before blending the neck.
    base[:, 1] += max(v.co.z for v in original.data.vertices) * s - H
    for index, (muscle, weight, inseam) in enumerate(
        [(0.29, 0.20, 0.041), (None, None, 0), (1.0, 0.64, 0), (0.35, 0.96, -0.040)]
    ):
        if muscle is None:
            a = base.copy()
        else:
            a = generate(dict(params, MPFB_HUM_muscle=muscle, MPFB_HUM_weight=weight))[0]
            a[:, 1] *= H / a[:, 1].max()
            # Keep the same face, eyes and hair while varying the trunk and limbs.
            f = np.clip((base[:, 1] / H - 0.78) / 0.065, 0, 1)[:, None]
            a += f * f * (3 - 2 * f) * (base - a)
            a[:, 1] += np.interp(base[:, 1] / H, [0, 0.46, 0.78, 1], [0, inseam, 0, 0])
        a[:, 1] -= a[:, 1].min()
        mesh = bpy.data.meshes.new("MPFB")
        mesh.from_pydata(a[:, [0, 2, 1]] * [1, -1, 1], [], [[i for i, t in face] for face in faces])
        mesh.update()
        layer = mesh.uv_layers.new()
        mesh.materials.append(mat)
        for poly, face in zip(mesh.polygons, faces):
            for loop, (_, t) in zip(poly.loop_indices, face):
                layer.data[loop].uv = uv[t]
            poly.use_smooth = True
        obj = bpy.data.objects.new("MPFB - " + str(index), mesh)
        scene.collection.objects.link(obj)
        obj.location.x = (index - 1.5) * pitch
        obj.rotation_euler.z = math.radians(angle)
        obj.modifiers.new("Smooth", "SUBSURF").render_levels = 2
scene.render.engine = "CYCLES"
scene.cycles.samples = quality
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 3
scene.cycles.diffuse_bounces = 1
scene.cycles.sample_clamp_indirect = 2.0
scene.cycles.transparent_max_bounces = 16
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.world = bpy.data.worlds.new("Soft light")
scene.world.color = (0.36, 0.39, 0.45)
bpy.ops.mesh.primitive_plane_add(size=160, location=(0, 0, -0.002))
floor = bpy.context.object
floor.data.materials.append(material("Studio", (0.205, 0.239, 0.269)))


def point(o, at):
    o.rotation_euler = (Vector(at) - o.location).to_track_quat("-Z", "Y").to_euler()


def light(pos, energy, size, color):
    bpy.ops.object.light_add(type="AREA", location=pos)
    l = bpy.context.object
    l.data.energy = energy
    l.data.shape = "DISK"
    l.data.size = size
    l.data.color = color
    point(l, (0, 0, 1))


light((-3, -4, 4.5), 370, 4.5, (1, 0.935, 0.871))
light((3, -2, 2.6), 115, 3, (0.81, 0.89, 1))
light((1, 2, 3.4), 380, 3, (1, 0.96, 0.85))
scene.render.resolution_percentage = 100
bpy.ops.object.camera_add()
cam = bpy.context.object
scene.camera = cam
cam.data.type = "ORTHO"
if mode == "portrait":
    z = H - 0.153
    cam.location = (0.145, -3, z)
    point(cam, (0, -0.04, z))
    cam.data.ortho_scale = 0.425
    scene.render.resolution_x = scene.render.resolution_y = 1000
else:
    cx = 0 if angle == 0 else (0.23 if who == "sam" else 0.19)
    cam.location = (cx, -7, 0.915)
    point(cam, (cx, 0, 0.915))
    cam.data.ortho_scale = 4 * pitch
    scene.render.resolution_x = int(pitch * (1000 if quality < 5 else 2260))
    scene.render.resolution_y = 490 if quality < 5 else 1120
scene.render.filepath = str(Path(output).resolve())
bpy.ops.render.render(write_still=True)
