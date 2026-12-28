"""python -m unittest discover -s tests (video/ で実行。bpyは不要)"""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from shortmaker.character import proportions
from shortmaker.config import SceneError, load, validate
from shortmaker.motion import Timeline, foot_offset


class MotionTest(unittest.TestCase):
    def setUp(self):
        self.scene = load(ROOT / "scene.json")

    def hero(self):
        return Timeline(self.scene, "hero")

    def test_five_seconds(self):
        self.assertEqual(self.scene["total_frames"], 150)

    def test_walks_stops_then_sad(self):
        tl = self.hero()
        stop = tl.at(2.4)
        self.assertAlmostEqual(stop.x, 0)
        self.assertAlmostEqual(stop.y, 0)
        self.assertAlmostEqual(stop.leg, 0)
        self.assertNotEqual(tl.at(1.0).leg, 0)
        self.assertEqual((tl.at(3.5).expression, tl.at(3.6).expression), ("normal", "sad"))
        self.assertAlmostEqual(tl.at(3.0).heading % 360, 270)
        self.assertEqual(tl.at(4.9).pose["head_pitch"], 17)

    def test_planted_foot_does_not_slide(self):
        step = 0.4
        for i in range(1, 100):
            d = i * step / 100 - step / 2  # 左足が接地している1歩ぶん
            self.assertAlmostEqual(d + foot_offset(d, step), 0)
        self.assertAlmostEqual(foot_offset(3 * step, step), 0)

    def test_legs_do_not_jump(self):
        tl = self.hero()
        legs = [tl.at(i / 30).leg for i in range(150)]
        self.assertLess(max(abs(a - b) for a, b in zip(legs, legs[1:])), 0.3)

    def test_height_changes_midway(self):
        self.scene["cuts"][1]["actions"].append(
            {"type": "height", "character": "hero", "start": 0.0, "end": 1.0, "to": 2.0})
        tl = self.hero()
        self.assertEqual(tl.at(3.0).height, 1.45)
        self.assertTrue(1.45 < tl.at(3.5).height < 2.0)
        self.assertAlmostEqual(tl.at(4.0).height, 2.0)

    def test_jump_lands(self):
        self.scene["cuts"][1]["actions"].append({"type": "jump", "character": "hero", "start": 0.0, "end": 1.0, "count": 2})
        tl = self.hero()
        self.assertGreater(tl.at(3.25).z, 0.2)
        self.assertAlmostEqual(tl.at(3.5).z, 0)
        self.assertEqual(tl.at(4.0).z, 0)

    def test_one_minute_scene(self):
        self.assertEqual(load(ROOT / "scene02.json")["total_frames"], 1800)

    def test_parts_add_up_to_height(self):
        for h in (0.8, 1.45, 2.2):
            p = proportions(h)
            self.assertAlmostEqual(p["head"][2] + p["torso"][2] + p["leg"][2], h)


class ConfigTest(unittest.TestCase):
    def test_sound_and_subtitles_do_not_redraw(self):
        from make_video import fingerprint
        scene = load(ROOT / "scene02.json")
        before = fingerprint(scene)
        scene["bgm"]["volume"] = 0.5
        scene["cuts"][0]["subtitles"][0]["text"] = "別の字幕"
        self.assertEqual(fingerprint(scene), before)
        scene["characters"]["hero"]["height"] = 1.0
        self.assertNotEqual(fingerprint(scene), before)

    def test_mistakes_are_reported(self):
        raw = json.loads((ROOT / "scene.json").read_text(encoding="utf-8"))
        for change in (
            lambda s: s["cuts"][1]["actions"][0].update(to="angry"),
            lambda s: s["cuts"][0]["actions"][0].update(end=9),
            lambda s: s["cuts"][0]["actions"][0].update(character="nobody"),
            lambda s: s["characters"]["hero"].update(hight=2),
            lambda s: s["cuts"][0]["camera"].pop("look_at"),
            lambda s: s.update(bgm={"file": "nai.wav"}),
            lambda s: s["cuts"][0].update(subtitles=[{"start": 2, "end": 1, "text": "x"}]),
        ):
            s = copy.deepcopy(raw)
            change(s)
            with self.assertRaises(SceneError):
                validate(s, ROOT)


if __name__ == "__main__":
    unittest.main()
