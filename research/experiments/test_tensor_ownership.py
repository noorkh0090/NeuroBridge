"""Host tensors and simulated requests only. No device compilation."""
import unittest
from unittest.mock import Mock, patch

import tensor_ownership as exp
import numpy as np


class Request:
    def __init__(self):
        self.source, self.target = (exp.ov.Tensor(exp.ov.Type.f32, s) for s in exp.SHAPES)
        self.pending = False

    def get_input_tensor(self):
        return self.source

    def get_output_tensor(self):
        if self.pending:
            raise AssertionError("Output access before completion")
        return self.target

    def set_input_tensor(self, value):
        self.source = value

    def set_output_tensor(self, value):
        self.target = value

    def set_callback(self, callback, data):
        self.notify = lambda: callback(data)

    def infer(self):
        self.target.data[:] = self.source.data.repeat(2, 2).repeat(2, 3)

    def start_async(self):
        if self.pending:
            raise AssertionError("Reused active request")
        self.pending = True

    def wait_for(self, timeout):
        if self.pending:
            self.infer()
            self.pending = False
            self.notify()
        return True


class Ownership(unittest.TestCase):
    def test_changing_frames(self):
        compiled = Mock(create_infer_request=Mock(side_effect=Request))
        frames = np.random.default_rng(42).integers(0, 256, (3, exp.H, exp.W, 3), dtype=np.uint8)
        expected = exp.references(compiled, frames, lambda: None)
        for variant in ("A0", "A1"):
            for depth in (1, 2):
                with self.subTest(variant=variant, depth=depth):
                    slots = exp.initialize(compiled, variant, depth, {})
                    result = exp.batch(slots, frames, 6, lambda: None, expected)
                    self.assertEqual(result["latency_ms"]["ready"]["samples"], 6)
                    self.assertTrue(all(not slot.in_flight for slot in slots))

    def test_fresh_request_only(self):
        req = Request()
        compiled = Mock(create_infer_request=Mock(return_value=req))
        with (
            patch.object(exp.ov, "Tensor", side_effect=AssertionError("extra tensor")),
            patch.object(req, "set_input_tensor", side_effect=AssertionError),
            patch.object(req, "set_output_tensor", side_effect=AssertionError),
        ):
            slot, = exp.initialize(compiled, "A1", 1, {})
        self.assertIs(slot.buffers.input_tensor, req.source)
        self.assertIs(slot.buffers.output_tensor, req.target)

    def test_duplicate_slot(self):
        compiled = Mock(create_infer_request=Mock(return_value=Request()))
        with self.assertRaisesRegex(ValueError, "overlapping"):
            exp.initialize(compiled, "A1", 2, {})

    def test_corrupt_pixel(self):
        expected = np.zeros((2, 2, 3), np.uint8)
        bad = expected.copy()
        bad[0, 1, 2] = 1
        with self.assertRaisesRegex(ValueError, "mismatch"):
            exp.compare(bad, expected)

    def test_gate_stops_immediately(self):
        guard = Mock()
        guard.read.return_value = {"safety_max_c": 95}
        guard.check.side_effect = RuntimeError("emergency")
        with self.assertRaisesRegex(RuntimeError, "emergency"):
            exp.gate(guard, [])
        guard.read.assert_called_once()

    def test_missing_safety(self):
        guard = Mock()
        guard.check.side_effect = RuntimeError("missing")
        with self.assertRaisesRegex(RuntimeError, "missing"):
            exp.gate(guard, [])
        guard.read.assert_called_once()


if __name__ == "__main__":
    unittest.main()
