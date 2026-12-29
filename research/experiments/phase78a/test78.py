"""Read-only regression checks on the frozen Phase 77 trace."""
import gzip
import json
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import suite78 as s
import gaming


class Admission(unittest.TestCase):
    def setUp(self):
        with gzip.open(s.HERE.parents[2]/"results/phase77_20261228T164544.095066Z/raw.json.gz") as f:
            self.data = json.load(f)

    def test_historical_mode_signature(self):
        report = s.control.analyze(self.data)
        blocks = [b for c in self.data["rounds"] for b in c["blocks"]]
        positive = missing = 0
        for row,b in zip(report["blocks"],blocks,strict=True):
            if b["mode"]!="ring":
                continue
            s.audit(row,b,self.data["qpc_hz"])
            m = row["metrics"]
            self.assertFalse(row["eligible"])  # no new visibility fields
            self.assertEqual(m["unmatched"],0)
            positive += m["preview_modes"]["8"]["positive"]
            missing += m["preview_modes"]["3"]["other"]
            self.assertGreater(m["gpu_ms_per_positive"],0)
        self.assertEqual((positive,missing),(428,79))

    def test_visibility_and_partial_observer(self):
        # Stand-in visibility for a software-only negative control.
        b = self.data["rounds"][0]["blocks"][-1]
        b.update(pair=0,treatment="sharp",visibility=[dict(source_visible=True,source_wh=(1280,720),
             preview_caller_wh=[1536,864],preview_wh=(1920,1080))]*4)
        self.data["rounds"] = [dict(round=0,blocks=[b])]
        row = s.analyze(self.data)["blocks"][0]
        self.assertTrue(row["eligible"])
        b["visibility"].pop()
        self.assertFalse(s.analyze(self.data)["blocks"][0]["eligible"])
        b["visibility"].append(b["visibility"][0])
        b["events"][1] = []
        row = s.analyze(self.data)["blocks"][0]
        self.assertFalse(row["eligible"])
        self.assertIsNone(row["metrics"]["gpu_ms_per_positive"])
        self.assertGreater(row["metrics"]["unmatched"],0)

    def test_one_variable(self):
        with patch.object(s.control,"trial") as run:
            for arm,policy in s.POLICIES.items():
                b={"mode":"1:"+arm}
                s.trial("paced",None,b,None)
                self.assertEqual((b["mode"],b["phase_ms"]),("paced_ring",7))
                self.assertEqual(run.call_args.kwargs["ring_policy"],policy)
        groups=s.schedule("pairs")
        self.assertTrue(all(len(g)==1 for g in groups))
        self.assertEqual([g[0][0].split(":")[1] for g in groups],["sharp","sync","sync","sharp"]*3)

    def test_no_gameplay_promotion(self):
        self.assertEqual(gaming.POLICY,{"sharp":88,"pass":89})
        with self.assertRaises(ValueError):
            gaming.launch.configuration((1280,720),(1920,1080),"S","play",90,2)

    def test_replay_confirmation_cohorts(self):
        with gzip.open(s.HERE.parents[2]/"results/phase78a_20261228T174147.183898Z/raw.json.gz") as f:
            result=s.analyze(json.load(f))
        self.assertTrue(result["complete"])
        self.assertEqual(len(result["paired"]),6)
        self.assertEqual([p["pair"] for p in s.focused_pairs(result)],[0,1,2,3,5])
        for arm, expected in (("sharp",(783,762,632)),("sync",(782,738,710))):
            group=[r["metrics"] for r in result["blocks"] if r["arm"]==arm and r["eligible"]]
            self.assertTrue(all(m["source_complete"] and not m["unmatched"] for m in group))
            self.assertEqual((sum(m["source"] for m in group),sum(m["endpoint_matches"] for m in group),
                              sum(m["endpoint"]["n"] for m in group)),expected)

    def test_diagnostics_never_score_a_frozen_frame(self):
        with gzip.open(s.HERE.parents[2]/"results/phase78a_20261228T174902.354726Z/raw.json.gz") as f:
            data=json.load(f)
        result=s.analyze(data)
        self.assertEqual(len(result["blocks"]),6)
        for r in result["blocks"]:
            self.assertTrue(r["eligible"])
            self.assertNotIn("endpoint",r["metrics"])
        block=data["rounds"][1]["blocks"][0]
        for row in block["rows"]:
            if row[8]==1:
                row[8]=5
        with self.assertRaisesRegex(ValueError,"Present count"):
            s.analyze(data)


class Startup(unittest.TestCase):
    row=(7,8,"private",(1280,720))

    def test_stale_visual_studio_cache(self):
        with TemporaryDirectory() as name:
            folder=Path(name)
            self.assertEqual(gaming.nb.build_tree(folder),(folder,[]))
            line=f"CMAKE_GENERATOR_INSTANCE:INTERNAL={folder}/VS"
            cache=folder/"CMakeCache.txt"
            cache.write_text(line,encoding="utf-8")
            tree,args=gaming.nb.build_tree(folder)
            self.assertNotEqual(tree,folder)
            self.assertIn(str(folder/"Release"),args[0])
            self.assertEqual(cache.read_text(encoding="utf-8"),line)
            ms=folder/"VS/MSBuild/Current/Bin/MSBuild.exe"
            ms.parent.mkdir(parents=True)
            ms.touch()
            self.assertEqual(gaming.nb.build_tree(folder),(folder,[]))

    def test_manual_focus_and_hotkey_release(self):
        with patch.object(gaming,"user") as user, patch.object(gaming,"validate"), \
             patch.object(gaming.time,"sleep") as delay:
            user.GetForegroundWindow.side_effect=[1,1,7]
            user.PeekMessageW.return_value=0
            user.SetForegroundWindow.return_value=0
            guard=Mock()
            with ExitStack() as stack:
                gaming.focus_source(self.row,guard,stack)
            user.SetForegroundWindow.assert_called_once()
            user.UnregisterHotKey.assert_called_once_with(None,77)
            guard.read.assert_called_once()
            delay.assert_called_once()

    def test_focus_rejection_or_cancellation_never_opens_preview(self):
        with patch.object(gaming,"user") as user, patch.object(gaming,"validate"), \
             patch.object(gaming,"Guard"), patch.object(gaming,"passive_gate"), \
             patch.object(gaming.nb,"client_size",return_value=(1920,1080)), \
             patch.object(gaming.launch,"session") as session:
            user.GetForegroundWindow.return_value=3
            user.PeekMessageW.return_value=1
            with self.assertRaises(KeyboardInterrupt):
                gaming.run(self.row,"pass",dll=Mock())
            user.PeekMessageW.return_value=0
            with ExitStack() as stack,self.assertRaisesRegex(RuntimeError,"Alt\\+Tab"):
                gaming.focus_source(self.row,Mock(),stack,timeout=0)
            self.assertEqual(user.UnregisterHotKey.call_count,2)
            session.assert_not_called()

    def test_existing_focus_does_not_steal_it_back(self):
        with patch.object(gaming,"user") as user,ExitStack() as stack:
            user.GetForegroundWindow.return_value=7
            gaming.focus_source(self.row,Mock(),stack)
            user.SetForegroundWindow.assert_not_called()
            user.RegisterHotKey.assert_not_called()

    def test_lifecycle_evidence_is_required(self):
        import launcher78 as test
        with patch.object(test,"user") as user, patch.object(test,"owner",return_value=(8,3)), \
             patch.object(test.time,"monotonic",return_value=1.1), \
             patch.object(gaming.nb,"client_size",return_value=(1024,576)):
            for key in test.ACTIONS:
                block=dict(focus_preserved=True,visible_output=(1920,1080),sent=1.)
                user.GetForegroundWindow.return_value=8 if key=="focus" else 7
                user.IsWindow.return_value=key!="close"
                user.IsIconic.return_value=key=="minimize"
                test.verify(block,7,key)
                self.assertTrue(block["transition_verified"])
            with self.assertRaisesRegex(RuntimeError,"transition"):
                test.verify(dict(focus_preserved=True,visible_output=(1920,1080),sent=1.),7,"minimize")

    def test_shader_evidence(self):
        p=s.HERE.parents[2]/"results/phase78a_scaler_20261229T065441.786348Z/scalers.json"
        data=json.loads(p.read_bytes())
        self.assertTrue(data["complete"])
        self.assertEqual([b["width"] for b in data["cases"]],[1280,1600])
        for case in data["cases"]:
            self.assertTrue(case["flat_color_checked"])
            self.assertEqual(sum(x["first"] for x in case["pairs"]),24)
            self.assertEqual(len(case["pairs"]),48)
            self.assertTrue(all(len(x["ms"])==2 and min(x["ms"])>0 for x in case["pairs"]))
            for mode in data["filters"]:
                frames=[r for r in case["quality"] if r["mode"]==mode]
                self.assertEqual(len({(r["scene"],r["frame"]) for r in frames}),12)
                self.assertEqual(len({r["sha256"] for r in frames}),12)
