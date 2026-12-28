#!/usr/bin/env python3
"""scene.json から縦型ショート動画を作る。

  python make_video.py stills          各カットの静止画を低解像度で書き出す(確認用)
  python make_video.py video           本描画してmp4にする(途中で止めても、もう一度実行すると続きから描く)
  python make_video.py blend           Blenderで開ける .blend を書き出す
"""
import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

from shortmaker.config import SceneError, load

HERE = Path(__file__).resolve().parent
# GPUなしの描画(Mesa)は1枚ごとにメモリの区画が残り、約60枚でOSの上限に達して落ちる。
# その前にBlenderのプロセスを作り直す
BATCH = 30


def fingerprint(scene_path, scene):
    """場面・画像・コードのどれかが変わったら、描きかけのフレームを使い回さないための印。"""
    h = hashlib.sha256()
    faces = [Path(f) for c in scene["characters"].values() for f in c["faces"].values()]
    for p in [scene_path, *faces, *sorted((HERE / "shortmaker").glob("*.py"))]:
        h.update(p.read_bytes())
    return h.hexdigest()


def render_video(args, scene, out):
    from shortmaker.render import encode

    folder, total = out / "frames", scene["total_frames"]
    key, mark = fingerprint(args.scene, scene), folder / "key.txt"
    if folder.exists() and not (mark.exists() and mark.read_text() == key):
        shutil.rmtree(folder)
    folder.mkdir(parents=True, exist_ok=True)
    mark.write_text(key)
    todo = [f for f in range(total) if not (folder / f"{f:05d}.png").exists()]
    print(f"{total}枚のうち{len(todo)}枚を描画します", flush=True)
    for i in range(0, len(todo), BATCH):
        part = todo[i:i + BATCH]
        code = subprocess.run([sys.executable, __file__, "_frames", "--scene", str(args.scene), "--out", str(args.out),
                               "--frames", ",".join(map(str, part))]).returncode
        if code:
            sys.exit(f"描画が途中で止まりました(終了コード {code})。もう一度実行すると続きから描きます")
        print(f"合計 {i + len(part)}/{len(todo)}枚", flush=True)
    target = out / f"{scene['name']}.mp4"
    encode(folder, scene["output"]["fps"], target)
    print(f"完成: {target}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["stills", "video", "blend", "_frames"], metavar="stills|video|blend")
    ap.add_argument("--scene", type=Path, default=HERE / "scene.json")
    ap.add_argument("--out", type=Path, default=HERE / "out")
    ap.add_argument("--frames", help=argparse.SUPPRESS)
    args = ap.parse_args()
    args.scene, args.out = args.scene.resolve(), args.out.resolve()
    try:
        scene = load(args.scene)
    except SceneError as e:
        sys.exit(f"scene.jsonの間違い: {e}")
    out = args.out / scene["name"]
    out.mkdir(parents=True, exist_ok=True)

    if args.command == "video":
        return render_video(args, scene, out)
    from shortmaker.render import Stage, contact_sheet
    stage = Stage(scene)
    if args.command == "stills":
        sheet = out / "stills.png"
        contact_sheet(stage.stills(out / "stills"), sheet)
        print(f"確認用: {sheet}")
    elif args.command == "_frames":
        stage.frames(out / "frames", [int(f) for f in args.frames.split(",")])
    else:
        stage.save_blend(out / f"{scene['name']}.blend")


if __name__ == "__main__":
    main()
