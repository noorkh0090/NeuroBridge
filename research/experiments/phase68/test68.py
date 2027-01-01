"""No device discovery, inference, graphics execution or window launch."""
from contextlib import contextmanager
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import numpy as np

import suite68
import links
from report68 import historic, summarize, ROUNDTRIP
from sample import MODES


class Tests(unittest.TestCase):
    def test_preflight_is_terminal(self):
        @contextmanager
        def stop(dll,case):
            raise RuntimeError("Emergency")
            yield
        dll=Mock()
        with tempfile.TemporaryDirectory() as temp, patch.object(links,"build",return_value=dll), patch.object(links,"watchdog",stop):
            with self.assertRaisesRegex(RuntimeError,"Emergency"):
                links.measure(Path(temp))
            dll.init55.assert_not_called()
            dll.close55.assert_called_once()
            evidence=json.loads((Path(temp)/"links.json").read_text())
            self.assertFalse(evidence["complete"])
            self.assertEqual(evidence["rows"],[])

    def test_archived_values(self):
        data=historic()
        self.assertAlmostEqual(data["removal_ms"]["noAO"]["mean"],1.586,places=3)
        self.assertAlmostEqual(data["y360"]["shared"]["chain"],.984705)
        self.assertGreater(data["renderer_ms"][1],data["renderer_ms"][0])

    def test_diagnostic_and_order_rejection(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            (path/"host66.txt").write_text("Arc DirectX12\n0 1 1920 1080\ndone\n")
            with self.assertRaisesRegex(ValueError,"order"):
                summarize(path,MODES)

    def test_reduction_with_ineligible_fast_control(self):
        host=["Arc DirectX12"]
        gpu=[]
        probe=["NPU.0 3.5"]
        for p in range(7):
            for k in list(range(len(MODES)))[::(-1)**p]:
                host.append(f"{p} {k} 1920 1080")
                for t in range(4 if p==6 else 20):
                    tag=10000*p+100*k+t
                    host.append(f"t {tag} 21")
                    gpu.extend([f"{tag} WholeFrame {99 if p==6 else 21-k/10}",f"{tag} Forward 9"])
                    if k>=7:
                        n={7:2,8:4}.get(k,len(ROUNDTRIP))
                        probe.append(f"{tag} {k}"+" 1"*n)
        with tempfile.TemporaryDirectory() as temp, patch("report68.fidelity",side_effect=lambda app,k:dict(eligible=k<2)):
            path=Path(temp)
            (path/"host66.txt").write_text("\n".join(host+["done"]))
            (path/"gpu66.txt").write_text("\n".join(gpu))
            trace=path/"probe68.txt"
            trace.write_text("\n".join(probe))
            out=summarize(path,MODES)
            self.assertEqual(out["best_ao"],"low")
            self.assertFalse(out["functional_neural_replacement"])
            self.assertEqual(out["serial_budget"]["noDoF_shared"]["control"],"native")
            self.assertEqual(out["results"]["native"]["WholeFrame"]["n"],120)
            self.assertEqual(out["results"]["native"]["WholeFrame"]["mean"],21)
            trace.write_text("\n".join(probe+[probe[-1]]))
            with self.assertRaisesRegex(ValueError,"ownership"):
                summarize(path,MODES)
            trace.write_text("\n".join(probe[:-1]))
            with self.assertRaisesRegex(ValueError,"Incomplete"):
                summarize(path,MODES)

    def test_nearest_rank(self):
        self.assertEqual(links.stats(np.arange(1,101))["p95"],95)


if __name__=="__main__":
    unittest.main()
