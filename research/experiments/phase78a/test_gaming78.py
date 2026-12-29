"""Offline gaming policy, shader packaging and lifecycle tests."""
import ctypes as ct
import hashlib
import unittest
from unittest.mock import Mock, patch

import suite78
import gaming


class Gaming78(unittest.TestCase):
    row=(8,9,"private",(1280,720))

    def test_profile_abi(self):
        policies=set()
        for mode in gaming.SCALERS:
            for index,backend in enumerate(gaming.BACKENDS):
                for smooth in (False,True):
                    policy=gaming.profile(mode,backend,smooth)
                    policies.add(policy)
                    if policy>=256:
                        self.assertEqual((policy-256)//8,index)
                        self.assertEqual(bool(policy&4),smooth)
                        self.assertEqual(policy%4,gaming.SCALERS.index(mode))
                    for size in ((1280,720),(1600,900)):
                        out=gaming.output(size,(2560,1440),mode)
                        self.assertEqual(out,(1920,1080))
                        cfg=gaming.launch.configuration(size,out,"S","play",policy,2)
                        self.assertEqual(cfg[5:],[policy,2,0,0])
        self.assertEqual(len(policies),24)
        for mode,level,policy,depth in (("S","monitor",280,2),("S","async",258,2),
                                      ("A","play",258,2),("S","play",268,1)):
            with self.assertRaises(ValueError):
                gaming.launch.configuration(self.row[3],(1920,1080),mode,level,policy,depth)

    def test_preferences_and_monitor(self):
        self.assertEqual(gaming.preference(""),("HWND",False))
        self.assertEqual(gaming.preference("2D"),("DirectComposition",True))
        self.assertEqual(gaming.preference("1f"),("Flip HWND",False))
        with self.assertRaises(ValueError):
            gaming.preference("0")
        self.assertEqual(gaming.output(self.row[3],(1600,1000),"easu"),(1600,900))
        with self.assertRaises(ValueError):
            gaming.output((1600,900),(1600,900),"rcas")

    def test_play_only_recreates_after_pause(self):
        other=(8,9,"",(1600,900))
        dll=Mock()
        with patch.object(gaming,"run",side_effect=[{"pause":2},{"pause":0}]) as run, \
             patch.object(gaming,"await_source",return_value=other) as wait:
            self.assertEqual(gaming.play(self.row,"easu",dll=dll)["resumes"],1)
            wait.assert_called_once_with(self.row)
            self.assertEqual(run.call_args.args[0],other)
            self.assertTrue(run.call_args.kwargs["resumed"])
            self.assertIs(run.call_args.kwargs["dll"],dll)
        with patch.object(gaming,"run",side_effect=RuntimeError("Device removed")) as failing:
            with self.assertRaisesRegex(RuntimeError,"Device removed"):
                gaming.play(self.row,"sharp",dll=dll)
            failing.assert_called_once()

    def test_pause_cancellation_and_pid_change(self):
        with patch.object(gaming,"user") as user,patch.object(gaming.windows,"get_pid",return_value=0):
            user.PeekMessageW.return_value=0
            self.assertIsNone(gaming.await_source(self.row))
            user.PeekMessageW.return_value=1
            with self.assertRaises(KeyboardInterrupt):
                gaming.await_source(self.row)
            self.assertEqual(user.UnregisterHotKey.call_count,2)
            user.SetForegroundWindow.assert_not_called()

    def test_amd_headers_and_shader_compile(self):
        from scalers import AMD
        for name,sha in AMD.items():
            self.assertEqual(hashlib.sha256((suite78.HERE/name).read_bytes()).hexdigest(),sha)
        self.assertIn("Advanced Micro Devices",(suite78.HERE/"AMD-FSR-LICENSE.txt").read_text())
        for name in (b"easu",b"rcas"):
            binary=ct.c_void_p()
            path=str(suite78.HERE/"easu.hlsl")
            hr=ct.WinDLL("d3dcompiler_47").D3DCompileFromFile(
                path,None,1,name,b"cs_5_1",1<<15,0,ct.byref(binary),None)
            self.assertEqual(hr,0)
            table=ct.cast(binary,ct.POINTER(ct.POINTER(ct.c_void_p))).contents
            ct.WINFUNCTYPE(ct.c_ulong,ct.c_void_p)(table[2])(binary)

    def test_recorded_backend_pairs(self):
        import gzip
        import json
        for name in ("phase78b_20261229T072354.364064Z","phase78b_20261229T072619.631689Z"):
            root=suite78.HERE.parents[2]/"results"/name
            with gzip.open(root/"raw.json.gz") as raw:
                data=json.load(raw)
            self.assertTrue(data["complete"])
            result=suite78.analyze(data)
            self.assertEqual(len(suite78.focused_pairs(result)),2)
            for b in result["blocks"]:
                self.assertTrue(b["eligible"])
                self.assertTrue(b["metrics"]["exact_replay"])
                self.assertEqual(b["metrics"]["unmatched"],0)

    def test_menu_starts_continuous_with_no_observer(self):
        with patch.object(gaming.nb,"listing",return_value=[self.row]), \
             patch.object(gaming,"validate"),patch.object(gaming.nb,"client_size",return_value=(1920,1080)), \
             patch.object(gaming,"play") as play,patch.object(gaming,"Observer") as pm, \
             patch("builtins.input",side_effect=["r","1","4","2D",""]):
            gaming.main()
            play.assert_called_once_with(self.row,"easu",False,backend="DirectComposition",smooth=True)
            pm.assert_not_called()
