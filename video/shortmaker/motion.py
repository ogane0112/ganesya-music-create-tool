"""動き。scene.json のアクションから「時刻tの状態」を計算する(bpyを使わない)。"""
import math
from dataclasses import dataclass, field

from .character import proportions

# 姿勢(度)。pitchは+で前に傾く。arm_outは腕を外へ開く角度で、_L/_Rはその腕だけに足す分
NEUTRAL = {"head_pitch": 0, "torso_pitch": 0, "arm_pitch": 0, "arm_out": 4, "arm_out_L": 0, "arm_out_R": 0}
POSES = {
    "neutral": NEUTRAL,
    "sad": {**NEUTRAL, "head_pitch": 17, "torso_pitch": 7, "arm_pitch": 5, "arm_out": 1},
    "happy": {**NEUTRAL, "head_pitch": -8, "torso_pitch": -3, "arm_pitch": -12, "arm_out": 28},
    "cheer": {**NEUTRAL, "head_pitch": -10, "torso_pitch": -3, "arm_out": 150},
    "wave": {**NEUTRAL, "head_pitch": -5, "arm_out_L": 135},
    "wave_low": {**NEUTRAL, "head_pitch": -5, "arm_out_L": 100},
    "look_up": {**NEUTRAL, "head_pitch": -24, "torso_pitch": -4},
    "look_down": {**NEUTRAL, "head_pitch": 30, "torso_pitch": 12},
}
WALK_TURN_SEC = 0.25


@dataclass
class State:
    x: float
    y: float
    heading: float  # 度。0=+X、90=+Y、270=手前(-Y)
    height: float
    expression: str
    pose: dict = field(default_factory=dict)
    leg: float = 0.0  # 左脚の振り角(ラジアン、+で前)。右脚は逆
    breath: float = 0.0
    z: float = 0.0  # ジャンプの高さ


def smooth(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def walk_progress(u, brake=0.35):
    """進んだ割合。一定の速さで進み、最後の brake の間に減速して止まる。"""
    u = min(max(u, 0.0), 1.0)
    v = 1 / (1 - brake / 2)
    if u <= 1 - brake:
        return v * u
    return 1 - v * (1 - u) ** 2 / (2 * brake)


def foot_offset(dist, step):
    """体から見た左足の前後位置。体が進んだ分だけ後ろへ動くので接地した足が滑らない。
    distがstepの整数倍のとき0(両足がそろう)。"""
    p = (dist / step + 0.5) % 2
    return step * (0.5 - p) if p < 1 else step * (p - 1.5)


def _angle_lerp(a, b, u):
    return a + ((b - a + 180) % 360 - 180) * u


class Timeline:
    """1人分の動き。at(t) は動画全体での秒を受け取る。"""

    def __init__(self, scene, name):
        self.c = scene["characters"][name]
        self.events = sorted(
            (
                {**a, "t0": cut["start"] + a["start"], "t1": cut["start"] + a.get("end", a["start"]), "cut_start": cut["start"]}
                for cut in scene["cuts"]
                for a in cut["actions"]
                if a["character"] == name
            ),
            key=lambda a: a["t0"],
        )

    def at(self, t):
        c = self.c
        s = State(*c["position"], c["facing_deg"], c["height"], c["expression"], dict(POSES["neutral"]))
        walk = None
        for a in self.events:
            if a["t0"] > t + 1e-6:
                break
            u = 1.0 if a["t1"] <= a["t0"] else min((t - a["t0"]) / (a["t1"] - a["t0"]), 1.0)
            kind = a["type"]
            if kind == "place":
                s.x, s.y = a["to"]
                s.heading = a.get("facing_deg", s.heading)
            elif kind == "walk":
                dx, dy = a["to"][0] - s.x, a["to"][1] - s.y
                total = math.hypot(dx, dy)
                if total < 1e-6:
                    continue
                done = walk_progress(u)
                s.x, s.y = s.x + dx * done, s.y + dy * done
                # カットの頭から歩くときは、もう進む方向を向いている
                turn = 1.0 if a["t0"] <= a["cut_start"] + 1e-6 else smooth((t - a["t0"]) / WALK_TURN_SEC)
                s.heading = _angle_lerp(s.heading, math.degrees(math.atan2(dy, dx)), turn)
                walk = (a, total, done) if u < 1 else None
            elif kind == "turn":
                s.heading = _angle_lerp(s.heading, a["to_deg"], smooth(u))
            elif kind == "height":
                s.height += (a["to"] - s.height) * smooth(u)
            elif kind == "expression":
                s.expression = a["to"]
            elif kind == "jump" and u < 1:
                v = u * a.get("count", 1) % 1
                s.z = 0.22 * s.height * 4 * v * (1 - v)
            elif kind == "pose":
                s.pose = {k: v + (POSES[a["to"]][k] - v) * smooth(u) for k, v in s.pose.items()}
        if walk:
            a, total, done = walk
            leg = proportions(s.height)["leg"][2]
            # 歩数を整数にして、歩き始めと止まる瞬間に両足をそろえる。途中で身長が変わっても歩幅は一定
            want = a.get("step", 0.85 * proportions(c["height"])["leg"][2])
            step = total / max(1, round(total / want))
            s.leg = math.asin(max(-0.9, min(0.9, foot_offset(total * done, step) / leg)))
        s.breath = math.sin(t * 2 * math.pi / 2.4)
        return s
