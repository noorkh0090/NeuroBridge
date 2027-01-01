"""Offline live-slot verification with host tensors and simulated completions."""
from datetime import UTC, datetime
import json
import unittest
from unittest.mock import Mock, patch

import numpy as np
from fused_color import ROOT, SIZES, live, fixtures, digest


def slots(w, h, depth, fused):
    core = Mock()
    port = core.read_model.return_value.output.return_value
    port.shape = live.ov.Shape([1, 1, h*2, w*2])
    port.element_type = live.ov.Type.f32
    compiled = core.compile_model.return_value
    compiled.get_property.return_value = ["NPU.0"]
    compiled.create_infer_request.side_effect = Mock
    with patch.object(live.ov, "Core", return_value=core):
        allocated, _, _ = live.allocate_live(w, h, depth, fused)
    for slot in allocated:
        assert slot.request.set_output_tensor.call_args.args[0] is slot.buffers.output_tensor
        slot.request.wait_for.return_value = True
    return allocated


def verify(w, h, depth, fused):
    pool = slots(w, h, depth, fused)
    source = Mock()
    pipeline = live.Pipeline(pool, source, depth, size=(w, h))
    pointers = [s.buffers.pixels.ctypes.data for s in pool]
    for attr in ("image", "pixels", "high_chroma", "low_chroma"):
        assert len({getattr(s.buffers, attr).ctypes.data for s in pool}) == depth
    for attr in ("input_tensor", "output_tensor"):
        assert len({getattr(s.buffers, attr).data.ctypes.data for s in pool}) == depth
    hashes = {}
    names = []
    for marker, (name, src, y) in enumerate(fixtures(w, h), 1):
        def read(dst):
            np.copyto(dst, src)
            now = live.perf_counter_ns()
            return marker, 0, now, now, now+10**9, now, 0, False
        source.read.side_effect = read
        slot = pipeline.free[0]
        assert pipeline.accept()
        slot.buffers.output_tensor.data[0, 0] = y
        names.append((slot, name, digest(src), digest(y)))
        if len(names) < depth:
            continue
        assert not pipeline.accept()
        for s, *_ in reversed(names):
            live.offline.Completion.mark(s.completion)
            if s is not names[0][0]:
                pipeline.retire()
                assert not pipeline.free
        pipeline.retire()
        for s, label, original, luma in names:
            b = s.buffers
            assert not s.in_flight and digest(b.image) == original and digest(b.output_tensor.data) == luma
            assert b.pixels.shape == (2*h, 2*w, 3) and b.pixels.dtype == np.uint8
            hashes[label] = digest(b.pixels)
        names.clear()
    assert not names and list(pipeline.completed) == list(range(1, 15))
    assert pointers == [s.buffers.pixels.ctypes.data for s in pool]
    workspace = [s.buffers.memory_bytes()["retained_workspace_including_tensors"] for s in pool]
    return dict(workspace_bytes=workspace, total_with_sources=sum(workspace)+depth*w*h*3, hashes=hashes)


def validation():
    prior = json.loads((ROOT/"results/native_runtime/fused_20261218T123023.115516Z.json").read_text())
    for size, record in zip(SIZES, prior["validation"], strict=True):
        expected = {k:v["reference"] for k,v in record["cases"].items()}
        for depth in (1, 2):
            control, candidate = [verify(*size, depth, flag) for flag in (False, True)]
            assert expected == control["hashes"] == candidate["hashes"]
            yield dict(size=size, depth=depth, control=control, fused=candidate, exact=True)


class Integrated(unittest.TestCase):
    def test_slots(self):
        self.assertEqual(len(list(validation())), 4)

    def test_larger_game_sizes(self):
        for size in ((1280, 720), (1600, 900)):
            with self.subTest(size=size):
                self.assertEqual(verify(*size, 1, False)["hashes"], verify(*size, 1, True)["hashes"])

    def test_unavailable(self):
        with patch.object(live.np, "_core", None), patch.object(live.ct, "CDLL") as load:
            with self.assertRaisesRegex(RuntimeError, "AVX2"):
                live.load_fused_kernel()
            load.assert_not_called()
        with patch.object(live.ct, "CDLL", side_effect=OSError):
            with self.assertRaisesRegex(RuntimeError, "Release"):
                live.load_fused_kernel()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions for verification")
    stamp = datetime.now(UTC)
    data = dict(utc=stamp.isoformat(), synthetic_luma=True, device_execution=False,
                archived_npu_luma=None, opencv=live.cv2.__version__, cases=list(validation()))
    path = ROOT / f"results/native_runtime/integrated_color_{stamp:%Y%m%dT%H%M%S.%fZ}.json"
    with path.open("x") as stream:
        json.dump(data, stream, indent=2)
    print(path.name)
