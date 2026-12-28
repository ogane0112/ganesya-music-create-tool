"""色と顔テクスチャの材質。"""
import bpy


def rgba(hex_color):
    """#RRGGBB(sRGB) → Blenderが使うリニア値。"""
    out = []
    for i in (1, 3, 5):
        c = int(hex_color[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, 1.0)


def new_material(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 0.85
    return m, m.node_tree, bsdf


def plain(name, hex_color):
    m, _, bsdf = new_material(name)
    bsdf.inputs["Base Color"].default_value = rgba(hex_color)
    return m


def face_material(name, skin, faces):
    """肌色の上に表情の透過PNGを重ねる。戻り値の switch[表情名] を1にするとその顔になる。"""
    m, tree, bsdf = new_material(name)
    base = tree.nodes.new("ShaderNodeRGB")
    base.outputs[0].default_value = rgba(skin)
    color, switch = base.outputs[0], {}
    for face, path in faces.items():
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(path)
        tex.extension = "CLIP"
        alpha = tree.nodes.new("ShaderNodeMath")
        alpha.operation = "MULTIPLY"
        tree.links.new(tex.outputs["Alpha"], alpha.inputs[0])
        mix = tree.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        sock = {s.identifier: s for s in mix.inputs}
        tree.links.new(alpha.outputs[0], sock["Factor_Float"])
        tree.links.new(color, sock["A_Color"])
        tree.links.new(tex.outputs["Color"], sock["B_Color"])
        color = next(s for s in mix.outputs if s.identifier == "Result_Color")
        switch[face] = alpha.inputs[1]
    tree.links.new(color, bsdf.inputs["Base Color"])
    return m, switch
