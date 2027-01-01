---
name: neurobridge-verify
description: Independently verify NeuroBridge image fidelity, frame order and numerical equivalence after a pipeline change.
---

# Evidence

Pin the model hash, aligned inputs, color range, output layout and comparison rule before testing. Locate the [separate blocking control](../../../experiments/tests/validate_external_window.py).

# Workflow

Keep reference storage and request independent. Identify shared preprocessing that could hide a common error. Compare luma, final BGR, dimensions and IDs on changing frames, edges and clipping boundaries. Include a deliberate channel swap or wrong ID to check detection.

# Validation and stops

Require the negative control to fail and unchanged pixel paths to match exactly. Use documented tolerances only for applicable numerical contracts. Record first mismatch, magnitude and sample count. Stop promotion on drift, reversed IDs or a compromised reference.

Apply the [experiment gates](../../../docs/ENGINEERING_WORKFLOW.md) before any workload.
