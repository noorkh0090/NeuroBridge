#include "benchmark_io.hpp"

#include <openvino/core/type/float16.hpp>

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <condition_variable>
#include <csignal>
#include <cstdint>
#include <cstring>
#include <exception>
#include <future>
#include <iostream>
#include <limits>
#include <map>
#include <mutex>
#include <vector>

namespace {

using namespace std::chrono_literals;
using Clock = std::chrono::steady_clock;
using Time = Clock::time_point;
using neurobridge::json_number;
using neurobridge::json_string;
namespace fs = std::filesystem;

constexpr std::size_t max_requests = 16;
constexpr std::size_t latency_bins = 100'000;
constexpr auto bin_width = 100us;
static_assert(std::atomic<bool>::is_always_lock_free);
std::atomic<bool> interrupted{false};

void on_interrupt(int) {
    interrupted.store(true, std::memory_order_relaxed);
}

struct Interrupted {};

struct Options {
    int width = 224;
    int height = 224;
    double duration = 10;
    int requests = 4;
};

std::ostream& usage(std::ostream& out) {
    return out << "Usage: native_parallel_benchmark [--resolution WIDTH HEIGHT] "
                  "[--duration SECONDS] [--requests COUNT]\n"
                  "Defaults: 224 224, 10 seconds per scenario, 4 requests per device.\n";
}

Options parse(int argc, char** argv) {
    Options options;
    for (int i = 1; i < argc; ++i) {
        const std::string flag = argv[i];
        const auto take = [&]() -> std::string {
            if (++i == argc) {
                throw std::invalid_argument("Missing value for " + flag);
            }
            return argv[i];
        };
        const auto integer = [&]() {
            const auto value = take();
            std::size_t parsed;
            const auto number = std::stoi(value, &parsed);
            if (parsed != value.size()) {
                throw std::invalid_argument("Invalid integer for " + flag);
            }
            return number;
        };
        if (flag == "--resolution") {
            options.width = integer();
            options.height = integer();
        } else if (flag == "--duration") {
            const auto value = take();
            std::size_t parsed;
            options.duration = std::stod(value, &parsed);
            if (parsed != value.size()) {
                throw std::invalid_argument("Invalid duration.");
            }
        } else if (flag == "--requests") {
            options.requests = integer();
        } else {
            throw std::invalid_argument("Unknown option: " + flag);
        }
    }
    if (!((options.width == 224 && options.height == 224) ||
          (options.width == 1024 && options.height == 576))) {
        throw std::invalid_argument("Published IR supports --resolution 224 224 or 1024 576.");
    }
    if (!(options.duration >= 0.1 && options.duration <= 3600)) {
        throw std::invalid_argument("--duration must be between 0.1 and 3600 seconds.");
    }
    if (options.requests < 1 || options.requests > static_cast<int>(max_requests)) {
        throw std::invalid_argument("--requests must be between 1 and 16.");
    }
    return options;
}

struct Metrics {
    std::uint64_t completed = 0;
    std::uint64_t overflow = 0;
    double throughput = 0;
    double mean_ms = 0;
    std::array<std::optional<double>, 3> percentiles;
};

class LatencyStats {
public:
    void record(Clock::duration latency) {
        const auto index = std::min<std::size_t>(latency / bin_width, latency_bins);
        ++bins_[index];
        ++completed_;
        total_ += latency;
    }

    Metrics summarize(Clock::duration elapsed) const {
        if (completed_ == 0) {
            throw std::runtime_error("No valid completions within the measurement window.");
        }
        Metrics metrics;
        metrics.completed = completed_;
        metrics.overflow = bins_.back();
        metrics.throughput = completed_ / std::chrono::duration<double>(elapsed).count();
        metrics.mean_ms = std::chrono::duration<double, std::milli>(total_).count() / completed_;
        constexpr std::array<int, 3> percentiles{50, 95, 99};
        std::size_t index = 0;
        std::uint64_t cumulative = bins_[0];
        for (std::size_t i = 0; i < percentiles.size(); ++i) {
            const auto rank = (completed_ * percentiles[i] + 99) / 100;
            while (cumulative < rank) {
                cumulative += bins_[++index];
            }
            if (index < latency_bins) {
                metrics.percentiles[i] = (index + 1) * 0.1;
            }
        }
        return metrics;
    }

private:
    std::vector<std::uint64_t> bins_ = std::vector<std::uint64_t>(latency_bins + 1);
    std::uint64_t completed_ = 0;
    Clock::duration total_{};
};

void validate_output(const ov::Tensor& output) {
    if (output.get_element_type() != ov::element::f16 || output.get_shape() != ov::Shape{1, 48}) {
        throw std::runtime_error("Warm-up produced an unexpected output shape or type.");
    }
    const auto* values = output.data<ov::float16>();
    float minimum = std::numeric_limits<float>::infinity();
    float maximum = 0;
    for (std::size_t i = 0; i < output.get_size(); ++i) {
        const float value = values[i];
        if (!std::isfinite(value) || value < 0) {
            throw std::runtime_error("Warm-up produced an invalid output value.");
        }
        minimum = std::min(minimum, value);
        maximum = std::max(maximum, value);
    }
    if (minimum == maximum) {
        throw std::runtime_error("Warm-up produced a constant output.");
    }
}

// One producer and a fixed FIFO of idle request indices per device.
class RequestPool {
public:
    RequestPool(ov::CompiledModel& compiled, const ov::Tensor& inputs, std::size_t count)
        : input_(ov::element::f16, inputs.get_shape()), idle_count_(count) {
        std::memcpy(input_.data(), inputs.data(), inputs.get_byte_size());
        slots_.reserve(count);
        for (std::size_t i = 0; i < count; ++i) {
            idle_[i] = i;
            slots_.push_back({compiled.create_infer_request(), {}});
            slots_.back().request.set_callback([this, i](std::exception_ptr error) {
                completed(i, error);
            });
        }
    }

    // The preceding phase has drained all requests before changing these fields.
    void configure(LatencyStats* stats, Time deadline) {
        std::lock_guard lock(mutex_);
        stats_ = stats;
        deadline_ = deadline;
    }

    bool submit(Time deadline, const std::atomic<bool>& stop, std::optional<Time>& first) {
        std::unique_lock lock(mutex_);
        while (idle_count_ == 0 && !callback_error_ && !interrupted && !stop) {
            if (Clock::now() >= deadline) {
                return false;
            }
            ready_.wait_until(lock, std::min(deadline, Clock::now() + 50ms));
        }
        if (callback_error_) {
            std::rethrow_exception(callback_error_);
        }
        const auto submitted = Clock::now();
        if (interrupted || stop || submitted >= deadline) {
            return false;
        }
        const auto index = idle_[idle_head_];
        idle_head_ = (idle_head_ + 1) % slots_.size();
        --idle_count_;
        slots_[index].submitted = submitted;
        lock.unlock();

        // Both benchmarks bind the existing host tensor on each submission.
        auto& request = slots_[index].request;
        request.set_input_tensor(input_);
        request.start_async();
        if (!first) {
            first = submitted;
        }
        return true;
    }

    template <typename Submit>
    void run_and_drain(Submit produce) {
        std::exception_ptr failure;
        try {
            produce();
        } catch (...) {
            failure = std::current_exception();
        }
        for (auto& slot : slots_) {
            try {
                slot.request.wait();
            } catch (...) {
                if (!failure) {
                    failure = std::current_exception();
                }
            }
        }
        std::lock_guard lock(mutex_);
        if (failure || callback_error_) {
            std::rethrow_exception(failure ? failure : callback_error_);
        }
    }

    std::size_t size() const {
        return slots_.size();
    }

private:
    struct Slot {
        ov::InferRequest request;
        Time submitted;
    };

    void completed(std::size_t index, std::exception_ptr error) {
        const auto finished = Clock::now();
        std::lock_guard lock(mutex_);
        if (!error && stats_ == nullptr) {
            try {
                validate_output(slots_[index].request.get_output_tensor());
            } catch (...) {
                error = std::current_exception();
            }
        }
        if (error && !callback_error_) {
            callback_error_ = error;
        } else if (!error && stats_ && finished < deadline_) {
            stats_->record(finished - slots_[index].submitted);
        }
        idle_[(idle_head_ + idle_count_) % slots_.size()] = index;
        ++idle_count_;
        ready_.notify_one();
    }

    // Destroy OpenVINO requests before the callback state they reference.
    ov::Tensor input_;
    std::mutex mutex_;
    std::condition_variable ready_;
    std::array<std::size_t, max_requests> idle_{};
    std::size_t idle_head_ = 0;
    std::size_t idle_count_;
    std::exception_ptr callback_error_;
    LatencyStats* stats_ = nullptr;
    Time deadline_{};
    std::vector<Slot> slots_;
};

struct Device {
    std::string name;
    std::string full_name;
    double compilation_seconds = 0;
    ov::CompiledModel compiled;
    std::vector<std::string> execution_devices;
    RequestPool pool;

    Device(ov::Core& core, const std::shared_ptr<ov::Model>& model,
           const ov::Tensor& inputs, const std::string& target, unsigned int requests)
        : name(target), full_name(core.get_property(target, ov::device::full_name)),
          compiled(compile(core, model, requests)),
          execution_devices(compiled.get_property(ov::execution_devices)),
          pool(verified_model(), inputs, requests) {}

private:
    ov::CompiledModel compile(ov::Core& core, const std::shared_ptr<ov::Model>& model, unsigned int requests) {
        const auto start = Clock::now();
        auto result = core.compile_model(model, name, ov::hint::performance_mode(ov::hint::PerformanceMode::THROUGHPUT),
                                         ov::hint::num_requests(requests));
        compilation_seconds = std::chrono::duration<double>(Clock::now() - start).count();
        return result;
    }

    ov::CompiledModel& verified_model() {
        const auto matches = [&](const std::string& device) {
            return device == name || device.rfind(name + ".", 0) == 0;
        };
        if (execution_devices.empty() || !std::all_of(execution_devices.begin(), execution_devices.end(), matches)) {
            throw std::runtime_error(name + " compiled for an unexpected execution device.");
        }
        return compiled;
    }
};

class StartBarrier {
public:
    explicit StartBarrier(std::size_t participants) : remaining_(participants) {}

    Time arrive() {
        std::unique_lock lock(mutex_);
        if (--remaining_ == 0) {
            start = Clock::now();
            ready_.notify_all();
        } else {
            ready_.wait(lock, [&] { return remaining_ == 0 || cancelled_; });
        }
        if (cancelled_) {
            throw std::runtime_error("Measurement start was cancelled.");
        }
        return start;
    }

    void cancel() {
        std::lock_guard lock(mutex_);
        cancelled_ = true;
        ready_.notify_all();
    }

private:
    std::size_t remaining_;
    std::mutex mutex_;
    std::condition_variable ready_;
    Time start{};
    bool cancelled_ = false;
};

struct Measurement {
    std::size_t warmup_requests;
    double warmup_seconds;
    double first_submission_offset_ms;
    std::uint64_t completed_during_drain;
    Metrics metrics;
};

using Scenario = std::map<std::string, Measurement>;

Scenario measure(const std::vector<Device*>& devices, Clock::duration window) {
    std::atomic<bool> stop{false};
    std::vector<double> warmup;
    warmup.reserve(devices.size());
    for (auto* device : devices) {
        auto& pool = device->pool;
        pool.configure(nullptr, Time::max());
        const auto start = Clock::now();
        std::optional<Time> first;
        pool.run_and_drain([&] {
            for (std::size_t i = 0; i < 3 * pool.size(); ++i) {
                if (!pool.submit(Time::max(), stop, first)) {
                    break;
                }
            }
        });
        if (interrupted) {
            throw Interrupted{};
        }
        warmup.push_back(std::chrono::duration<double>(Clock::now() - start).count());
    }

    StartBarrier barrier(devices.size());
    std::vector<std::future<Measurement>> workers;
    workers.reserve(devices.size());
    try {
        for (std::size_t i = 0; i < devices.size(); ++i) {
            workers.push_back(std::async(std::launch::async, [&, i] {
                try {
                    LatencyStats stats;
                    auto& pool = devices[i]->pool;
                    const auto start = barrier.arrive();
                    pool.configure(&stats, start + window);
                    std::uint64_t submitted = 0;
                    std::optional<Time> first;
                    pool.run_and_drain([&] {
                        while (pool.submit(start + window, stop, first)) {
                            ++submitted;
                        }
                    });
                    if (interrupted) {
                        throw Interrupted{};
                    }
                    const auto metrics = stats.summarize(window);
                    return Measurement{
                        3 * pool.size(), warmup[i], std::chrono::duration<double, std::milli>(*first - start).count(),
                        submitted - metrics.completed, metrics,
                    };
                } catch (...) {
                    stop = true;
                    barrier.cancel();
                    throw;
                }
            }));
        }
    } catch (...) {
        stop = true;
        barrier.cancel();
        throw;
    }
    Scenario scenario;
    for (std::size_t i = 0; i < devices.size(); ++i) {
        scenario.emplace(devices[i]->name, workers[i].get());
    }
    return scenario;
}

void write_device(std::ostream& out, const Device& device) {
    out << "    ";
    json_string(out, device.name);
    out << ": {\"full_name\": ";
    json_string(out, device.full_name);
    out << ", \"compilation_seconds\": " << device.compilation_seconds << ", \"execution_devices\": [";
    const char* separator = "";
    for (const auto& execution_device : device.execution_devices) {
        out << separator;
        json_string(out, execution_device);
        separator = ", ";
    }
    out << "]}";
}

void write_scenario(std::ostream& out, const std::string& name, const Scenario& scenario, double seconds) {
    out << "    ";
    json_string(out, name);
    out << ": {\n      \"devices\": {\n";
    const char* separator = "";
    for (const auto& [device, sample] : scenario) {
        const auto& stats = sample.metrics;
        out << separator << "        ";
        json_string(out, device);
        out << ": {\n          \"warmup_requests\": " << sample.warmup_requests
            << ",\n          \"warmup_seconds\": " << sample.warmup_seconds
            << ",\n          \"first_submission_offset_ms\": " << sample.first_submission_offset_ms
            << ",\n          \"completed_during_drain\": " << sample.completed_during_drain
            << ",\n          \"elapsed_seconds\": " << seconds
            << ",\n          \"completed_requests\": " << stats.completed
            << ",\n          \"throughput_requests_per_second\": " << stats.throughput
            << ",\n          \"mean_latency_ms\": " << stats.mean_ms;
        constexpr std::array<int, 3> percentiles{50, 95, 99};
        for (std::size_t i = 0; i < percentiles.size(); ++i) {
            out << ",\n          \"p" << percentiles[i] << "_latency_ms\": ";
            json_number(out, stats.percentiles[i]);
        }
        out << ",\n          \"latency_histogram_bin_ms\": 0.1"
            << ",\n          \"latency_samples_at_or_above_10s\": " << stats.overflow << "\n        }";
        separator = ",\n";
    }
    out << "\n      }\n    }";
}

void write_degradation(std::ostream& out, const std::string& device, const Metrics& alone, const Metrics& together) {
    const double throughput_decrease = 100 * (1 - together.throughput / alone.throughput);
    const double mean_increase = 100 * (together.mean_ms / alone.mean_ms - 1);
    std::optional<double> p95_increase;
    if (alone.percentiles[1] && together.percentiles[1]) {
        p95_increase = 100 * (*together.percentiles[1] / *alone.percentiles[1] - 1);
    }
    out << "    ";
    json_string(out, device);
    out << ": {\"throughput_decrease_percent\": " << throughput_decrease
        << ", \"mean_latency_increase_percent\": " << mean_increase << ", \"p95_latency_increase_percent\": ";
    json_number(out, p95_increase);
    out << "}";
    std::cout << device << " | throughput decrease " << throughput_decrease
              << "% | mean latency increase " << mean_increase << "% | p95 latency increase ";
    if (p95_increase) {
        std::cout << *p95_increase << "%\n";
    } else {
        std::cout << "n/a\n";
    }
}

void run(const Options& options) {
    const auto started = std::chrono::system_clock::now();
    const auto window = std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(options.duration));
    const auto seconds = std::chrono::duration<double>(window).count();
    const std::uint16_t endian_check = 1;
    if (*reinterpret_cast<const unsigned char*>(&endian_check) != 1) {
        throw std::runtime_error("The published FP16 fixtures require a little-endian host.");
    }
    const auto directory = fs::path("artifacts/benchmark_model") /
                           (std::to_string(options.width) + "x" + std::to_string(options.height));
    const ov::Shape shape{1, 3, static_cast<std::size_t>(options.height), static_cast<std::size_t>(options.width)};
    ov::Core core;
    auto model = core.read_model(directory / "model.xml", directory / "model.bin");
    if (model->inputs().size() != 1 || model->outputs().size() != 1 ||
        model->input().get_element_type() != ov::element::f16 || model->input().get_shape() != shape ||
        model->output().get_element_type() != ov::element::f16 || model->output().get_shape() != ov::Shape{1, 48}) {
        throw std::runtime_error("Unexpected shape or data type in the published FP16 model.");
    }
    const auto inputs = neurobridge::read_fp16(directory / "input.fp16", shape);
    std::cout << "Compiling GPU and NPU models..." << std::endl;
    Device gpu(core, model, inputs, "GPU", options.requests);
    Device npu(core, model, inputs, "NPU", options.requests);
    const auto run_scenario = [&](const std::string& title, const std::vector<Device*>& devices) {
        std::cout << "Measuring " << title << " for " << seconds << " s..." << std::endl;
        return measure(devices, window);
    };
    const auto gpu_only = run_scenario("GPU", {&gpu});
    const auto npu_only = run_scenario("NPU", {&npu});
    const auto parallel = run_scenario("GPU + NPU", {&gpu, &npu});
    if (interrupted) {
        throw Interrupted{};
    }

    std::ostringstream json;
    json << std::setprecision(std::numeric_limits<double>::max_digits10) << "{\n  \"started_at_utc\": ";
    json_string(json, neurobridge::utc_timestamp("%Y-%m-%dT%H:%M:%S", started));
    json << ",\n  \"openvino\": ";
    json_string(json, ov::get_openvino_version().buildNumber);
    json << ",\n  \"implementation\": \"cpp\",\n  \"build_type\": ";
    json_string(json, NEUROBRIDGE_BUILD_TYPE);
    json << ",\n  \"workload\": \"synthetic_fp16_cnn\",\n  \"model_source\": \"published_ir\","
         << "\n  \"model_element_type\": \"FP16\",\n  \"input_shape_nchw\": [1, 3, "
         << options.height << ", " << options.width << "],\n  \"model_manifest\": \"artifacts/benchmark_model/manifest.json\","
         << "\n  \"concurrent_requests_per_device\": " << options.requests
         << ",\n  \"measurement_window_seconds\": " << options.duration
         << ",\n  \"performance_hint\": \"THROUGHPUT\",\n  \"performance_hint_num_requests\": " << options.requests << ","
         << "\n  \"throughput_definition\": \"Completion callbacks within the common window divided by window seconds.\","
         << "\n  \"latency_definition\": \"Host time from submission after a slot is idle to a callback within the window.\","
         << "\n  \"device_metadata\": {\n";
    write_device(json, gpu);
    json << ",\n";
    write_device(json, npu);
    json << "\n  },\n  \"scenarios\": {\n";
    write_scenario(json, "gpu_only", gpu_only, seconds);
    json << ",\n";
    write_scenario(json, "npu_only", npu_only, seconds);
    json << ",\n";
    write_scenario(json, "gpu_and_npu", parallel, seconds);
    json << "\n  },\n  \"degradation_vs_device_only\": {\n";
    write_degradation(json, "GPU", gpu_only.at("GPU").metrics, parallel.at("GPU").metrics);
    json << ",\n";
    write_degradation(json, "NPU", npu_only.at("NPU").metrics, parallel.at("NPU").metrics);
    json << "\n  }\n}\n";
    for (const auto& [name, scenario] : {
             std::pair{"GPU only", &gpu_only}, std::pair{"NPU only", &npu_only}, std::pair{"Concurrent", &parallel}}) {
        for (const auto& [device, sample] : *scenario) {
            std::cout << name << ' ' << device << " | " << sample.metrics.throughput << " req/s | mean "
                      << sample.metrics.mean_ms << " ms | p50/p95/p99";
            for (auto percentile : sample.metrics.percentiles) {
                std::cout << ' ';
                json_number(std::cout, percentile);
            }
            std::cout << " ms\n";
        }
    }
    fs::create_directories("results");
    const auto path = fs::path("results") /
                      ("native_parallel_" + neurobridge::utc_timestamp("%Y%m%dT%H%M%S", started) + ".json");
    neurobridge::save_result(path, json.str());
    std::cout << "Saved: " << path.generic_string() << '\n';
}

}  // namespace

int main(int argc, char** argv) {
    if (argc == 2 && std::string(argv[1]) == "--help") {
        usage(std::cout);
        return 0;
    }
    std::signal(SIGINT, on_interrupt);
    try {
        run(parse(argc, argv));
        return 0;
    } catch (const Interrupted&) {
        std::cerr << "Interrupted after draining in-flight requests.\n";
        return 130;
    } catch (const std::exception& error) {
        std::cerr << "Native benchmark failed: " << error.what() << '\n';
        return 1;
    }
}
