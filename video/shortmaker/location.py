"""場所。草の地面、家、空、光。新しい場所は関数を作って LOCATIONS に足す。"""
import math

import bpy
import numpy as np

from .materials import new_material, plain, rgba

HOUSE = (3.0, 2.6, 2.1)  # 幅, 奥行, 壁の高さ


def _mesh(name, verts, faces, material, parent=None):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    obj.parent = parent
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _box(name, center, size, material, parent=None):
    v = [tuple(center[a] + size[a] * s[a] / 2 for a in range(3))
         for s in ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1))]
    f = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return _mesh(name, v, f, material, parent)


def _grass_material():
    m, tree, bsdf = new_material("grass")
    pos = tree.nodes.new("ShaderNodeNewGeometry")
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.9
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = 0.35, 0.65
    ramp.color_ramp.elements[0].color = rgba("#5E9E3F")
    ramp.color_ramp.elements[1].color = rgba("#8CC152")
    tree.links.new(pos.outputs["Position"], noise.inputs["Vector"])
    tree.links.new(noise.outputs[0], ramp.inputs[0])
    tree.links.new(ramp.outputs[0], bsdf.inputs["Base Color"])
    # 法線を真上に固定し、葉の裏表に関係なく地面と同じ明るさでなじませる
    up = tree.nodes.new("ShaderNodeCombineXYZ")
    up.inputs[2].default_value = 1.0
    tree.links.new(up.outputs[0], bsdf.inputs["Normal"])
    return m


def _grass_blades(rng, material, house, count=26000):
    """草の葉を1つのメッシュにまとめる。手前ほど密にし、家の中には生やさない。"""
    x = rng.uniform(-7, 7, count)
    y = -5 + 17 * rng.random(count) ** 1.5
    if house:
        a = math.radians(house["rotation_deg"])
        dx, dy = x - house["position"][0], y - house["position"][1]
        inside = (abs(dx * math.cos(a) + dy * math.sin(a)) < HOUSE[0] / 2 + 0.1) & (
            abs(-dx * math.sin(a) + dy * math.cos(a)) < HOUSE[1] / 2 + 0.1)
        x, y = x[~inside], y[~inside]
    n = len(x)
    h, ang, lean = rng.uniform(0.04, 0.11, n), rng.uniform(0, math.pi, n), rng.uniform(-0.04, 0.04, (n, 2))
    wx, wy = np.cos(ang) * 0.012, np.sin(ang) * 0.012
    v = np.empty((n, 3, 3))
    v[:, 0] = np.stack([x - wx, y - wy, 0 * x], 1)
    v[:, 1] = np.stack([x + wx, y + wy, 0 * x], 1)
    v[:, 2] = np.stack([x + lean[:, 0], y + lean[:, 1], h], 1)
    obj = _mesh("grass_blades", v.reshape(-1, 3).tolist(), np.arange(n * 3).reshape(-1, 3).tolist(), material)
    obj.visible_shadow = False  # 細かい影は見えにくいうえ描画が重くなる


def _house(spec):
    root = bpy.data.objects.new("house", None)
    root.location = (*spec["position"], 0)
    root.rotation_euler.z = math.radians(spec["rotation_deg"])
    bpy.context.scene.collection.objects.link(root)
    w, d, h = HOUSE
    wall, roof = plain("wall", spec["wall"]), plain("roof", spec["roof"])
    wood, glass = plain("wood", "#7B5236"), plain("glass", "#9FD0DE")
    top, half = h + 1.25, w / 2
    # 妻側(三角の壁)が正面
    _mesh("walls", [(-half, -d / 2, 0), (half, -d / 2, 0), (half, -d / 2, h), (0, -d / 2, top), (-half, -d / 2, h),
                    (-half, d / 2, 0), (half, d / 2, 0), (half, d / 2, h), (0, d / 2, top), (-half, d / 2, h)],
          [(0, 1, 2, 3, 4), (9, 8, 7, 6, 5), (1, 6, 7, 2), (5, 0, 4, 9)], wall, root)
    slope, pitch = math.hypot(half, top - h) + 0.35, math.atan2(top - h, half)
    over = 0.12 * math.tan(pitch)  # 頂上で左右の屋根板の上面がぴったり合う長さ
    for sx in (-1, 1):
        r = _box("roof", (sx * (slope - over) / 2, 0, 0.06), (slope + over, d + 0.5, 0.12), roof, root)
        r.location.z, r.rotation_euler.y = top, sx * pitch
    _box("chimney", (0.85, 0.5, top - 0.1), (0.32, 0.32, 1.0), plain("brick", "#A2674C"), root)
    front = -d / 2
    _box("door", (-0.6, front, 0.75), (0.8, 0.1, 1.5), wood, root)
    _box("knob", (-0.32, front - 0.07, 0.75), (0.07, 0.07, 0.07), plain("knob", "#E9C46A"), root)
    _box("step", (-0.6, front - 0.25, 0.06), (1.1, 0.5, 0.12), plain("stone", "#B9B4A7"), root)
    _box("window_frame", (0.65, front, 1.2), (0.86, 0.08, 0.8), wood, root)
    for ix in (-1, 1):
        for iz in (-1, 1):
            _box("window", (0.65 + ix * 0.19, front - 0.02, 1.2 + iz * 0.175), (0.32, 0.08, 0.29), glass, root)


def _sky_and_sun():
    world = bpy.data.worlds.new("sky")
    bpy.context.scene.world = world
    world.use_nodes = True
    world.probe_resolution = "128"  # 既定の1024は毎フレーム計算し直されて重い。空は単純なので十分
    tree = world.node_tree
    bg = next(n for n in tree.nodes if n.type == "BACKGROUND")
    coord, sep = tree.nodes.new("ShaderNodeTexCoord"), tree.nodes.new("ShaderNodeSeparateXYZ")
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = rgba("#DDF1F7")
    ramp.color_ramp.elements[1].color, ramp.color_ramp.elements[1].position = rgba("#6DB7E4"), 0.55
    tree.links.new(coord.outputs["Generated"], sep.inputs[0])
    tree.links.new(sep.outputs["Z"], ramp.inputs[0])
    tree.links.new(ramp.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy, sun.data.angle = 2.6, math.radians(0.5)  # 影のふちをくっきりさせ、ざらつきを防ぐ
    sun.data.color = (1.0, 0.95, 0.86)
    sun.rotation_euler = (math.radians(48), 0, math.radians(-38))
    bpy.context.scene.collection.objects.link(sun)


def _clouds(rng):
    white = plain("cloud", "#FFFFFF")
    for cx, cz in ((-7, 15), (6, 19), (1, 26)):
        for _ in range(4):
            _box("cloud", (cx + rng.uniform(-2.5, 2.5), 45 + rng.uniform(-1, 1), cz + rng.uniform(-0.6, 0.6)),
                 (rng.uniform(2.5, 5), 2, rng.uniform(1, 2)), white)


def meadow(spec):
    rng = np.random.default_rng(spec["seed"])
    grass = _grass_material()
    _mesh("ground", [(-80, -30, 0), (80, -30, 0), (80, 120, 0), (-80, 120, 0)], [(0, 1, 2, 3)], grass)
    _grass_blades(rng, grass, spec.get("house"))
    if "house" in spec:
        _house(spec["house"])
    _clouds(rng)
    _sky_and_sun()


LOCATIONS = {"meadow": meadow}


def build(spec):
    LOCATIONS[spec["type"]](spec)
