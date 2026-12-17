---
name: neurobridge-architecture
description: Assess NeuroBridge architecture choices, driver support or runtime feasibility before selecting an implementation.
---

# Evidence

Identify the user-visible constraint, current data path, installed API version and strongest contrary result.

# Workflow

Trace one frame across process and device boundaries. Use the [source map](../../../research/references.md) to locate the relevant public declaration, implementation and skip conditions. Compare the smallest change with retaining the baseline. Include ownership, portability, tooling and maintenance costs.

# Validation and stops

Require a versioned source and a falsifiable experiment for each recommendation. Keep master-only features, Linux symbols and unrun tests unverified on Windows. Stop at a research report when implementation is outside scope.

Apply the [experiment gates](../../../docs/ENGINEERING_WORKFLOW.md) before any workload.
