"""Reconstruct CC0 MPFB2 adult A-poses for bake_market_person.py."""

import gzip
import itertools
import json
import math

import numpy as np


def recover(path, params):
    xyz, uv, faces = [], [], []
    group = None
    for line in (path / "3dobjs/base.obj").read_text().splitlines():
        if line.startswith("v "):
            xyz.append(list(map(float, line.split()[1:])))
        if line.startswith("vt "):
            uv.append(list(map(float, line.split()[1:3])))
        if line.startswith("g "):
            group = line.split()[1]
        if line.startswith("f ") and group == "body":
            faces.append([tuple(int(k) - 1 for k in x.split("/")[:2]) for x in line.split()[1:]])
    xyz = np.asarray(xyz)

    def blend(k, names, knots=(0.0, 0.5, 1.0)):
        w = np.interp(params["MPFB_HUM_" + k], knots, range(len(names)))
        return [(a, 1 - abs(i - w)) for i, a in enumerate(names) if abs(i - w) < 0.999999]

    sex = "male" if params["MPFB_HUM_gender"] == 1 else "female"
    age = blend("age", ["child", "young", "old"], (0.1875, 0.5, 1.0))
    muscle = blend("muscle", ["minmuscle", "averagemuscle", "maxmuscle"])
    weight = blend("weight", ["minweight", "averageweight", "maxweight"])

    def apply(prefix, *axes):
        for pairs in itertools.product(*axes):
            names, factors = zip(*pairs)
            if "" in names:
                continue
            filename = path / "targets" / (prefix + "-".join(names) + ".target.gz")
            with gzip.open(filename) as f:
                lines = [l for l in f if l.strip() and not l.startswith(b"#")]
            if not lines:
                continue
            data = np.loadtxt(lines, ndmin=2)
            xyz[data[:, 0].astype(int)] += math.prod(factors) * data[:, 1:]

    gender = [(sex, 1.0)]
    apply(
        "macrodetails/",
        [(r, params["MPFB_HUM_" + r]) for r in ("african", "asian", "caucasian")],
        gender,
        age,
    )
    apply("macrodetails/universal-", gender, age, muscle, weight)
    apply(
        "macrodetails/proportions/",
        gender,
        age,
        muscle,
        weight,
        blend("proportions", ["uncommonproportions", "", "idealproportions"]),
    )
    if sex == "female":
        for cup, a in blend("cupsize", ["mincup", "averagecup", "maxcup"]):
            for firmness, b in blend("firmness", ["minfirmness", "averagefirmness", "maxfirmness"]):
                if (cup, firmness) != ("averagecup", "averagefirmness"):
                    apply("breast/", gender, age, muscle, weight, [(cup, a)], [(firmness, b)])
    weights = json.loads((path / "rigs/standard/weights.game_engine.json").read_text())["weights"]
    return xyz * 0.1, uv, faces, weights


def bind(path, arm, original):
    """Use MPFB's game_engine weights, retaining the source armature and animation."""
    import bpy

    params = {
        k: obj[k]
        for obj in (original, original.data, arm, arm.data)
        for k in obj.keys()  # noqa: SIM118 - Blender RNA iteration differs from ID property keys
        if k.startswith("MPFB_HUM_")
    }
    xyz, uv, faces, weights = recover(path, params)
    n = 1 + max(i for f in faces for i, t in f)
    xyz = xyz[:n]
    xyz[:, 1] += max(v.co.z for v in original.data.vertices) - xyz[:, 1].max() + 0.002
    mesh = bpy.data.meshes.new("Complete MPFB")
    mesh.from_pydata(xyz[:, [0, 2, 1]] * [1.0, -1.0, 1.0], [], [[i for i, t in f] for f in faces])
    mesh.update()
    layer = mesh.uv_layers.new()
    for poly, face in zip(mesh.polygons, faces):
        for loop, (_, t) in zip(poly.loop_indices, face):
            layer.data[loop].uv = uv[t]
    body = bpy.data.objects.new("Uncut", mesh)
    bpy.context.collection.objects.link(body)
    body.matrix_world = original.matrix_world.copy()
    for name, vertices in weights.items():
        group = body.vertex_groups.new(name=name)
        for i, w in vertices:
            if i < n:
                group.add([i], w, "REPLACE")
    bpy.context.view_layer.objects.active = body
    mod = body.modifiers.new("Shared surface", "DECIMATE")
    mod.ratio = 0.32
    bpy.ops.object.modifier_apply(modifier=mod.name)
    body.modifiers.new("Pose", "ARMATURE").object = arm
    mesh = body.data
    mesh.calc_loop_triangles()
    ids = []
    coords = []
    index = []
    seen = {}
    for tri in mesh.loop_triangles:
        for l in tri.loops:
            v = mesh.loops[l].vertex_index
            u, t = mesh.uv_layers.active.data[l].uv
            key = (v, round(u, 6), round(t, 6))
            if key not in seen:
                seen[key] = len(ids)
                ids.append(v)
                coords.append((u, 1 - t))
            index.append(seen[key])
    return body, np.array(ids), np.asarray(coords), np.asarray(index)


def snapshot(bound, arm, graph, ground):
    body, ids, _, _ = bound
    evaluated = body.evaluated_get(graph)
    mat = np.array(evaluated.matrix_world)
    vertices = evaluated.data.vertices
    raw = np.empty(len(vertices) * 3, np.float32)
    vertices.foreach_get("co", raw)
    pos = raw.reshape(-1, 3)[ids] @ mat[:3, :3].T + mat[:3, 3]
    vertices.foreach_get("normal", raw)
    normals = raw.reshape(-1, 3)[ids] @ np.linalg.inv(mat[:3, :3])
    normals /= np.maximum(1.0e-6, np.linalg.norm(normals, axis=1)[:, None])
    bones = arm.evaluated_get(graph).pose.bones
    joints = np.array([arm.matrix_world @ b.head for b in bones])
    for a in (pos, joints):
        a[:, 2] -= ground

    def orient(a):
        return a[:, [0, 2, 1]] * [1, 1, -1]

    return orient(pos), orient(normals), orient(joints)
