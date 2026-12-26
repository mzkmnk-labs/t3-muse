"""Render the bell, approval coin, check and clouds on transparent backgrounds. Run inside Blender."""

import sys
from math import cos, pi, sin
from pathlib import Path

import bpy

if not bpy.app.background:
    raise RuntimeError("Use blender --background to keep the active scene intact")

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "build" / "plates"
OUT.mkdir(exist_ok=True, parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in ("METAL", "OPTIX", "CUDA", "HIP"):
    try:
        prefs.compute_device_type = backend
    except TypeError:
        continue
    prefs.refresh_devices()
    if any(dev.type == backend for dev in prefs.devices):
        for dev in prefs.devices:
            dev.use = dev.type == backend
        scene.cycles.device = "GPU"
        break
scene.render.film_transparent = True
scene.render.image_settings.color_mode = "RGBA"
scene.render.image_settings.compression = 12
scene.render.use_persistent_data = True
scene.cycles.max_bounces = 5
scene.cycles.use_denoising = True
scene.cycles.use_adaptive_sampling = False
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.world = bpy.data.worlds.new("Lilac bounce")
scene.world.color = (0.43, 0.38, 0.53)
bpy.ops.object.camera_add(location=(0, -11, 0.62))
cam = scene.camera = bpy.context.object
cam.rotation_euler = (-cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "ORTHO"
cam.data.ortho_scale = 4.05


def light(name, xyz, power, color, sx, sy):
    bpy.ops.object.light_add(type="AREA", location=xyz)
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = (-obj.location).to_track_quat("-Z", "Y").to_euler()
    obj.data.shape = "RECTANGLE"
    obj.data.size, obj.data.size_y = sx, sy
    obj.data.energy, obj.data.color = power, color
    return obj


light("Softbox", (-4, -4, 5), 630, (1, 0.88, 0.76), 4, 4)
light("Window", (4, -3, 2), 340, (0.76, 0.86, 1), 2, 5)
light("Edge", (2, 2, 3), 870, (1, 0.77, 0.48), 2, 3)
light("Ribbon", (-4, 1, 1), 530, (0.57, 0.64, 1), 1, 5)
light("Peach bounce", (0, -4, -3), 210, (1, 0.79, 0.68), 5, 2)


def paint(name, hex_color, rough=0.35, metal=0, coat=0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = [
        pow(int(hex_color[i : i + 2], 16) / 255, 2.2) for i in (0, 2, 4)
    ] + [1]
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Coat Weight"].default_value = coat
    return mat


white = paint("Chalk", "fff9fc")
chrome = paint("Piping", "c2d1ed", 0.23, 0.93)
bronze = paint("Bell underside", "a44936")
grape = paint("Grape", "5824b8", 0.31, 0.14)
gold = paint("Marigold", "ff9b15", 0.25, 0.55, 0.25)
green = paint("Jade", "00bd6c", 0.33, 0.25, 0.18)


def start(name):
    global pivot
    bpy.ops.object.empty_add(type="PLAIN_AXES")
    pivot = bpy.context.object
    pivot.name = name
    return pivot


def finish(obj, mat):
    obj.parent = pivot
    obj.name = mat.name
    obj.data.materials.append(mat)
    if obj.type == "MESH":
        for p in obj.data.polygons:
            p.use_smooth = True
    return obj


def ball(loc, scale, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=40, location=loc)
    obj = bpy.context.object
    obj.scale = scale
    return finish(obj, mat)


def tube(points, radius, mat, closed=False):
    c = bpy.data.curves.new("Trim", "CURVE")
    c.dimensions = "3D"
    c.resolution_u = 6
    c.bevel_depth, c.bevel_resolution = radius, 5
    c.use_fill_caps = True
    spline = c.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    spline.use_cyclic_u = closed
    for pt, co in zip(spline.bezier_points, points):
        pt.co = co
        pt.handle_left_type = pt.handle_right_type = "AUTO"
    obj = bpy.data.objects.new("Trim", c)
    scene.collection.objects.link(obj)
    return finish(obj, mat)


def grid(rows, mat):
    n = len(rows[0])
    verts = [point for row in rows for point in row]
    faces = [
        (k + i, k + (i + 1) % n, k + n + (i + 1) % n, k + n + i)
        for k in range(0, len(verts) - n, n)
        for i in range(n)
    ]
    mesh = bpy.data.meshes.new(mat.name)
    mesh.from_pydata(verts, [], faces)
    obj = bpy.data.objects.new(mat.name, mesh)
    scene.collection.objects.link(obj)
    return finish(obj, mat)


def lathe(profile, mat):
    pts = [[(r * cos(t), r * sin(t), z) for t in ring(80)] for z, r in profile]
    obj = grid(pts, mat)
    mod = obj.modifiers.new("Polish", "SUBSURF")
    mod.render_levels = 2
    return obj


def ring(n):
    return [i * 2 * pi / n for i in range(n)]


def render(name, index, size, samples):
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.cycles.samples = samples
    scene.render.filepath = str(OUT / f"{name}{index:03d}.png")
    bpy.ops.render.render(write_still=True)


def bell():
    start("Gadget bell")
    tube([(0.258 * cos(a), 0, 1.09 + 0.26 * sin(a)) for a in ring(20)], 0.094, gold, True)
    lathe(
        [
            (-0.87, 0),
            (-0.87, 1.19),
            (-0.82, 1.22),
            (-0.74, 1.2),
            (-0.51, 0.94),
            (-0.27, 0.91),
            (0.38, 0.85),
            (0.76, 0.7),
            (1, 0.28),
            (1.04, 0.15),
            (1.04, 0),
        ],
        gold,
    )
    tube([(1.16 * cos(a), 1.16 * sin(a), -0.835) for a in ring(36)], 0.108, gold, True)
    lathe([(-0.935, 0), (-0.934, 1.11), (-0.92, 1.12)], bronze)
    ball((0, 0, -0.942), (0.394,) * 3, grape)
    return pivot


def check():
    start("Checks passed")
    lathe(
        [
            (-0.35, 0),
            (-0.35, 1.24),
            (-0.34, 1.36),
            (-0.28, 1.5),
            (-0.13, 1.56),
            (0.13, 1.56),
            (0.28, 1.5),
            (0.34, 1.36),
            (0.35, 1.24),
            (0.35, 0),
        ],
        green,
    )
    tube([(1.54 * cos(t), 1.54 * sin(t), 0) for t in ring(64)], 0.031, chrome, True)
    pts = [
        (-0.746, -0.004, 0.393),
        (-0.33, -0.425, 0.393),
        (-0.248, -0.483, 0.393),
        (-0.172, -0.431, 0.393),
        (0.74, 0.525, 0.393),
    ]
    tube(pts[:3], 0.145, white)
    tube(pts[2:], 0.145, white)
    ball(pts[2], (0.145,) * 3, white)
    for p in (pts[0], pts[-1]):
        ball(p, (0.145,) * 3, white)
    return pivot


def decision():
    # A purple request on the reverse of the green approval coin.
    check()
    lathe([(-0.395, 0), (-0.39, 1.26), (-0.36, 1.43), (-0.21, 1.557), (-0.09, 1.567), (-0.019, 1.56)], grape)
    hook = [
        (x, y, -0.425)
        for x, y in [
            (0.43, 0.4),
            (0.31, 0.675),
            (-0.12, 0.78),
            (-0.47, 0.51),
            (-0.39, 0.14),
            (-0.04, -0.12),
            (0, -0.285),
        ]
    ]
    tube(hook, 0.151, white)
    for p in [hook[0], hook[-1], (0, -0.76, -0.435)]:
        ball(p, (0.155,) * 3, white)
    return pivot


def cloud():
    start("Cirrus")
    for x, y, z, r in [
        (-1, 0.1, -0.12, 0.49),
        (-0.63, 0.03, 0.01, 0.61),
        (0.24, 0, 0.11, 0.88),
        (1, 0.03, -0.087, 0.56),
        (-0.38, -0.37, -0.19, 0.54),
        (0.53, -0.51, -0.15, 0.46),
        (-1.42, -0.06, -0.24, 0.24),
        (1.45, -0.14, -0.32, 0.29),
    ]:
        ball((x, y, z), (r * 1.13, r, 0.91 * r), white)
    return pivot


def shoot(name, make, count, size, samples):
    if requested and name not in requested and "proof" not in requested:
        return
    model = make()
    for i in range(count):
        if "proof" in requested and i not in (0, count // 2, count - 1):
            continue
        k = 2 * i / max(1, count - 1) - 1
        angles = {
            "bell": (-0.21, 0.5 * k, k * 0.36),
            "check": (pi / 2 + 0.12, -0.08, k * 1.13),
            "decision": (pi / 2 + 0.12, -0.08, 0.06 + (pi + 0.26) * (1 - k) / 2),
            "cloud": (-0.15, 0.07, k * 0.4),
        }
        model.rotation_euler = angles[name]
        if "proof" in requested:
            render("p" + name, i, 600, 6)
        elif not (OUT / f"{name}{i:03d}.png").exists():
            render(name, i, size, samples)
    for child in list(model.children):
        bpy.data.objects.remove(child, do_unlink=True)
    bpy.data.objects.remove(model, do_unlink=True)


if __name__ == "__main__":
    requested = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    shoot("cloud", cloud, 3, 1024, 16)
    shoot("bell", bell, 25, 768, 12)
    shoot("check", check, 27, 768, 12)
    shoot("decision", decision, 39, 562, 10)
