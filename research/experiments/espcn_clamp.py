"""Offline graph experiment. No plugin compilation, device execution or sensor polling."""
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import cv2
import numpy as np
import openvino as ov
from openvino import opset13 as op
from openvino.passes import ConstantFolding, Manager

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments"))
live = import_module("08_live_upscaling")
image = live.image
PIN = "6c806349be7f963f3d0895050a771a5de15e9950361e2a2f92624e4b1f675044"
SOURCE = image.MODEL_DIR / "espcn-x2.onnx"
SIZES = ((640, 360), (960, 540))


def original(core, w, h):
    if sha256(SOURCE.read_bytes()).hexdigest() != PIN:
        raise ValueError("ESPCN SHA-256 mismatch")
    model = core.read_model(SOURCE)
    model.reshape({0: [1, 1, h, w]})
    return model


def folded(model):
    result = model.clone()
    manager = Manager()
    manager.register_pass(ConstantFolding())
    manager.run_passes(result)
    return result


def candidate(model):
    # A scalar clip commutes with a permutation of finite elements.
    result = model.clone()
    node = result.get_result().input_value(0).get_node()
    for kind, bound in (("Minimum", 1.), ("Maximum", 0.)):
        if node.get_type_name() != kind:
            raise ValueError("Unexpected clipping graph")
        constant = node.input_value(0).get_node()
        if constant.get_type_name() != "Constant" or constant.data.item() != bound:
            raise ValueError("Unexpected clipping bound")
        node = node.input_value(1).get_node()
    if node.get_type_name() != "DepthToSpace" or node.get_attributes() != {"block_size": 2, "mode": "depth_first"}:
        raise ValueError("Unexpected pixel shuffle")
    clip = op.clamp(node.input_value(0), 0., 1., name="clip_subpixels")
    shuffle = op.depth_to_space(clip, "depth_first", 2, name="output")
    shuffle.output(0).get_tensor().set_names(model.output().get_names())
    result.get_result().input(0).replace_source_output(shuffle.output(0))
    result.validate_nodes_and_infer_types()
    return result


def describe(model):
    nodes = model.get_ordered_ops()
    layers = []
    for n in nodes:
        if n.get_type_name() == "Constant":
            continue
        shape = list(n.get_output_shape(0))
        dtype = n.get_output_element_type(0)
        row = dict(op=n.get_type_name(), shape=shape, type=dtype.get_type_name(),
                   logical_bytes=int(np.prod(shape))*dtype.size)
        if row["op"] == "Convolution":
            kernel = list(n.get_input_shape(1))
            row.update(weights=kernel, attributes=n.get_attributes(), macs=int(np.prod(kernel))*shape[2]*shape[3])
        elif row["op"] in ("DepthToSpace", "Clamp"):
            row["attributes"] = n.get_attributes()
        layers.append(row)
    return dict(operators=dict(Counter(n.get_type_name() for n in nodes)), layers=layers,
                convolution_macs=sum(row.get("macs", 0) for row in layers))


def split(model):
    # Fold only on inspection copies so bias reshapes become independent constants.
    m = folded(model)
    layers = []
    for node in m.get_ordered_ops():
        if node.get_type_name() == "Convolution":
            weights = node.input_value(1).get_node().data.copy()
        if node.get_type_name() == "Add":
            layers.append((weights, node.input_value(1).get_node().data.copy()))
    if len(layers) != 3 or any(a.dtype != np.float32 for pair in layers for a in pair):
        raise ValueError("Expected three FP32 convolution/bias pairs")
    boundary = next(n for n in m.get_ordered_ops() if n.get_type_name() in ("Clamp", "DepthToSpace"))
    p = op.parameter(list(boundary.get_input_shape(0)), np.float32)
    boundary.input(0).replace_source_output(p.output(0))
    return layers, ov.Model([m.get_result()], [p])


def prefix(y, layers):
    # Small software reference only. ONNX Conv is cross-correlation, with zero padding here.
    for i, (weights, bias) in enumerate(layers):
        k = weights.shape[-1]
        padded = np.pad(y, ((0, 0), (0, 0), (k//2, k//2), (k//2, k//2)))
        patches = np.lib.stride_tricks.sliding_window_view(padded, (k, k), axis=(2, 3))
        y = np.einsum("nchwkl,ockl->nohw", patches, weights) + bias
        if i < 2:
            np.tanh(y, out=y)
    return np.ascontiguousarray(y)


def evaluate(tail, values):
    output = ov.Tensor(ov.Type.f32, tail.output().shape)
    if not tail.evaluate([output], [ov.Tensor(values)]):
        raise RuntimeError("Reference evaluation failed")
    return output.data.copy()


def equal(a, b):
    if a.dtype != b.dtype or a.shape != b.shape or not np.array_equal(a, b):
        raise ValueError("Exact reference mismatch")


def verify_tail(before, after, w, h):
    # Include both sides of each clipping threshold at the actual static size.
    probes = np.array([-1, -1e-6, 0, 1e-6, .25, .5, .75, .999999, 1, 1.000001, 2], np.float32)
    x = np.resize(probes, (1, 4, h, w))
    gold = evaluate(before, x)
    actual = evaluate(after, x)
    oracle = np.clip(x.reshape(2, 2, h, w).transpose(2, 0, 3, 1).reshape(gold.shape), 0, 1)
    equal(gold, oracle)
    equal(actual, gold)
    actual.flat[-1] += 1
    try:
        equal(actual, gold)
    except ValueError:
        return dict(elements=gold.size, max_abs_error=0, negative_detected=True)
    raise RuntimeError("Corrupt output accepted")


def images(a, b):
    # Reuse the actual tail nodes on small changing images, without a full-frame CPU benchmark.
    w, h = 32, 20
    for _, tail in (a, b):
        tail.reshape({0: [1, 4, h, w]})
    rows, previous = [], None
    for i in range(4):
        hr = np.zeros((2*h, 2*w, 3), np.uint8)
        hr[:, 32+i:] = (255, 0, 255)
        hr[::2, :18] = (0, 255, 255)
        cv2.putText(hr, "HP", (13+i, 26), cv2.FONT_HERSHEY_SIMPLEX, .7, (255, 255, 255), 2)
        cv2.rectangle(hr, (2+i, 30), (52+i, 34), (0, 255, 0), -1)
        frame = cv2.resize(hr, (w, h), interpolation=cv2.INTER_AREA)
        outputs = []
        for j, (layers, tail) in enumerate((a, b)):
            buf = image.OptimizedBuffers(frame.copy())
            buf.preprocess()
            raw = prefix(buf.input_tensor.data, layers)
            y = evaluate(tail, raw)
            image.validate_luma(y)
            np.copyto(buf.output_tensor.data, y)
            if j == 0:
                buf.postprocess()
            else:
                live.live_postprocess(buf)
            outputs.append((y, buf.pixels))
        (ref, expected), (actual, pixels) = outputs
        equal(actual, ref)
        equal(pixels, expected)
        if previous:
            deltas = [img.astype(np.int16)-old for img, old in zip((expected, pixels), previous)]
            equal(*deltas)
            if not np.any(deltas[0]):
                raise ValueError("Motion fixture did not change")
        previous = expected, pixels
        rows.append(dict(frame=i, luma_max_abs_error=0, bgr_mismatches=0,
                         delta_mismatches=0 if i else None, clipped=int(np.count_nonzero((ref==0)|(ref==1))),
                         vs_original=image.quality(pixels, expected), both_vs_hr=image.quality(pixels, hr)))
    return rows


def ir_info(path):
    return {f.suffix: dict(bytes=f.stat().st_size, sha256=sha256(f.read_bytes()).hexdigest())
            for f in (path, path.with_suffix(".bin"))}


def inspect_case(core, w, h, export):
    base = original(core, w, h)
    path = Path(__file__).parent / "clamp_ir" / f"espcn_{w}x{h}.xml"
    if export:
        path.parent.mkdir(exist_ok=True)
        if path.exists() or path.with_suffix(".bin").exists():
            raise FileExistsError(path)
        ov.serialize(candidate(base), path)
    test = core.read_model(path)
    for port, expected in ((test.input(), base.input()), (test.output(), base.output())):
        if port.shape != expected.shape or port.element_type != ov.Type.f32 or port.names != expected.names:
            raise ValueError("IR changed the external tensor contract")
    a, b = split(base), split(test)
    for left, right in zip(a[0], b[0], strict=True):
        for x, y in zip(left, right, strict=True):
            equal(x, y)
    graphs = [describe(folded(m)) for m in (base, test)]
    if (graphs[0]["layers"][:-4] != graphs[1]["layers"][:-3] or
            graphs[0]["layers"][-4] != graphs[1]["layers"][-2] or
            graphs[1]["layers"][-3]["op"] != "Clamp"):
        raise ValueError("Unexpected feature extractor change")
    with TemporaryDirectory() as directory:
        control = Path(directory) / "control.xml"
        ov.serialize(base, control)
        control_ir = ir_info(control)
        saved = Path(directory) / "saved.xml"
        ov.save_model(base.clone(), saved, compress_to_fp16=False)
        saved_ops = dict(Counter(n.get_type_name() for n in core.read_model(saved).get_ops()))
    record = dict(input_wh=[w, h], original_ir=control_ir, candidate_ir=ir_info(path),
                  imported_ops=[dict(Counter(n.get_type_name() for n in m.get_ops())) for m in (base, test)],
                  save_model_no_compression_ops=saved_ops,
                  folded_graphs=graphs, parameter_bytes=sum(x.nbytes for pair in a[0] for x in pair),
                  exact_parameters=True, tail=verify_tail(a[1], b[1], w, h),
                  motion_32x20=images(a, b))
    return record, path


def device_case(core, model, w, h, row, guard, gold):
    """Optional synchronous NPU-only arm, with independent baseline output storage."""
    from time import perf_counter_ns as clock

    def check():
        guard.check()
        if monitor.error:
            raise RuntimeError("Thermal sampler failed")

    results = []
    with guard.capture() as monitor:
        monitor.begin(clock(), 2**63-1)
        buf = image.OptimizedBuffers(np.empty((h, w, 3), np.uint8))
        check()
        row["before_bytes"] = image.process_memory_bytes()
        req, devices, compile_ms = image.setup_request(core, model, "NPU", buf)
        row.update(devices=list(devices), compile_ms=compile_ms)
        check()
        for key in ("SUPPORTED_PROPERTIES", "OPTIMIZATION_CAPABILITIES", "INFERENCE_PRECISION_HINT",
                    "NPU_COMPILER_TYPE", "PERFORMANCE_HINT"):
            try:
                reader = core if key in ("SUPPORTED_PROPERTIES", "OPTIMIZATION_CAPABILITIES") else req.get_compiled_model()
                row[key] = str(reader.get_property("NPU", key) if reader is core else reader.get_property(key))
            except RuntimeError as exc:
                row[key] = dict(unavailable=str(exc))
        rng = np.random.default_rng(42)
        for i in range(4):
            check()
            buf.image[:] = rng.integers(0, 256, buf.image.shape, dtype=np.uint8)
            cv2.putText(buf.image, "HP", (20+i, 60), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
            buf.preprocess()
            check()
            req.infer()
            image.validate_luma(buf.output_tensor.data)
            buf.postprocess()
            if gold is None:
                results.append((buf.output_tensor.data.copy(), buf.pixels.copy()))
            else:
                equal(buf.output_tensor.data, gold[i][0])
                equal(buf.pixels, gold[i][1])
        row["warmup_frames"] = 4
        row["compared_frames"] = 0 if gold is None else 4
        times = []
        start = clock()
        for _ in range(24):
            check()
            t = clock()
            req.infer()
            times.append((clock()-t)/1e6)
        end = clock()
        elapsed = (end-start)/1e9
        check()
        row.update(inference_ms=live.stats(times), inference_fps=len(times)/elapsed,
                   elapsed_s=elapsed, after_bytes=image.process_memory_bytes())
    row["samples"] = [s for s in monitor.samples if start <= s["monotonic_ns"] < end]
    row["postflight"] = guard.read()
    check()
    row["thermal_screen"] = guard.screen(row["samples"])
    if row["thermal_screen"] == "affected":
        raise RuntimeError("Thermal headroom lost. Exclude this trial and stop.")
    return results


def main():
    import argparse
    from time import sleep
    from tensor_ownership import gate

    parser = argparse.ArgumentParser()
    parser.add_argument("--export", action="store_true", help="Create missing IR pairs in a clean output directory")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--blocked-by", type=Path)
    group.add_argument("--npu", action="store_true", help="Require new safety gates before every device arm")
    args = parser.parse_args()
    now = datetime.now(UTC)
    path = ROOT / f"results/native_runtime/espcn_clamp_{now:%Y%m%dT%H%M%S.%fZ}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    report = dict(utc=now.isoformat(), openvino=ov.__version__, numpy=np.__version__, opencv=cv2.__version__,
                  python=sys.version.split()[0], original_sha256=PIN, onnx_bytes=SOURCE.stat().st_size,
                  graph_order=["original", "clamp_before_shuffle"], software=[], device_trials=[],
                  npu="not requested", internal_precision=None, decision="retain original")
    try:
        core = ov.Core()
        paths = {}
        for w, h in SIZES:
            record, paths[w] = inspect_case(core, w, h, args.export)
            report["software"].append(record)
        if args.blocked_by:
            prior = json.loads(args.blocked_by.read_text(encoding="utf8"))
            if prior["cases"][0]["launched"] or "Thermal safety" not in prior["error"]:
                raise ValueError("Expected a blocked hardware record")
            report.update(npu="blocked", prior_gate=args.blocked_by.name, reason=prior["error"])
        if args.npu:
            report["npu"] = "incomplete"
            for w, h in SIZES:
                gold = None
                for mode in report["graph_order"]:
                    if report["device_trials"]:
                        sleep(25)
                    row = dict(input_wh=[w, h], mode=mode, passive=[])
                    report["device_trials"].append(row)
                    with live.Guard({}, sample_cpu=True) as guard:
                        gate(guard, row["passive"])
                        model = original(core, w, h) if gold is None else core.read_model(paths[w])
                        try:
                            gold = device_case(core, model, w, h, row, guard, gold)
                        finally:
                            row["failure_sample"] = guard.failure_sample
            report["npu"] = "passed"
    except (Exception, KeyboardInterrupt) as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        with path.open("x", encoding="utf8") as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
        print(path.name, report["npu"], report.get("error", ""))
    return int("error" in report)


if __name__ == "__main__":
    raise SystemExit(main())
