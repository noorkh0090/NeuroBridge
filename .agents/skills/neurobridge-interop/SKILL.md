---
name: neurobridge-interop
description: Analyze NeuroBridge tensor lifetimes, IPC slot reuse, device transfers and GPU to NPU sharing claims.
---

# Evidence

Record allocator, device context, handle kind, shape, stride, alignment, access mode and the owner of each view. Consult the [memory contracts](../../../research/INTEL_ARCHITECTURE.md).

# Workflow

Trace writer acquisition, publication, reader acknowledgement, asynchronous completion and destruction. Distinguish a D3D resource from its heap. For request-owned comparisons obtain views before external binding. Check changing patterns across reused slots and slow-reader cases.

# Validation and stops

Require ordered visibility and terminal confirmation before reuse. Stop admissions on timeout and retain backing storage through dependent destruction. A cancellation attempt cannot release ownership. Report host sharing, dual import and verified absence of copies separately.

Apply the [experiment gates](../../../docs/ENGINEERING_WORKFLOW.md) before any workload.
