"""scene.json の読み込みと検査。間違いは「どこが・なぜ」を添えて知らせる。"""
import json
import re
from pathlib import Path


class SceneError(ValueError):
    pass


# アクションごとの 必須キー / 任意キー(type, character, start は共通)
ACTIONS = {
    "walk": ({"end", "to"}, {"step"}),
    "turn": ({"end", "to_deg"}, set()),
    "height": ({"end", "to"}, set()),
    "pose": ({"end", "to"}, set()),
    "jump": ({"end"}, {"count"}),
    "expression": ({"to"}, set()),
    "place": ({"to"}, {"facing_deg"}),
}


def _need(cond, where, msg):
    if not cond:
        raise SceneError(f"{where}: {msg}")


def _keys(obj, where, required=(), optional=()):
    _need(isinstance(obj, dict), where, "{ } の形で書いてください")
    missing = set(required) - set(obj)
    unknown = set(obj) - set(required) - set(optional)
    _need(not missing, where, f"{sorted(missing)} がありません")
    _need(not unknown, where, f"知らない項目 {sorted(unknown)}(使えるもの: {sorted({*required, *optional})})")


def _num(v, where, low=None, high=None):
    _need(isinstance(v, (int, float)) and not isinstance(v, bool), where, "数値で書いてください")
    _need(low is None or v >= low, where, f"{low} 以上にしてください")
    _need(high is None or v <= high, where, f"{high} 以下にしてください")


def _vec(v, n, where):
    _need(isinstance(v, list) and len(v) == n, where, f"数値 {n} 個の [ ] で書いてください")
    for x in v:
        _num(x, where)


def _color(v, where):
    _need(isinstance(v, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", v), where, '"#RRGGBB" で書いてください')


def _point(v, characters, where):
    if isinstance(v, dict):
        _keys(v, where, {"character", "offset"})
        _need(v["character"] in characters, where, f"人物 {v['character']!r} がいません")
        _vec(v["offset"], 3, where + ".offset")
    else:
        _vec(v, 3, where)


def _action(a, cut, characters, poses, where):
    _need(isinstance(a, dict) and a.get("type") in ACTIONS, where, f"type は {sorted(ACTIONS)} のどれかです")
    required, optional = ACTIONS[a["type"]]
    _keys(a, where, {"type", "character", "start", *required}, optional)
    _need(a["character"] in characters, where, f"人物 {a['character']!r} がいません")
    _num(a["start"], where + ".start", 0, cut["duration"])
    if "end" in a:
        _num(a["end"], where + ".end", None, cut["duration"])
        _need(a["end"] > a["start"], where, "end は start より後にしてください")
    if a["type"] in ("walk", "place"):
        _vec(a["to"], 2, where + ".to")
    if "step" in a:
        _num(a["step"], where + ".step", 0.05)
    if "count" in a:
        _need(type(a["count"]) is int and a["count"] > 0, where + ".count", "1以上の整数にしてください")
    for key in ("to_deg", "facing_deg"):
        if key in a:
            _num(a[key], f"{where}.{key}")
    if a["type"] == "height":
        _num(a["to"], where + ".to", 0.5, 4)
    if a["type"] == "pose":
        _need(a["to"] in poses, where, f"pose は {sorted(poses)} のどれかです")
    if a["type"] == "expression":
        faces = characters[a["character"]]["faces"]
        _need(a["to"] in faces, where, f"表情 {a['to']!r} が faces にありません({sorted(faces)})")


def validate(s, base):
    from .motion import POSES

    _keys(s, "scene", {"name", "output", "location", "characters", "cuts"}, {"preview", "bgm", "subtitle_style"})
    _need(isinstance(s["name"], str) and re.fullmatch(r"[\w-]+", s["name"]), "name", "文字・数字・_・- だけで書いてください")
    _keys(s["output"], "output", {"width", "height", "fps"}, {"samples"})
    for k in ("width", "height", "fps"):
        _need(type(s["output"][k]) is int and s["output"][k] > 0, f"output.{k}", "1以上の整数にしてください")
    for k in ("width", "height"):
        _need(s["output"][k] % 2 == 0, f"output.{k}", "mp4にするため偶数にしてください")
    s["output"].setdefault("samples", 16)
    p = s.setdefault("preview", {})
    _keys(p, "preview", (), {"scale", "samples"})
    _num(p.setdefault("scale", 0.25), "preview.scale", 0.05, 1)
    for where, v in (("output.samples", s["output"]["samples"]), ("preview.samples", p.setdefault("samples", 4))):
        _need(type(v) is int and v > 0, where, "1以上の整数にしてください")

    if "bgm" in s:
        b = s["bgm"]
        _keys(b, "bgm", {"file"}, {"skip", "volume", "fade_out"})
        _need(isinstance(b["file"], str) and (base / b["file"]).is_file(), "bgm.file", f"音声 {b['file']!r} が見つかりません")
        _num(b.setdefault("skip", 0), "bgm.skip", 0)
        _num(b.setdefault("volume", 1), "bgm.volume", 0, 2)
        _num(b.setdefault("fade_out", 1), "bgm.fade_out", 0.01)
    st = s.setdefault("subtitle_style", {})
    _keys(st, "subtitle_style", (), {"size", "y"})
    _num(st.setdefault("size", 0.125), "subtitle_style.size", 0.02, 0.3)
    _num(st.setdefault("y", 0.77), "subtitle_style.y", 0, 1)

    loc = s["location"]
    _keys(loc, "location", {"type"}, {"seed", "house"})
    _need(loc["type"] == "meadow", "location.type", '今使えるのは "meadow" です')
    _need(type(loc.setdefault("seed", 0)) is int and loc["seed"] >= 0, "location.seed", "0以上の整数にしてください")
    if "house" in loc:
        _keys(loc["house"], "location.house", {"position"}, {"rotation_deg", "wall", "roof"})
        _vec(loc["house"]["position"], 2, "location.house.position")
        _num(loc["house"].setdefault("rotation_deg", 0), "location.house.rotation_deg")
        _color(loc["house"].setdefault("wall", "#F3E3C3"), "location.house.wall")
        _color(loc["house"].setdefault("roof", "#B5523B"), "location.house.roof")

    chars = s["characters"]
    _need(isinstance(chars, dict) and chars, "characters", "1人以上必要です")
    for name, c in chars.items():
        w = f"characters.{name}"
        _keys(c, w, {"height", "position", "facing_deg", "expression", "colors", "faces"})
        _num(c["height"], w + ".height", 0.5, 4)
        _vec(c["position"], 2, w + ".position")
        _num(c["facing_deg"], w + ".facing_deg")
        _keys(c["colors"], w + ".colors", {"skin", "hair", "scarf", "top", "bottom", "shoes"})
        for k, v in c["colors"].items():
            _color(v, f"{w}.colors.{k}")
        _need(isinstance(c["faces"], dict) and c["faces"], w + ".faces", "1つ以上必要です")
        for k, v in c["faces"].items():
            _need(isinstance(v, str) and (base / v).is_file(), f"{w}.faces.{k}", f"画像 {v!r} が見つかりません")
        _need(c["expression"] in c["faces"], w + ".expression", "faces にある名前にしてください")

    _need(isinstance(s["cuts"], list) and s["cuts"], "cuts", "1つ以上必要です")
    ids = set()
    for i, cut in enumerate(s["cuts"]):
        w = f"cuts[{i}]"
        _keys(cut, w, {"id", "duration", "camera"}, {"actions", "subtitles"})
        _need(isinstance(cut["id"], str) and re.fullmatch(r"[\w-]+", cut["id"]), w + ".id", "文字・数字・_・- だけで書いてください")
        _need(cut["id"] not in ids, w + ".id", "ほかのカットと同じidです")
        ids.add(cut["id"])
        _num(cut["duration"], w + ".duration", 1 / s["output"]["fps"])
        cam = cut["camera"]
        _keys(cam, w + ".camera", {"position", "look_at"}, {"lens", "to", "zoom"})
        cam.setdefault("lens", 50)
        cam.setdefault("to", {})
        _keys(cam["to"], w + ".camera.to", (), {"position", "look_at", "lens"})
        z = cam.setdefault("zoom", {})
        _keys(z, w + ".camera.zoom", (), {"from", "to", "center"})
        for k in ("from", "to"):
            _num(z.setdefault(k, 1), f"{w}.camera.zoom.{k}", 1, 3)
        _vec(z.setdefault("center", [0.5, 0.5]), 2, w + ".camera.zoom.center")
        for v in z["center"]:
            _num(v, w + ".camera.zoom.center", 0, 1)
        for ww, cc in ((w + ".camera", cam), (w + ".camera.to", cam["to"])):
            for k in ("position", "look_at"):
                if k in cc:
                    _point(cc[k], chars, f"{ww}.{k}")
            if "lens" in cc:
                _num(cc["lens"], ww + ".lens", 5, 500)
        _need(isinstance(cut.setdefault("actions", []), list), w + ".actions", "[ ] の形で書いてください")
        _need(isinstance(cut.setdefault("subtitles", []), list), w + ".subtitles", "[ ] の形で書いてください")
        for j, t in enumerate(cut["subtitles"]):
            ww = f"{w}.subtitles[{j}]"
            _keys(t, ww, {"start", "end", "text"})
            _num(t["start"], ww + ".start", 0, cut["duration"])
            _num(t["end"], ww + ".end", None, cut["duration"])
            _need(t["end"] > t["start"], ww, "end は start より後にしてください")
            _need(isinstance(t["text"], str) and t["text"] and not set(t["text"]) & set("{}\\"), ww + ".text", "文字を書いてください({ } \\ は使えません)")
        for j, a in enumerate(cut["actions"]):
            _action(a, cut, chars, POSES, f"{w}.actions[{j}]")


def load(path):
    """検査済みの場面を返す。各カットに frame_start / frames(開始フレームと枚数)を足す。"""
    path = Path(path).resolve()
    try:
        s = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SceneError(f"{path} がありません") from None
    except json.JSONDecodeError as e:
        raise SceneError(f"{path.name} の {e.lineno} 行目 {e.colno} 文字目: JSONの書き方が違います({e.msg})") from None
    validate(s, path.parent)
    fps, t = s["output"]["fps"], 0.0
    for cut in s["cuts"]:
        cut["frame_start"] = round(t * fps)
        t += cut["duration"]
        cut["frames"] = round(t * fps) - cut["frame_start"]
        cut["start"] = cut["frame_start"] / fps
    s["total_frames"] = round(t * fps)
    if "bgm" in s:
        s["bgm"]["file"] = str(path.parent / s["bgm"]["file"])
    for c in s["characters"].values():
        c["faces"] = {k: str(path.parent / v) for k, v in c["faces"].items()}
    return s
