# Benchmarks

The recorded runs used an Intel Core Ultra 5 125H system with Intel Arc
integrated graphics and Intel AI Boost, Python 3.14.7, and OpenVINO 2026.5.1.
Each result below links to its timestamped JSON. The reported rates and
latencies describe repeated inference on a synthetic FP16 CNN.

## Measurement methodology

- **Hardware probe.** Times NPU compilation and the first blocking inference
  call separately. Request creation and the NumPy output check are outside
  the inference timer. This one call can include first-use overhead.
- **NPU stress test.** Separately records initialization, compilation, and
  warm-up. The timed interval starts before the first measured submission
  and ends after the drain. Throughput divides all timed-phase completions
  by that elapsed interval, so it includes requests completed during the drain.
- **Parallel benchmark.** Compiles each device once and warms up the active
  queues before each scenario. The three scenarios run in sequence, with
  standalone GPU first, standalone NPU second, and both devices last. The
  concurrent workers share a start time and deadline. Throughput divides
  callbacks received within that window by its duration. The JSON records
  completions after the deadline separately. This accounting also applies to
  the two standalone scenarios in the parallel benchmark.

Both asynchronous tests measure host-observed latency from submission after
an idle request slot is available to the completion callback. This interval
can include runtime queueing and host callback scheduling. The mean uses the
accumulated elapsed times. The p50, p95, and p99 use the nearest rank
in a histogram with 0.1 ms buckets and report the upper edge of the selected
bucket. A percentile whose rank falls in the overflow bucket at 10 seconds
or more is reported as `null`. Parallel results use only in-window callbacks
for these latency statistics.

Parallel degradation compares each device with its own standalone baseline
in the same JSON. Throughput degradation is
`100 × (1 − concurrent / standalone)`. Latency degradation is
`100 × (concurrent / standalone − 1)`. Positive values indicate worse
performance. The table values below are rounded from the JSON.

## NPU request-count calibration

One run per request count, using 224 × 224 input and a 5-second submission
window on `NPU.0`.

| Requests | Completed | Throughput (req/s) | Mean (ms) | p95 (ms) | Result |
|---:|---:|---:|---:|---:|---|
| 1 | 7,183 | 1,436.49 | 0.654 | 0.9 | [JSON](../results/npu_stress_20261211T085101.098369Z_95ef2f10.json) |
| 2 | 11,232 | 2,245.85 | 0.824 | 1.1 | [JSON](../results/npu_stress_20261211T085107.877534Z_a585b81c.json) |
| 4 | 22,584 | 4,516.08 | 0.849 | 1.0 | [JSON](../results/npu_stress_20261211T085114.316943Z_48ed3315.json) |
| 8 | 19,664 | 3,931.33 | 1.990 | 2.2 | [JSON](../results/npu_stress_20261211T085120.695150Z_e57fe832.json) |

Four requests gave the highest observed throughput among the tested depths.

## Parallel GPU and NPU comparison

The two saved default-configuration runs used 224 × 224 input, four requests
per device, and a 10-second measurement window per scenario. In the table
each metric is shown as standalone → concurrent for the same device.

| Run | Device | Throughput (req/s) | Mean (ms) | p95 (ms) | Throughput drop | Mean increase | p95 increase |
|---|---|---:|---:|---:|---:|---:|---:|
| [09:16 UTC](../results/parallel_benchmark_20261211T091601.716253Z_c2131e3f.json) | GPU.0 | 2,034.0 → 1,862.1 | 1.933 → 2.098 | 2.5 → 2.7 | 8.45% | 8.53% | 8.00% |
| 09:16 UTC | NPU.0 | 5,631.8 → 3,869.1 | 0.691 → 0.993 | 1.0 → 1.1 | 31.30% | 43.72% | 10.00% |
| [09:21 UTC](../results/parallel_benchmark_20261211T092127.578595Z_d18ea70e.json) | GPU.0 | 2,096.3 → 1,983.0 | 1.875 → 1.940 | 2.1 → 2.2 | 5.40% | 3.44% | 4.76% |
| 09:21 UTC | NPU.0 | 5,564.8 → 3,821.9 | 0.699 → 0.961 | 0.8 → 1.1 | 31.32% | 37.48% | 37.50% |

The NPU throughput drop was similar across the two recorded runs. The latency
percentages varied, including from a 0.8 ms standalone p95 in the second NPU
run versus 1.0 ms in the first. These are two observations with fixed
scenario order and 0.1 ms p95 resolution.

### CLI smoke test

The [smoke-test JSON](../results/parallel_benchmark_20261211T103043.812325Z_a7ec8ad4.json)
records a separate 192 × 128 run with two requests per device and a 1.5-second
window per scenario. All three scenarios completed with those CLI settings.
Metrics are shown as standalone → concurrent for each device.

| Device | Throughput (req/s) | Mean (ms) | p95 (ms) | Throughput drop |
|---|---:|---:|---:|---:|
| GPU.0 | 3,150.67 → 2,886.67 | 0.605 → 0.649 | 0.8 → 0.9 | 8.38% |
| NPU.0 | 5,398.67 → 3,681.33 | 0.349 → 0.500 | 0.6 → 0.8 | 31.81% |

## Limits of interpretation

Treat the figures as specific to the recorded device, plugin, shape, queue
depth, and run conditions. The stress and parallel benchmarks use different
throughput accounting, and the parallel benchmark also supplies a request-count
compilation hint. Use standalone and concurrent values from the same parallel
result to estimate contention. Scenario order is fixed, so the comparison
cannot separate concurrent load from changes over the course of the run.
Power, thermals, utilization, copy behavior within the device plugins, gaming
frame times, and visual quality remain unmeasured.
