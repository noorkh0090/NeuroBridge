"""Offline model, monitor and presentation contract checks."""
import gzip
import json
import unittest
from unittest.mock import Mock, patch

import gaming
from contribution79 import summarize


class Integration(unittest.TestCase):
    size=(1280,720)
    target=(1920,1080)

    def test_static_fp16_assets_and_fallback(self):
        for mode in "ACDH":
            with self.subTest(mode=mode):
                graph=gaming.launch.graph(mode)
                plane=[360,640] if mode=="H" else [90,160]
                self.assertEqual(list(graph.input().shape),[1,4,*plane])
                self.assertEqual(list(graph.output().shape),[1,9 if mode=="H" else 4,*plane])
                for port in [graph.input(),graph.output()]:
                    self.assertEqual(port.element_type,gaming.launch.ov.Type.f16)
                for smooth in [False,True]:
                    policy=gaming.profile(mode,"HWND",smooth)
                    self.assertEqual(policy,260 if smooth else 256)
                    cfg=gaming.launch.configuration(self.size,self.target,mode,"play",policy,2)
                    self.assertEqual(cfg[6:],[2,1,int(mode=="H")])
                with self.assertRaises(ValueError):
                    gaming.profile(mode,"DirectComposition",False)
                with self.assertRaises(ValueError):
                    gaming.output((1600,900),self.target,mode)

    def test_menu_eligibility(self):
        with patch.object(gaming.launch.ov,"Core") as core:
            self.assertEqual(gaming.available(self.target,self.target),{})
            core.assert_not_called()
            core.return_value.available_devices=["CPU","GPU"]
            self.assertEqual(gaming.available(self.size,self.target),{})
            core.return_value.available_devices=["GPU","NPU.0"]
            self.assertEqual(gaming.available(self.size,self.target),gaming.NEURAL)

    def test_ordinary_neural_session(self):
        row=(1,2,"",self.size)
        with patch.object(gaming,"validate"), patch.object(gaming,"focus_source"), \
             patch.object(gaming,"Guard",side_effect=AssertionError("no telemetry")), \
             patch.object(gaming.nb,"client_size",return_value=self.target), \
             patch.object(gaming.launch,"session") as session:
            for mode in "ACDH":
                gaming.run(row,mode,dll=Mock(),recover=True,smooth=True)
                self.assertEqual(session.call_args.args[5:9],(mode,"play",260,2))
                self.assertTrue(session.call_args.kwargs["interactive"])
                self.assertFalse(session.call_args.kwargs["fixture"])
            with self.assertRaises(ValueError):
                gaming.run(row,"A",fixture=Mock(),dll=Mock())

    def trace(self):
        return dict(mode="C",start_ms=0,requested_s=1,qpc_hz=1000,
            attempts=[[1,1,2,3,4,5,6,7,1,1,1],[2,7,8,9,16,10,11,12,1,0,1],
                      [3,15,16,17,18,19,20,21,0,1,1]],
            preview_events=[[11,6,0,0,1,3,1],[11,11,0,0,1,3,1]])

    def test_recompute_owned_measurements(self):
        # Require only the published evidence. Do not depend on private sessions.
        for directory in ("phase79a_20261230T055952.373749Z","phase79a_20261230T060614.540629Z"):
            with gzip.open(gaming.runtime.ROOT/"results"/directory/"raw.json.gz","rt") as f:
                raw=json.load(f)
            for group in raw["rounds"]:
                for b in group["blocks"]:
                    if b.get("summary"):
                        self.assertEqual(summarize(b),b["summary"])
                        self.assertTrue(b["preview_released"] and b["child_exited"])
                        if b["summary"]["neural_submitted"]:
                            self.assertEqual(b["execution_device"],"NPU")
                            if not b["action"].startswith("legacy-"):
                                self.assertEqual(b["replay"],"neural")

    def test_fallback_not_counted_and_missing_etw_is_unknown(self):
        trial=self.trace()
        summary=summarize(trial)
        self.assertEqual(summary["neural_fraction"],.5)
        self.assertEqual(summary["unused_requests"],2)
        self.assertEqual(summary["deadline_misses"],1)
        trial["preview_events"]=[]
        self.assertIsNone(summarize(trial)["positive"])

    def test_late_or_out_of_order_never_qualified(self):
        for index,value in ((0,1),(9,1)):
            trial=self.trace()
            trial["attempts"][1][index]=value
            with self.assertRaises(ValueError):
                summarize(trial)
