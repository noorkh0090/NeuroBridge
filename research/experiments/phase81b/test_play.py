import json
from pathlib import Path
import unittest
from game import config, HERE, PRESETS
from screen import cases,events,np


class Play(unittest.TestCase):
    def test_original_cannot_accidentally_enable_modifiers(self):
        for k in ("queue","vrs"):
            with self.assertRaises(ValueError):
                config("original",**{k:True})
        with self.assertRaises(ValueError):
            config("native","fsr2")

    def test_scales(self):
        for k,h in PRESETS.items():
            self.assertEqual(int(1920*((h+.01)/1080)),h*16//9)
            self.assertEqual(config(k)["height"],h)
        self.assertFalse(config("quality")["vrs"])
        self.assertEqual(config("quality")["scaler"],"linear")
        self.assertEqual(cases()[4]["scaler"],"fsr")
        self.assertTrue(config("optimized")["vrs"])
        self.assertEqual(cases()[0],cases()[-1])

    def test_paths(self):
        files = json.loads((HERE/"source.json").read_bytes())
        for name in ["3d/platformer/project.godot","3d/platformer/game.tscn","3d/platformer/player/player.gd"]:
            self.assertIn(name,files)
        for path,sha in files.items():
            self.assertFalse(Path(path).is_absolute())
            self.assertNotIn("..",Path(path).parts)
            self.assertRegex(sha,r"^[a-f0-9]{40}$")

    def test_event_gaps_and_multiple_chains(self):
        data = dict(clock=[[0,0,0]],events=[[2,1,0,1,3,2,0,0]],qpc_hz=100)
        window = np.array([[0,0],[10000,.01],[20000,.02]])
        self.assertIsNone(events(data,window)["positive_per_s"])
        data["events"].insert(0,[1,0,0,1,3,None,0,1])
        self.assertIn("unavailable",events(data,window))
        data["events"][0][0]=2
        self.assertEqual(events(data,window)["classification"],dict(positive=1,discarded=1))
