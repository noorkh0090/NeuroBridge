---
name: neurobridge-review
description: Review NeuroBridge changes or debug a reproducible defect in capture, inference, presentation or shutdown.
---

# Evidence

Establish the base revision, symptom, expected invariant and smallest failing sequence. Check [previous defects](../../../docs/CODE_AUDIT.md) for related regressions.

# Workflow

Trace the affected consumer across both sides of the interface. For stalls distinguish callback timestamp, terminal readiness and FIFO retirement. Inspect timeout, resize, interrupted publication and cleanup paths where relevant. Seek counterevidence before assigning a cause.

# Validation and stops

Report location, trigger, impact and confidence. For an authorized fix demonstrate failure before and success after with a focused regression, using simulated faults when possible. Stop at findings for review-only requests. Mark unexecuted paths explicitly.

Apply the [experiment gates](../../../docs/ENGINEERING_WORKFLOW.md) before any workload.
