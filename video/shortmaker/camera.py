"""カメラ。カットごとに1台作り、開始位置から to へなめらかに動かす。"""
import bpy
from mathutils import Vector

from .motion import smooth


def _point(p, states):
    """[x,y,z] か、人物の足元からの {"character", "offset"} を座標にする。"""
    if isinstance(p, dict):
        s = states[p["character"]]
        return Vector((s.x, s.y, 0)) + Vector(p["offset"])
    return Vector(p)


class CutCamera:
    def __init__(self, cut):
        self.spec = cut["camera"]
        self.obj = bpy.data.objects.new(f"cam_{cut['id']}", bpy.data.cameras.new(cut["id"]))
        self.obj.data.sensor_fit = "VERTICAL"  # 縦長なので上下の画角をlensで決める
        self.obj.data.sensor_height = 36
        bpy.context.scene.collection.objects.link(self.obj)

    def apply(self, u, states, frame):
        """u: カット内の進み具合 0..1"""
        a, b, u = self.spec, {**self.spec, **self.spec["to"]}, smooth(u)
        pos = _point(a["position"], states).lerp(_point(b["position"], states), u)
        look = _point(a["look_at"], states).lerp(_point(b["look_at"], states), u)
        self.obj.location = pos
        self.obj.rotation_euler = (look - pos).to_track_quat("-Z", "Y").to_euler()
        self.obj.data.lens = a["lens"] + (b["lens"] - a["lens"]) * u
        self.obj.keyframe_insert("location", frame=frame)
        self.obj.keyframe_insert("rotation_euler", frame=frame)
        self.obj.data.keyframe_insert("lens", frame=frame)
