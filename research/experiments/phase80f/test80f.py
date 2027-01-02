"""Offline checks only."""
from unittest import TestCase
from unittest.mock import patch
import numpy as np

import oracle80f as f
from run80f import cases
from thermal_guard import Guard
from suite55 import watchdog


class Checks(TestCase):
    def test_convex_oracle(self):
        # Unique interior optimum, boundary optimum and singular flat region.
        w=f.weights(np.stack([np.eye(4),np.diag([0,1,1,1]),np.zeros((4,4))]))
        np.testing.assert_allclose(w[0],.25)
        np.testing.assert_allclose(w[1],[1,0,0,0],atol=1e-10)
        np.testing.assert_allclose(w.sum(axis=1),1)
        self.assertTrue(np.all(w>=-1e-8))
        with self.assertRaises(ValueError):
            f.weights(np.full((2,4,4),np.nan))

    def test_queue_comparisons(self):
        rows=list(cases("queues"))
        for arm in ("mixed","coarse"):
            subset=[c for c in rows if c["arm"]==arm]
            self.assertEqual(len({(r["sync"],r["limit"]) for r in subset}),4)
            for key in ("arm","rate","count","mode","width","shadow","level","warm","tail"):
                self.assertEqual(len({r[key] for r in subset}),1)
        self.assertEqual([r["target"] for r in cases("budget")],[30,45,60])
        self.assertEqual(next(cases("refresh"))["sync"],1)

    def test_no_sensor_cancellation(self):
        class Owner:
            def cancel55(self):
                raise AssertionError("Telemetry cancelled the renderer")
        for affected in (True,False):
            case={}
            with patch.object(Guard,"prime",return_value=False), patch.object(
                    Guard,"_sample",side_effect=OSError('PDH unavailable') if not affected else None,
                    return_value={'thermal_zone_max_celsius':101}):
                with watchdog(Owner(),case) as check:
                    check()
            self.assertEqual(case["coverage"],"insufficient_coverage")
            self.assertEqual(len(case["passive"]),1)
