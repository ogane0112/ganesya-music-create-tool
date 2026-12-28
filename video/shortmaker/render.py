"""場面の組み立て、EEVEEの設定、静止画と連番画像の描画、mp4への結合。"""
import subprocess
from pathlib import Path

import bpy

from . import location
from .camera import CutCamera
from .character import BlockPerson
from .motion import Timeline


def still_frames(cut):
    """確認用に描くフレーム(最初・中央・最後)。"""
    first, n = cut["frame_start"], cut["frames"]
    return first, first + n // 2, first + n - 1


class Stage:
    """scene.json 1本分をBlender上に組み立てたもの。onlyを渡すとそのフレームだけ動きを焼き込む。"""

    def __init__(self, scene, only=None):
        self.scene = scene
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.bs = bpy.context.scene
        location.build(scene["location"])
        people = {n: (BlockPerson(n, c), Timeline(scene, n)) for n, c in scene["characters"].items()}
        fps = scene["output"]["fps"]
        self.cameras = []
        for cut in scene["cuts"]:
            cam = CutCamera(cut)
            self.cameras.append((cut, cam.obj))
            for i in range(cut["frames"]):
                frame = cut["frame_start"] + i
                if only is not None and frame not in only:
                    continue
                states = {n: tl.at(frame / fps) for n, (_, tl) in people.items()}
                for n, (person, _) in people.items():
                    person.apply(states[n], frame)
                cam.apply(i / max(cut["frames"] - 1, 1), states, frame)
            # .blendを開いて再生したときもカットが切り替わるように
            self.bs.timeline_markers.new(cut["id"], frame=cut["frame_start"]).camera = cam.obj

    def _setup(self, scale, samples):
        r, out = self.bs.render, self.scene["output"]
        r.engine = "BLENDER_EEVEE"
        r.resolution_x, r.resolution_y = round(out["width"] * scale), round(out["height"] * scale)
        r.resolution_percentage = 100
        r.fps = out["fps"]
        r.image_settings.file_format = "PNG"
        r.image_settings.color_mode = "RGB"
        self.bs.eevee.taa_render_samples = samples
        self.bs.view_settings.view_transform = "Standard"  # 指定した色に近い発色
        self.bs.frame_start, self.bs.frame_end = 0, self.scene["total_frames"] - 1

    def _render(self, frame, path):
        self.bs.camera = next(c for cut, c in reversed(self.cameras) if cut["frame_start"] <= frame)
        self.bs.frame_set(frame)
        self.bs.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)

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
                self._render(frame, paths[-1])
        return paths

    def frames(self, folder, numbers, draft=False):
        quality = {**self.scene["preview"], "samples": 1} if draft else {"scale": 1, "samples": self.scene["output"]["samples"]}
        self._setup(quality["scale"], quality["samples"])
        for n, f in enumerate(numbers, 1):
            # 途中で止まっても壊れた画像を残さないよう、書き終えてから名前を付ける
            tmp = folder / f"tmp_{f:05d}.png"
            self._render(f, tmp)
            tmp.replace(folder / f"{f:05d}.png")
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
