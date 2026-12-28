"""仕上げ。連番画像に字幕と音を付けてmp4にする。描画とは別なので、ここだけのやり直しは速い。"""
import subprocess
import tempfile
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"
FONT_FILE = ASSETS / "fonts" / "MPLUSRounded1c_800ExtraBold.ttf"


def _time(sec):
    cs = round(sec * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def ass_text(scene):
    """字幕をASS形式にする。白い文字に濃いふち、少しふくらんで出てくる。"""
    from PIL import ImageFont

    w, h, style = scene["output"]["width"], scene["output"]["height"], scene["subtitle_style"]
    size = round(w * style["size"])
    # 太さまで含めた名前で指定しないと、別のフォントに置き換えられる
    family = " ".join(ImageFont.truetype(str(FONT_FILE), 10).getname())
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 0", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
        "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Main,{family},{size},&H00FFFFFF,&H00FFFFFF,&H00403028,&H00000000,0,0,0,0,100,100,2,0,1,{size * 0.09:.1f},0,5,60,60,0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    x, y = w // 2, round(h * style["y"])
    for cut in scene["cuts"]:
        for s in cut["subtitles"]:
            text = s["text"].replace("\n", "\\N")
            effect = rf"{{\pos({x},{y})\fad(60,120)\fscx70\fscy70\t(0,110,\fscx108\fscy108)\t(110,190,\fscx100\fscy100)}}"
            lines.append(f"Dialogue: 0,{_time(cut['start'] + s['start'])},{_time(cut['start'] + s['end'])},Main,,0,0,0,,{effect}{text}")
    return "\n".join(lines) + "\n"


def encode(frames, fps, scene, target):
    seconds = scene["total_frames"] / scene["output"]["fps"]
    args = ["-framerate", fps, "-pattern_type", "glob", "-i", Path(frames).resolve() / "[0-9]*.png"]
    video = "scale=trunc(iw/2)*2:trunc(ih/2)*2:out_color_matrix=bt709:out_range=tv,format=yuv420p"
    with tempfile.TemporaryDirectory() as tmp:
        if any(cut["subtitles"] for cut in scene["cuts"]):
            Path(tmp, "sub.ass").write_text(ass_text(scene), encoding="utf-8")
            Path(tmp, "fonts").mkdir()
            Path(tmp, "fonts", FONT_FILE.name).symlink_to(FONT_FILE)
            # 色変換の前のRGBのうちに焼き込む。パスの記号で困らないよう作業フォルダからの相対で渡す
            video = "ass=sub.ass:fontsdir=fonts," + video
        bgm = scene.get("bgm")
        if bgm:
            args += ["-ss", bgm["skip"], "-i", bgm["file"], "-af",
                     f"volume={bgm['volume']},afade=t=in:d=0.05,afade=t=out:st={max(0, seconds - bgm['fade_out'])}:d={bgm['fade_out']},apad",
                     "-c:a", "aac", "-b:a", "192k", "-ar", 48000]
        args += ["-vf", video, "-c:v", "libx264", "-crf", 17, "-preset", "slow", "-colorspace", "bt709", "-color_primaries", "bt709",
                 "-color_trc", "bt709", "-t", seconds, "-movflags", "+faststart", Path(target).resolve()]
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], check=True, cwd=tmp)
