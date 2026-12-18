"""Phase 29 contract tests with real host tensors and simulated device operations."""
import unittest
from unittest.mock import MagicMock, Mock, patch

import numpy as np
import tensor_ownership as exp
from test_tensor_ownership import Request


class RemoteHost(unittest.TestCase):
    def setUp(self):
        self.compiled = Mock(create_infer_request=Mock(side_effect=Request))
        self.context = Mock(create_host_tensor=Mock(side_effect=exp.ov.Tensor))
        self.context.get_device_name.return_value = "NPU.0"

    def test_context_rejects_fallback(self):
        core = Mock()
        core.get_default_context.return_value = self.context
        self.assertIs(exp.host_context(core, {}), self.context)
        core.get_default_context.assert_called_once_with("NPU")
        self.context.get_device_name.return_value = "GPU"
        with self.assertRaisesRegex(RuntimeError, "device"):
            exp.host_context(core, {})

    def test_no_substitution(self):
        self.context.create_host_tensor.side_effect = RuntimeError("unsupported")
        with self.assertRaisesRegex(RuntimeError, "unsupported"):
            exp.initialize(self.compiled, "A2", 1, {}, self.context)
        with self.assertRaisesRegex(ValueError, "context"):
            exp.initialize(self.compiled, "A2", 1, {})

    def test_trial_contract(self):
        core, guard = Mock(), MagicMock()
        core.compile_model.return_value = self.compiled
        core.get_default_context.return_value = self.context
        frames = np.random.default_rng(42).integers(0, 256, (5, exp.H, exp.W, 3), dtype=np.uint8)
        with patch.object(exp.ov, "Core", return_value=core), patch.object(exp, "COUNT", 6):
            self.compiled.get_property.return_value = ["NPU", "CPU"]
            with self.assertRaisesRegex(RuntimeError, "execution device"):
                exp.trial(guard, {}, frames)
            core.get_default_context.assert_not_called()
            self.compiled.get_property.return_value = ["NPU"]
            core.get_property.return_value = ""
            guard.read.return_value = {}
            guard.failure_sample = None
            guard.capture.return_value.__enter__.return_value.error = None
            guard.screen.return_value = "insufficient_coverage"
            for variant in ("A0", "A1", "A2"):
                record = dict(variant=variant, depth=2)
                exp.trial(guard, record, frames, remote_host=True)
                self.assertTrue(record["reference_match"] and record["negative_detected"])
                self.assertEqual(record["measured"]["final_slots_verified"], 2)
                self.assertEqual(record["measured"]["latency_ms"]["to_callback"]["samples"], 6)
                exp.json.dumps(record, allow_nan=False)
            core.get_default_context.assert_called_once_with("NPU")

    def test_rejected_submission_has_no_pending_request(self):
        slots = exp.initialize(self.compiled, "A2", 1, {}, self.context)
        slots[0].request.start_async = Mock(side_effect=RuntimeError("submission rejected"))
        with self.assertRaisesRegex(RuntimeError, "submission rejected"):
            exp.batch(slots, np.zeros((1, exp.H, exp.W, 3), np.uint8), 1, lambda: None)
        self.assertFalse(slots[0].in_flight)

    def test_both_depths(self):
        frames = np.random.default_rng(42).integers(0, 256, (5, exp.H, exp.W, 3), dtype=np.uint8)
        gold = exp.references(self.compiled, frames, lambda: None)
        for depth in (1, 2):
            self.context.create_host_tensor.reset_mock()
            report = {}
            slots = exp.initialize(self.compiled, "A2", depth, report, self.context)
            self.assertEqual(self.context.create_host_tensor.call_count, depth*2)
            for slot, item in zip(slots, report["slots"], strict=True):
                self.assertIs(slot.request.source, slot.buffers.input_tensor)
                self.assertIs(slot.request.target, slot.buffers.output_tensor)
                self.assertEqual([t["bytes"] for t in item["tensors"]], [921600, 3686400])
            exp.batch(slots, frames, 10, lambda: None, gold)
            self.assertTrue(all(not slot.in_flight for slot in slots))
            probe = exp.copy_probe(slots, gold, lambda: None)
            self.assertEqual(probe["latency_ms"]["output_copy"]["samples"], 10)
            with self.assertRaisesRegex(ValueError, "mismatch"):
                exp.batch(slots, frames, 1, lambda: None, gold[1:])

    def test_interruption_preserves_active_storage(self):
        slots = exp.initialize(self.compiled, "A2", 2, {}, self.context)
        frames = np.zeros((1, exp.H, exp.W, 3), np.uint8)
        check = Mock(side_effect=[None, None, KeyboardInterrupt])
        with self.assertRaises(KeyboardInterrupt):
            exp.batch(slots, frames, 2, check)
        self.assertTrue(slots[0].in_flight)
        with self.assertRaisesRegex(RuntimeError, "active"):
            exp.copy_probe(slots, [], lambda: None)
        report = {}
        with patch.object(Request, "cancel", create=True, side_effect=RuntimeError("unsupported")):
            exp.live.settle_cancelled(slots, report)
        self.assertTrue(report["inference_shutdown"][0]["terminal_confirmed"])
        self.assertFalse(slots[0].in_flight)

    def test_reject_alias_and_misalignment(self):
        pair = [exp.ov.Tensor(exp.ov.Type.f32, s) for s in exp.SHAPES]
        self.context.create_host_tensor.side_effect = pair * 2
        with self.assertRaisesRegex(ValueError, "overlapping"):
            exp.initialize(self.compiled, "A2", 2, {}, self.context)
        array = np.ndarray(exp.SHAPES[0], np.float32, bytearray(921601), offset=1)
        with self.assertRaisesRegex(ValueError, "Invalid"):
            exp.inspect_storage([Mock(data=array, element_type=exp.ov.Type.f32), pair[1]], [])
