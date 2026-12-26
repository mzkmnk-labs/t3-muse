"""Build the vinyl cast and render transparent turntables. Run inside Blender."""

import math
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


cream = paint("Butter", "ffce68", 0.39)
honey = paint("Honey", "e8ab4a", 0.45)
pale = paint("Lemon", "ffda7e", 0.4)
skin = paint("Porcelain", "ffd4b9", 0.52)
pink = paint("Rose", "ff9682", 0.45)
lip = paint("Smile", "a44936")
horn = paint("Onyx", "171224", 0.32, 0.28)
frame = paint("Acetate", "0d0917", 0.21, 0.42, 0.32)
lens = paint("Smoked", "231921", 0.29, 0.7, 0.12)
eyes = paint("Ink", "06040a", 0.2, 0.55)
blue = paint("Cornflower", "628cfe", 0.32, 0.1, 0.16)
jersey = paint("Sky", "6fa8ff", 0.47)
navy = paint("Indigo", "233379", 0.48)
white = paint("Chalk", "fff9fc")
chrome = paint("Piping", "c2d1ed", 0.23, 0.93)
lilac = paint("Lilac", "a37aff", 0.24, 0.3, 0.35)
grape = paint("Grape", "5824b8", 0.31, 0.14)
gold = paint("Marigold", "ff9b15", 0.25, 0.55, 0.25)
green = paint("Jade", "00bd6c", 0.33, 0.25, 0.18)


def start(name):
    global pivot
    bpy.ops.object.empty_add(type="PLAIN_AXES")
    pivot = bpy.context.object
    pivot.name = name
    return pivot


def finish(obj, mat, smooth=True):
    obj.parent = pivot
    obj.name = mat.name
    obj.data.materials.append(mat)
    if smooth and obj.type == "MESH":
        for p in obj.data.polygons:
            p.use_smooth = True
    return obj


def ball(loc, scale, mat, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=40, location=loc)
    obj = bpy.context.object
    obj.scale = scale
    obj.rotation_euler = rot
    return finish(obj, mat)


def box(loc, scale, bevel, mat, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    obj = bpy.context.object
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.rotation_euler = rot
    mod = obj.modifiers.new("Soft corners", "BEVEL")
    mod.width, mod.segments = bevel, 8
    obj.modifiers.new("Normal", "WEIGHTED_NORMAL")
    return finish(obj, mat, False)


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


def lathe(profile, mat, center=(0, 0, 0), tilt=0):
    pts = [[(r * cos(t), r * sin(t), z) for t in ring(80)] for z, r in profile]
    obj = grid(pts, mat)
    obj.location = center
    obj.rotation_euler.y = tilt
    mod = obj.modifiers.new("Polish", "SUBSURF")
    mod.render_levels = 2
    return obj


def ring(n):
    return [i * 2 * pi / n for i in range(n)]


def signed(x, p):
    return math.copysign(abs(x) ** p, x)


def lou():
    # Soft, flared tracksuit, zipper pull and sleeves.
    start("Lou")
    ball((0, 0.05, -1.92), (0.84, 0.67, 0.83), jersey)
    ball((0, 0, -1.29), (0.66, 0.61, 0.26), blue)
    for s in (-1, 1):
        ball((s * 0.73, 0.025, -1.95), (0.37, 0.48, 0.64), jersey, (0, -s * 0.46, 0))
        for off in (0.0, 0.12):
            tube(
                [
                    (s * (0.59 + off), -0.31, -1.45),
                    (s * (0.76 + off), -0.43, -1.62),
                    (s * (0.86 + off), -0.45, -1.84),
                    (s * (1 + off), -0.39, -2.23),
                ],
                0.035,
                white,
            )
    tube([(0, -0.64, -1.35), (0, -0.64, -1.7), (0, -0.625, -2.22)], 0.036, navy)
    box((0, -0.668, -1.45), (0.049, 0.035, 0.09), 0.025, chrome)
    tube([(0.097 * cos(t), -0.722, -1.56 + 0.108 * sin(t)) for t in ring(16)], 0.022, chrome, True)
    # Rounded bob with individual sculpted locks. A row is a cross-section
    # perpendicular to a meridian of the head.
    ball((0, 0.23, 0.16), (1.52, 1.24, 1.5), honey)
    ball((0, -0.16, -0.24), (1.29, 1.11, 1.04), skin)

    def lock(angle, end, width, bulge, drift, mat):
        rows = []
        for i in range(49):
            u = i / 48
            b = 0.018 + (end - 0.018) * u
            a = angle + drift * (u**1.8 - 0.54)
            dr = 0.03 + sin(pi * u) ** 0.56
            radius = (1.43 + bulge) * sin(b) + max(0, b - 1.72) * 0.33
            z = 0.13 + 1.5 * cos(b) - max(0, b - 1.65) * 0.37
            row = []
            for t in ring(24):
                x = width * dr * cos(t)
                h = 0.245 * dr * sin(t)
                r = radius + h * sin(b)
                row.append((r * sin(a) + x * cos(a), 0.03 - 0.91 * r * cos(a) + x * sin(a), z + h * cos(b)))
            rows.append(row)
        grid(rows[::-1], mat)

    for i in range(9):
        for s in (-1, 1):
            lock(
                s * (1.02 + 0.247 * i),
                2.32 + 0.065 * cos(i * 4),
                0.36,
                0.035 * cos(i * 5),
                s * 0.08,
                (cream, honey, cream, pale)[i % 4],
            )
    for s in (-1, 1):
        lock(s * 0.85, 2.32, 0.318, 0.085, s * 0.17, cream)
        lock(s * 0.71, 2.18, 0.255, 0.105, s * 0.07, pale)
    for i, a in enumerate([-0.53, 0.52, -0.31, 0.28, -0.083, 0.097]):
        lock(
            a,
            [1.82, 1.8, 1.69, 1.74, 1.71, 1.72][i],
            0.292,
            0.06 + 0.011 * i,
            0.11 if i % 2 else -0.02,
            [pale, cream, cream, pale, pale, cream][i],
        )
    for s in (-1, 1):
        lathe(
            [(-0.11, 0), (-0.1, 0.225), (0.03, 0.208), (0.26, 0.135), (0.42, 0.042), (0.435, 0)],
            horn,
            (s * 0.895, -0.888, 0.963),
            s * 0.53,
        )
        # Cheek marks, behind the glasses.
        ball((s * 0.764, -0.916, -0.635), (0.147, 0.038, 0.068), pink, (0, 0, s * 0.57))
    for z in (0.29, 0.41):
        box((-0.865, -1.291, z), (0.18, 0.055, 0.041), 0.029, blue, (0, 0.055, -0.5))
    for a in (0.78, -0.78):
        box((1.085, -1.235, 0.225), (0.178, 0.055, 0.046), 0.03, blue, (0, a, 0.62))
    # Acetate frame. Superellipse with a wider brow, wrapped around the face.
    for s in (-1, 1):

        def rim(t, k=1, d=0, s=s):
            h = signed(sin(t), 0.77)
            x = 0.512 * s + 0.456 * signed(cos(t), 0.79) * k * (1 + 0.12 * h)
            return (x, -1.495 + x * x * 0.272 + d, -0.30 + 0.365 * h * k + 0.024 * s * (x - 0.512 * s))

        tube([rim(t) for t in ring(40)], 0.059, frame, True)
        grid([[rim(t, 1 - i / 24, -0.036 * sin(i * pi / 48)) for t in ring(72)] for i in range(25)], lens)
        ball((s * 0.53, -1.466, -0.291), (0.103, 0.03, 0.257), eyes, (0, 0, s * 0.27))
        tube(
            [(s * 0.985, -1.218, -0.12), (s * 1.139, -0.96, -0.093), (s * 1.19, -0.36, -0.095)], 0.049, frame
        )
        ball((s * 0.966, -1.276, -0.109), (0.023, 0.023, 0.023), chrome)
    tube([(-0.53, -1.422, 0.066), (0, -1.494, 0.041), (0.53, -1.422, 0.066)], 0.042, frame)
    tube([(-0.114, -1.487, -0.17), (0, -1.511, -0.12), (0.114, -1.487, -0.17)], 0.053, frame)
    tube([(-0.139, -1.079, -0.802), (0, -1.048, -0.846), (0.139, -1.079, -0.802)], 0.013, lip)
    return pivot


def render(name, index, size, samples):
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.cycles.samples = samples
    scene.render.filepath = str(OUT / f"{name}{index:03d}.png")
    bpy.ops.render.render(write_still=True)


def key():
    start("Lou key")
    bands = [
        (0.49, 1.405),
        (0.47, 1.48),
        (0.402, 1.52),
        (0.28, 1.52),
        (0.24, 1.5),
        (0.21, 1.455),
        (0.16, 1.515),
        (0.1, 1.53),
        (-0.18, 1.49),
        (-0.32, 1.435),
        (-0.39, 1.36),
        (-0.415, 1.28),
        (-0.418, 0.001),
    ]

    def shape(d, r):
        return [(r * signed(cos(t), 0.39), d, r * signed(sin(t), 0.39)) for t in ring(112)]

    for a, b, mat in [(0, 4, grape), (4, 6, chrome), (6, 11, lilac), (11, 12, white)]:
        obj = grid([shape(d, r) for d, r in bands[a : b + 1]], mat)
        if mat == white:
            decal = paint("Porcelain inlay", "ffffff", 0.29, 0, 0.12)
            nodes = decal.node_tree.nodes
            nodes.get("Principled BSDF").inputs["Specular IOR Level"].default_value = 0.12
            tex = nodes.new("ShaderNodeTexImage")
            tex.image = bpy.data.images.load(str(ROOT / "assets" / "lou.png"))
            decal.node_tree.links.new(tex.outputs["Color"], nodes.get("Principled BSDF").inputs["Base Color"])
            obj.data.materials[0] = decal
            uv = obj.data.uv_layers.new()
            for loop in obj.data.loops:
                x, _y, z = obj.data.vertices[loop.vertex_index].co
                uv.data[loop.index].uv = (0.5 + x / 2.58, 0.5 + z / 2.58)
    return pivot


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
    lathe([(-0.935, 0), (-0.934, 1.11), (-0.92, 1.12)], lip)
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
            "lou": (0.06 + 0.10 * sin(k * pi), 0.065 * cos(pi * k), k * 0.91),
            "key": (0.17 - 0.19 * k, -0.13, -0.94 * k),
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
    shoot("lou", lou, 81, 1192, 14)
    shoot("key", key, 31, 960, 12)
    shoot("cloud", cloud, 3, 1024, 16)
    shoot("bell", bell, 25, 768, 12)
    shoot("check", check, 27, 768, 12)
    shoot("decision", decision, 39, 562, 10)
