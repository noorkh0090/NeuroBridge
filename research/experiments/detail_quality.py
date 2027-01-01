"""Offline crop comparison using the pinned weights and the Phase 31 software evaluator."""
from datetime import UTC, datetime
import json

import cv2
import numpy as np
import openvino as ov

import espcn_clamp as reference


def compare():
    live = reference.live
    layers, tail = reference.split(reference.original(ov.Core(), 48, 32))
    buffers = live.Detail(np.empty((32, 48, 3), np.uint8))
    rows = []
    for path in sorted((reference.image.MODEL_DIR / "quality").glob("*_reference.png")):
        frame = cv2.imread(str(path))
        y, x = frame.shape[0]//2, frame.shape[1]//2
        target = frame[y-48:y+48, x-72:x+72]
        source = cv2.resize(target, (96, 64), interpolation=cv2.INTER_AREA)
        np.copyto(buffers.image, source)
        buffers.preprocess()
        prediction = reference.evaluate(tail, reference.prefix(buffers.input_tensor.data, layers))
        np.copyto(buffers.output_tensor.data, prediction)
        buffers.postprocess()
        oracle = live.detail_reference(source, prediction[0, 0])
        reference.equal(buffers.pixels, oracle)
        difference = cv2.absdiff(source, buffers.pixels)

        def score(pixels):
            proxy = cv2.resize(pixels, (144, 96), interpolation=cv2.INTER_LINEAR)
            return reference.image.quality(proxy, target)

        rows.append(dict(source=path.name, spatial=score(source), detail=score(buffers.pixels),
                         max_channel_change=int(difference.max()), oracle_changed_pixels=0))
    if len(rows) != 5:
        raise ValueError("Expected five local reference fixtures.")
    return rows


if __name__ == "__main__":
    now = datetime.now(UTC)
    result = dict(utc=now.isoformat(), model_sha256=reference.PIN,
                  method="Offline 144x96 center crops, area to 96x64, 48x32 ESPCN software evaluation, "
                         "linear display proxy. No device, DXGI or performance measurement.",
                  rows=compare())
    path = reference.ROOT / "results/native_runtime" / f"detail_quality_{now:%Y%m%dT%H%M%S.%fZ}.json"
    with path.open("x", encoding="utf8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(path)
