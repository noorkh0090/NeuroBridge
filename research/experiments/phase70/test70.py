import itertools
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import screen
import native_tools
import sample69
import report69


class Screening(unittest.TestCase):
    def test_controls(self):
        for best in range(5):
            names,settings=sample69.controls(best)
            static=[s for i,s in enumerate(settings) if i not in (8,9,10)]
            self.assertEqual(len(set(names)),35)
            self.assertCountEqual(static,itertools.product(range(4),range(2),range(2),range(2)))
            self.assertEqual(settings[8:11],[settings[best]]*3)

    def test_work_accounting(self):
        report69.verify_counts((4,5),1,0,0)
        report69.verify_counts((4,3),1,1,0)
        report69.verify_counts((0,3),1,0,3)
        with self.assertRaises(ValueError):
            report69.verify_counts((4,5),1,0,2)

    def test_decision_order_and_expiry(self):
        header="NPU.0 1"
        ao="d 1000 1 1 1 0 0 1"
        far="d 1000 1 2 1 0 0 2"
        late="r 1000 1 0.2 0.1 0 1 0.2 2 4 0.1 600 300"
        # The slot can retire after both deadlines, but cannot change either decision.
        rows=report69.parse([header,ao,far,late],{1000})[2]
        self.assertEqual(rows[1000][2][2],0)
        for lines in [[far,ao,late],[ao,late,far],[ao,"d 1000 1 2 1 1 2 2",late]]:
            with self.assertRaises(ValueError):
                report69.parse([header]+lines,{1000})

    def test_sdk_and_cache_selection(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            sdk="10.0.26100.0"
            for name in ("MSBuild/Current/Bin/MSBuild.exe","VC/Tools/MSVC/14.50/bin/Hostx64/x64/cl.exe",
                         "MSBuild/Microsoft/VC/v180/Platforms/x64/PlatformToolsets/v145/test.props",
                         f"Include/{sdk}/um/d3d12.h",f"Include/{sdk}/um/Windows.h",f"Include/{sdk}/ucrt/stdio.h",
                         f"Lib/{sdk}/ucrt/x64/ucrt.lib",f"bin/{sdk}/x64/rc.exe",
                         *(f"Lib/{sdk}/um/x64/{x}.lib" for x in ("dxgi","d3dcompiler","d3d12"))):
                (root/name).parent.mkdir(parents=True,exist_ok=True)
                (root/name).touch()
            with patch.object(native_tools,"roots",return_value=(True,[root],[root])), \
                 patch.object(native_tools.subprocess,"run") as run:
                old=root/"old"
                target=native_tools.configure(root,old,root)
                self.assertNotEqual(target,old)
                self.assertIn(f"-DCMAKE_GENERATOR_INSTANCE={root}",run.call_args.args[0])
                self.assertIn("v145",run.call_args.args[0])
                with patch.object(native_tools,"roots",return_value=(False,[root],[])):
                    with self.assertRaises(FileNotFoundError):
                        native_tools.require()

    def test_archived_screen(self):
        data=screen.screen()
        self.assertEqual(data["verified"],720)
        removal=data["bistro"]["arms"]["noOpaque"]
        self.assertFalse(removal["quality_pass"])
        self.assertAlmostEqual(removal["pooled_native_minus_arm_p95_ms"],6.093,places=3)
        self.assertEqual(len(removal["paired_native_minus_arm_p95_ms"]),6)
        self.assertIsNone(data["isolated_shadow_ms"])
        self.assertIsNone(data["new_hybrid_qualification"])
