#!/usr/bin/env python3
"""scene.json から縦型ショート動画を作る。

  python make_video.py stills          各カットの静止画を低解像度で書き出す(確認用)
  python make_video.py draft           低解像度・コマ数1/3で全体の流れを見る下書き動画
  python make_video.py video           本描画(字幕と音つき)してmp4にする(途中で止めても、もう一度実行すると続きから描く)
  python make_video.py blend           Blenderで開ける .blend を書き出す
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from shortmaker.config import SceneError, load

HERE = Path(__file__).resolve().parent
# GPUなしの描画(Mesa)は1枚ごとにメモリの区画が約300残り、OSの上限(65530)に達すると落ちる。
# その前にBlenderのプロセスを作り直す
BATCH = 150
DRAFT_STEP = 3


def fingerprint(scene):
    """絵に関わる場面・画像・コードのどれかが変わったら、描いたフレームを使い回さないための印。
    音と字幕は仕上げで付けるので含めない(変えても描き直さない)。"""
    picture = {k: v for k, v in scene.items() if k not in ("bgm", "subtitle_style")}
    picture["cuts"] = [{k: v for k, v in cut.items() if k != "subtitles"} for cut in scene["cuts"]]
    h = hashlib.sha256(json.dumps(picture, sort_keys=True).encode())
    faces = [Path(f) for c in scene["characters"].values() for f in c["faces"].values()]
    code = [p for p in sorted((HERE / "shortmaker").glob("*.py")) if p.name not in ("config.py", "finish.py")]
    for p in [*faces, *code]:
        h.update(p.read_bytes())
    return h.hexdigest()


def render_video(args, scene, out, draft):
    from shortmaker.finish import encode

    folder, total = out / ("draft_frames" if draft else "frames"), scene["total_frames"]
    step = DRAFT_STEP if draft else 1
    wanted = range(0, total, step)
    key, mark = fingerprint(scene), folder / "key.txt"
    if folder.exists() and not (mark.exists() and mark.read_text() == key):
        shutil.rmtree(folder)
    folder.mkdir(parents=True, exist_ok=True)
    mark.write_text(key)
    todo = [f for f in wanted if not (folder / f"{f:05d}.png").exists()]
    print(f"{len(wanted)}枚のうち{len(todo)}枚を描画します", flush=True)
    # カットの最初は必ず全画面を描くので、カットの境目で区切ると無駄が少ない
    parts = []
    for cut in scene["cuts"]:
        end = cut["frame_start"] + cut["frames"]
        mine = [f for f in todo if cut["frame_start"] <= f < end]
        parts += [mine[i:i + BATCH] for i in range(0, len(mine), BATCH)]
    done = 0
    for part in parts:
        code = subprocess.run([sys.executable, __file__, "_frames", "--scene", str(args.scene), "--out", str(args.out),
                               "--frames", ",".join(map(str, part)), *(["--draft"] if draft else [])]).returncode
        if code:
            sys.exit(f"描画が途中で止まりました(終了コード {code})。もう一度実行すると続きから描きます")
        done += len(part)
        print(f"合計 {done}/{len(todo)}枚", flush=True)
    target = out / f"{scene['name']}{'_draft' if draft else ''}.mp4"
    encode(folder, f'{scene["output"]["fps"]}/{step}', scene, target)
    print(f"完成: {target}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["stills", "draft", "video", "blend", "_frames"], metavar="stills|draft|video|blend")
    ap.add_argument("--scene", type=Path, default=HERE / "scene.json")
    ap.add_argument("--out", type=Path, default=HERE / "out")
    ap.add_argument("--frames", help=argparse.SUPPRESS)
    ap.add_argument("--draft", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    args.scene, args.out = args.scene.resolve(), args.out.resolve()
    try:
        scene = load(args.scene)
    except SceneError as e:
        sys.exit(f"scene.jsonの間違い: {e}")
    out = args.out / scene["name"]
    out.mkdir(parents=True, exist_ok=True)

    if args.command in ("draft", "video"):
        return render_video(args, scene, out, args.command == "draft")
    from shortmaker.render import Stage, contact_sheet, still_frames
    if args.command == "_frames":
        numbers = [int(f) for f in args.frames.split(",")]
        Stage(scene, set(numbers)).frames(out / ("draft_frames" if args.draft else "frames"), numbers, args.draft)
        return
    if args.command == "stills":
        stage = Stage(scene, {f for cut in scene["cuts"] for f in still_frames(cut)})
        sheet = out / "stills.png"
        contact_sheet(stage.stills(out / "stills"), sheet)
        print(f"確認用: {sheet}")
    else:
        Stage(scene).save_blend(out / f"{scene['name']}.blend")


if __name__ == "__main__":
    main()
