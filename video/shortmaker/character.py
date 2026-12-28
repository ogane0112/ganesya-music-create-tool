"""ブロック人形。頭・胴・両腕・両脚の6メッシュで、寸法は身長から決まる。"""
import math

BASE_HEIGHT = 1.45
ROUND = 0.045  # 角の丸み(m)


def proportions(height):
    """身長 → 各パーツの (幅, 奥行, 高さ)。頭は控えめに伸び、背が高いほど頭身が上がる。"""
    k = height / BASE_HEIGHT
    head_h = 0.50 * k**0.45
    body = height - head_h
    girth = k**0.6
    return {
        "head": (0.54 * k**0.45, 0.48 * k**0.45, head_h),
        "torso": (0.42 * girth, 0.27 * girth, body * 0.50),
        "arm": (0.135 * girth, 0.16 * girth, body * 0.49),
        "leg": (0.18 * girth, 0.21 * girth, body * 0.50),
    }


def _rounded_block(name, size, zcuts, paint, materials, pivot_z):
    """角丸の箱。寸法はシェイプキー X/Y/Z で変えるので、伸ばしても角の丸みが崩れない。
    paint(fx, fy, fz, 正面か) が materials の番号を返し、帯状に塗り分ける(f は -1..1)。"""
    import bpy

    seg = 3
    bend = [math.tan(math.pi / 4 * i / seg) for i in range(1, seg + 1)]

    def stations(cuts):  # (芯の位置 -1..1, 丸みの向き)
        return [(-1, -b) for b in reversed(bend)] + [(-1, 0)] + [(c, 0) for c in cuts] + [(1, 0)] + [(1, b) for b in bend]

    axes = [stations([-0.35, 0.25]), stations([]), stations(zcuts)]
    n = [len(a) for a in axes]
    index, core, verts, faces, mats, uvs = {}, [], [], [], [], []

    def vert(ijk):
        if ijk not in index:
            st = [axes[a][ijk[a]] for a in range(3)]
            length = math.sqrt(sum(d * d for _, d in st))
            index[ijk] = len(verts)
            core.append([f for f, _ in st])
            verts.append([f * (size[a] / 2 - ROUND) + ROUND * d / length for a, (f, d) in enumerate(st)])
        return index[ijk]

    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        for end in (0, n[axis] - 1):
            for i in range(n[u] - 1):
                for j in range(n[v] - 1):
                    quad = []
                    for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1)):
                        ijk = [0, 0, 0]
                        ijk[axis], ijk[u], ijk[v] = end, i + di, j + dj
                        quad.append(vert(tuple(ijk)))
                    if end == 0:
                        quad.reverse()
                    faces.append(quad)
                    mid = [sum(core[q][a] for q in quad) / 4 for a in range(3)]
                    flat = all(abs(verts[q][1] + size[1] / 2) < 1e-6 for q in quad)
                    mats.append(paint(*mid, flat))
                    uvs += [((core[q][0] + 1) / 2, (core[q][2] + 1) / 2) for q in quad]

    # 回転の支点(首・肩・股関節)を原点にする。pivot_z: +1=上端 / -1=下端
    shift = pivot_z * size[2] / 2
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x, y, z - shift) for x, y, z in verts], [], faces)
    uv = mesh.uv_layers.new(name="UVMap")
    for loop, co in zip(uv.data, uvs):
        loop.uv = co
    for m in materials:
        mesh.materials.append(m)
    for poly, m in zip(mesh.polygons, mats):
        poly.material_index = m
        poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.shape_key_add(name="Basis")
    for a, key_name in enumerate("XYZ"):
        key = obj.shape_key_add(name=key_name)
        key.slider_min, key.slider_max = -10, 10
        for i, base in enumerate(mesh.shape_keys.key_blocks["Basis"].data):
            co = base.co.copy()
            co[a] += core[i][a] / 2 - (pivot_z / 2 if a == 2 else 0)  # 値1.0 = 1m大きい
            key.data[i].co = co
    obj["base_size"] = size
    return obj


class BlockPerson:
    def __init__(self, name, spec):
        import bpy
        from .materials import face_material, plain

        colors = {k: plain(f"{name}_{k}", v) for k, v in spec["colors"].items()}
        self.face_mat, self.face_switch = face_material(f"{name}_face", spec["colors"]["skin"], spec["faces"])
        p = proportions(spec["height"])

        def head_paint(x, y, z, front):
            # 片側に流した前髪。耳の高さまでが髪、後ろは襟足まで
            fringe = 0.62 if x < -0.35 else 0.42 if x > 0.25 else 0.62
            if z > fringe or (y > 0.5 and z > -0.7) or (abs(x) > 0.99 and z > 0.0 and y > -0.99):
                return 1
            return 2 if front else 0

        def torso_paint(x, y, z, front):
            if z > 0.72 or (front and x > 0.25 and z > 0.1):  # 首巻きと、片側に垂れた端
                return 1
            return 2 if z < -0.82 else 0

        c = colors
        self.root = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(self.root)
        self.parts = {
            "head": _rounded_block(f"{name}_head", p["head"], [-0.7, 0.0, 0.42, 0.62], head_paint, [c["skin"], c["hair"], self.face_mat], -1),
            "torso": _rounded_block(f"{name}_torso", p["torso"], [-0.82, 0.1, 0.72], torso_paint, [c["top"], c["scarf"], c["bottom"]], -1),
        }
        for side in ("L", "R"):
            self.parts[f"arm_{side}"] = _rounded_block(
                f"{name}_arm_{side}", p["arm"], [-0.62], lambda x, y, z, f: int(z < -0.62), [c["top"], c["skin"]], 1)
            self.parts[f"leg_{side}"] = _rounded_block(
                f"{name}_leg_{side}", p["leg"], [-0.5], lambda x, y, z, f: int(z < -0.5), [c["bottom"], c["shoes"]], 1)
        for o in self.parts.values():
            o.parent = self.root

    def apply(self, s, frame):
        """motion.State を1フレーム分のキーとして焼き込む。"""
        p, rad = proportions(s.height), math.radians
        head, torso, arm, leg = p["head"], p["torso"], p["arm"], p["leg"]
        # 傾いた脚の角が地面に潜らない腰の高さ
        hip = leg[2] * math.cos(s.leg) + leg[1] / 2 * abs(math.sin(s.leg))
        lean = rad(s.pose["torso_pitch"]) + abs(s.leg) * 0.06
        up = torso[2] * (1 + 0.006 * s.breath)

        def on_torso(x, z):  # 胴の傾きに乗った位置
            return (x, -math.sin(lean) * z, hip + math.cos(lean) * z)

        # 人形の正面は -Y。右手系で +X が人形の左
        self._key(self.root, frame, (s.x, s.y, s.z), (0, 0, rad(s.heading + 90)))
        self._key(self.parts["torso"], frame, (0, 0, hip), (lean, 0, 0), (*torso[:2], up))
        self._key(self.parts["head"], frame, on_torso(0, up), (rad(s.pose["head_pitch"]), 0, 0), head)
        for side, sx in (("L", 1), ("R", -1)):
            x = sx * (torso[0] + arm[0]) / 2
            swing = -sx * s.leg * 0.85  # 同じ側の脚と逆に振る
            self._key(self.parts[f"arm_{side}"], frame, on_torso(x, up * 0.97),
                      (-swing - rad(s.pose["arm_pitch"]), -sx * rad(s.pose["arm_out"] + s.pose[f"arm_out_{side}"]), 0), arm)
            self._key(self.parts[f"leg_{side}"], frame, (sx * leg[0] * 0.56, 0, hip), (-sx * s.leg, 0, 0), leg)
        for name, socket in self.face_switch.items():
            socket.default_value = float(name == s.expression)
            socket.keyframe_insert("default_value", frame=frame)

    @staticmethod
    def _key(obj, frame, loc, rot, size=None):
        obj.location, obj.rotation_euler = loc, rot
        obj.keyframe_insert("location", frame=frame)
        obj.keyframe_insert("rotation_euler", frame=frame)
        if size:
            for a, k in enumerate("XYZ"):
                key = obj.data.shape_keys.key_blocks[k]
                key.value = size[a] - obj["base_size"][a]
                key.keyframe_insert("value", frame=frame)
