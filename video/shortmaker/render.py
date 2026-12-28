"""場面の組み立て、EEVEEの設定、静止画と連番画像の描画、mp4への結合。"""
import subprocess
import tempfile
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from PIL import Image

from . import location
from .camera import CutCamera, zoom_box
from .character import BlockPerson
from .motion import Timeline


def still_frames(cut):
    """確認用に描くフレーム(最初・中央・最後)。"""
    first, n = cut["frame_start"], cut["frames"]
    return first, first + n // 2, first + n - 1


class Stage:
    """scene.json 1本分をBlender上に組み立てたもの。onlyを渡すとそのフレームだけ動きを焼き込む。

    描画を速くする工夫(GPUなしでは画素数に比例して遅くなるため、描く画素を減らす):
    - EEVEEは1サンプルにし、縦横ss倍で描いて縮小する。samples=4 なら ss=2
    - カメラが止まっているカットは、前のコマから変わった範囲(動いた人物と影)だけ描いて貼る
    """

    def __init__(self, scene, only=None):
        self.scene = scene
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.bs = bpy.context.scene
        location.build(scene["location"])
        self.people = {n: BlockPerson(n, c) for n, c in scene["characters"].items()}
        timelines = {n: Timeline(scene, n) for n in self.people}
        self.states, self.cameras = {}, []
        for cut in scene["cuts"]:
            cam = CutCamera(cut)
            self.cameras.append((cut, cam))
            for i in range(cut["frames"]):
                frame = cut["frame_start"] + i
                if only is not None and frame not in only:
                    continue
                states = {n: tl.at(frame / scene["output"]["fps"]) for n, tl in timelines.items()}
                for n, person in self.people.items():
                    person.apply(states[n], frame)
                cam.apply(i / max(cut["frames"] - 1, 1), states, frame)
                self.states[frame] = states
            # .blendを開いて再生したときもカットが切り替わるように
            self.bs.timeline_markers.new(cut["id"], frame=cut["frame_start"]).camera = cam.obj
        self._forget()

    def _forget(self):
        self.last = None  # 直前に描いた (カット, 各人の状態, 各人の画面上の範囲, 絵)

    def _setup(self, scale, samples):
        r, out = self.bs.render, self.scene["output"]
        self.size = round(out["width"] * scale), round(out["height"] * scale)
        self.ss = max(1, round(samples**0.5))
        r.engine = "BLENDER_EEVEE"
        r.resolution_x, r.resolution_y = (v * self.ss for v in self.size)
        r.resolution_percentage = 100
        r.fps = out["fps"]
        r.image_settings.file_format = "PNG"
        r.image_settings.color_mode = "RGB"
        r.image_settings.compression = 0
        self.bs.eevee.taa_render_samples = 1
        self.bs.view_settings.view_transform = "Standard"  # 指定した色に近い発色
        self.bs.frame_start, self.bs.frame_end = 0, self.scene["total_frames"] - 1
        self._forget()

    def _screen_box(self, person, cam):
        """人物と、地面に落ちる影が入る画面上の範囲(画素)。画面外ならNone。"""
        sun = bpy.data.objects["sun"].matrix_world.to_3x3() @ Vector((0, 0, -1))
        graph, points = bpy.context.evaluated_depsgraph_get(), []
        for part in person.parts.values():
            part = part.evaluated_get(graph)
            for corner in part.bound_box:
                p = part.matrix_world @ Vector(corner)
                points += [p, p - sun * (p.z / sun.z)]
        view = [world_to_camera_view(self.bs, cam.obj, p) for p in points]
        w, h = self.size
        if any(v.z <= 0.05 for v in view):
            return 0, 0, w, h
        pad = 6 + w // 100
        x0, x1 = (min(max(f(v.x for v in view) * w, -1e6), 1e6) for f in (min, max))
        y0, y1 = (min(max((1 - f(v.y for v in view)) * h, -1e6), 1e6) for f in (max, min))
        box = max(0, int(x0) - pad), max(0, int(y0) - pad), min(w, int(x1) + pad), min(h, int(y1) + pad)
        return box if box[0] < box[2] and box[1] < box[3] else None

    def _draw(self, box):
        """画面の box の範囲だけ描く。"""
        r, (w, h) = self.bs.render, self.size
        r.use_border = r.use_crop_to_border = True
        e = 0.01 / self.ss  # 端数の切り捨てで1画素ずれないように
        r.border_min_x, r.border_max_x = (box[0] + e) / w, (box[2] + e) / w
        r.border_min_y, r.border_max_y = (h - box[3] + e) / h, (h - box[1] + e) / h
        with tempfile.TemporaryDirectory() as tmp:
            r.filepath = f"{tmp}/part.png"
            bpy.ops.render.render(write_still=True)
            img = Image.open(r.filepath).convert("RGB")
        want = (box[2] - box[0]) * self.ss, (box[3] - box[1]) * self.ss
        if img.size != want:
            raise RuntimeError(f"部分描画の大きさが合いません: {img.size} != {want}")
        return img.reduce(self.ss) if self.ss > 1 else img

    def image(self, frame):
        """1フレームの完成した絵。続けて呼ぶと、前のコマとの違いだけを描く。"""
        cut, cam = next((c for c in reversed(self.cameras) if c[0]["frame_start"] <= frame))
        self.bs.camera = cam.obj
        self.bs.frame_set(frame)
        states = self.states[frame]
        boxes = {n: self._screen_box(p, cam) for n, p in self.people.items()}
        full = (0, 0, *self.size)
        if cam.still and self.last and self.last[0] is cut:
            _, old_states, old_boxes, picture = self.last
            dirty = [b for n in states if states[n] != old_states[n] for b in (old_boxes[n], boxes[n]) if b]
            if dirty:
                box = tuple(f(b[i] for b in dirty) for i, f in enumerate((min, min, max, max)))
                picture = picture.copy()
                picture.paste(self._draw(box), box[:2])
        else:
            picture = self._draw(full)
        self.last = cut, states, boxes, picture
        view = zoom_box(cut, (frame - cut["frame_start"]) / max(cut["frames"] - 1, 1), *self.size)
        return picture if view == full else picture.resize(self.size, Image.Resampling.BICUBIC, box=view)

    def stills(self, folder):
        """各カットの最初・中央・最後を低解像度で書き出す。"""
        self._setup(self.scene["preview"]["scale"], self.scene["preview"]["samples"])
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.png"):
            old.unlink()
        paths = []
        for cut, _ in self.cameras:
            for label, frame in zip(("1start", "2mid", "3end"), still_frames(cut)):
                paths.append(folder / f"{cut['id']}_{label}.png")
                self.image(frame).save(paths[-1])
        return paths

    def frames(self, folder, numbers, draft=False):
        quality = self.scene["preview"] if draft else {"scale": 1, "samples": self.scene["output"]["samples"]}
        self._setup(quality["scale"], quality["samples"])
        for n, f in enumerate(numbers, 1):
            # 途中で止まっても壊れた画像を残さないよう、書き終えてから名前を付ける
            tmp = folder / f"tmp_{f:05d}.png"
            self.image(f).save(tmp, compress_level=1)
            tmp.replace(folder / f"{f:05d}.png")
            if n % 10 == 0 or n == len(numbers):
                print(f"  {n}/{len(numbers)}枚", flush=True)

    def save_blend(self, path):
        self._setup(1, self.scene["output"]["samples"])
        bpy.ops.wm.save_as_mainfile(filepath=str(path))


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], check=True)


def contact_sheet(paths, target):
    """静止画を1枚に並べる(1行 = 1カット)。"""
    inputs = [x for p in paths for x in ("-i", p)]
    joined = "".join(f"[{i}]" for i in range(len(paths)))
    _ffmpeg(*inputs, "-filter_complex", f"{joined}concat=n={len(paths)}:v=1,tile=3x{len(paths) // 3}:padding=6",
            "-frames:v", 1, target)


def encode(folder: Path, fps, target):
    # 音声と字幕は次の段階でここに足す
    _ffmpeg("-framerate", fps, "-pattern_type", "glob", "-i", folder / "[0-9]*.png",
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2:out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-crf", 17, "-preset", "slow",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", target)
