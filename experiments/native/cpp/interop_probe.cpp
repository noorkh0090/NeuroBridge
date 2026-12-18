#include "benchmark_io.hpp"

#include <Windows.h>
#include <d3d12.h>
#include <dxgi1_4.h>
#include <wrl/client.h>

#include <openvino/core/type/float16.hpp>
#include <openvino/opsets/opset13.hpp>
#include <openvino/runtime/intel_gpu/remote_properties.hpp>
#include <openvino/runtime/intel_npu/level_zero/level_zero.hpp>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <iostream>
#include <memory>
#include <numeric>
#include <vector>

namespace {

namespace gpu_api = ov::intel_gpu;
namespace npu_api = ov::intel_npu;
namespace fs = std::filesystem;
using Microsoft::WRL::ComPtr;
using Clock = std::chrono::steady_clock;
using neurobridge::json_string;
const auto fp16 = ov::element::f16;
constexpr int warmups = 3;
constexpr int samples = 24;

struct Capability {
    std::string name;
    std::string status;
    std::string detail;
};

using Capabilities = std::vector<Capability>;

template <typename Probe>
bool check_capability(Capabilities& capabilities, const std::string& name, Probe probe) {
    try {
        capabilities.push_back({name, "supported", probe()});
        return true;
    } catch (const std::exception& error) {
        capabilities.push_back({name, "unsupported", error.what()});
        return false;
    }
}

std::string properties(const ov::AnyMap& params) {
    std::string description;
    for (const auto& [name, value] : params) {
        if (!description.empty()) {
            description += ", ";
        }
        description += name;
        if (name == "CONTEXT_TYPE" || name == "SHARED_MEM_TYPE" || name == "MEM_TYPE" || name == "TENSOR_TYPE") {
            description += "=" + value.as<std::string>();
        }
    }
    return description;
}

template <typename Function>
double time_ms(Function operation) {
    const auto started = Clock::now();
    operation();
    return std::chrono::duration<double, std::milli>(Clock::now() - started).count();
}

std::shared_ptr<ov::Model> add_one(const ov::Shape& shape) {
    using namespace ov::opset13;
    auto input = std::make_shared<Parameter>(fp16, shape);
    auto one = Constant::create(fp16, ov::Shape{}, {1.0f});
    auto output = std::make_shared<Add>(input, one);
    return std::make_shared<ov::Model>(ov::OutputVector{output}, ov::ParameterVector{input}, "fp16_add_one");
}

struct Compiled {
    ov::CompiledModel model;
    std::vector<std::string> devices;
    double compilation_ms;
};

Compiled compile(ov::Core& core, const std::shared_ptr<ov::Model>& model, const ov::RemoteContext& context,
                 const std::string& target) {
    Compiled result;
    result.compilation_ms = time_ms([&] {
        result.model = core.compile_model(model, context, ov::hint::performance_mode(ov::hint::PerformanceMode::LATENCY));
    });
    result.devices = result.model.get_property(ov::execution_devices);
    if (result.devices.empty() || !std::all_of(result.devices.begin(), result.devices.end(), [&](const auto& device) {
            return device == target || device.rfind(target + ".", 0) == 0;
        })) {
        throw std::runtime_error("Compiled model did not report the requested " + target + " execution device.");
    }
    return result;
}

float pattern(std::size_t index, int iteration) {
    return static_cast<float>(static_cast<int>((index + 11 * iteration) % 251) - 125);
}

void fill(ov::float16* data, std::size_t elements, int iteration) {
    for (std::size_t i = 0; i < elements; ++i) {
        data[i] = ov::float16(pattern(i, iteration));
    }
}

void verify(const ov::Tensor& tensor, const ov::Shape& shape, int iteration, int increment) {
    if (tensor.get_element_type() != fp16 || tensor.get_shape() != shape) {
        throw std::runtime_error("Unexpected FP16 output shape or type.");
    }
    const auto* data = tensor.data<ov::float16>();
    for (std::size_t i = 0; i < tensor.get_size(); ++i) {
        if (static_cast<float>(data[i]) != pattern(i, iteration) + increment) {
            throw std::runtime_error("FP16 integrity check failed at element " + std::to_string(i) +
                                     " for increment " + std::to_string(increment) + ".");
        }
    }
}

void require_success(HRESULT status, const char* operation) {
    if (FAILED(status)) {
        std::ostringstream message;
        message << operation << " failed with HRESULT 0x" << std::hex << static_cast<unsigned long>(status);
        throw std::runtime_error(message.str());
    }
}

struct WindowsHandle {
    HANDLE value = nullptr;
    WindowsHandle() = default;
    WindowsHandle(const WindowsHandle&) = delete;
    WindowsHandle& operator=(const WindowsHandle&) = delete;
    ~WindowsHandle() {
        if (value) {
            CloseHandle(value);
        }
    }
};

struct D3DResource {
    ComPtr<ID3D12Device> device;
    ComPtr<ID3D12Heap> heap;
    ComPtr<ID3D12Resource> buffer;
    WindowsHandle handle;
};

void create_matching_device(ov::Core& core, const ov::RemoteContext& gpu, D3DResource& resource) {
    const auto ov_luid = core.get_property(gpu.get_device_name(), ov::device::luid);
    LUID luid{};
    static_assert(sizeof(luid) == ov::device::LUID::MAX_LUID_SIZE);
    std::memcpy(&luid, ov_luid.luid.data(), sizeof(luid));
    ComPtr<IDXGIFactory4> factory;
    require_success(CreateDXGIFactory1(IID_PPV_ARGS(&factory)), "CreateDXGIFactory1");
    ComPtr<IDXGIAdapter1> adapter;
    require_success(factory->EnumAdapterByLuid(luid, IID_PPV_ARGS(&adapter)), "EnumAdapterByLuid");
    require_success(D3D12CreateDevice(adapter.Get(), D3D_FEATURE_LEVEL_11_0, IID_PPV_ARGS(&resource.device)),
                    "D3D12CreateDevice");
    const auto actual = resource.device->GetAdapterLuid();
    if ((!luid.LowPart && !luid.HighPart) || actual.LowPart != luid.LowPart || actual.HighPart != luid.HighPart)
        throw std::runtime_error("D3D12 and OpenVINO GPU adapter LUID mismatch or missing LUID");
}

std::string allocate_shared_buffer(ov::Core& core, const ov::RemoteContext& gpu, D3DResource& resource,
                                   std::size_t bytes) {
    create_matching_device(core, gpu, resource);
    D3D12_HEAP_PROPERTIES heap{};
    heap.Type = D3D12_HEAP_TYPE_DEFAULT;
    heap.CreationNodeMask = heap.VisibleNodeMask = 1;
    D3D12_RESOURCE_DESC desc{};
    desc.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER;
    desc.Width = bytes;
    desc.Height = desc.DepthOrArraySize = desc.MipLevels = 1;
    desc.SampleDesc.Count = 1;
    desc.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    require_success(resource.device->CreateCommittedResource(
                        &heap, D3D12_HEAP_FLAG_SHARED, &desc, D3D12_RESOURCE_STATE_COMMON, nullptr,
                        IID_PPV_ARGS(&resource.buffer)),
                    "CreateCommittedResource (shared default heap)");
    require_success(resource.device->CreateSharedHandle(resource.buffer.Get(), nullptr, GENERIC_ALL, nullptr,
                                                        &resource.handle.value),
                    "CreateSharedHandle");
    std::string report = "64 KiB default-heap resource and NT handle on the OpenVINO GPU's DXGI adapter.";
    D3D12_FEATURE_DATA_ARCHITECTURE1 architecture{};
    if (SUCCEEDED(resource.device->CheckFeatureSupport(D3D12_FEATURE_ARCHITECTURE1, &architecture,
                                                        sizeof(architecture)))) {
        report += architecture.UMA ? " UMA=true." : " UMA=false.";
        report += architecture.CacheCoherentUMA ? " CacheCoherentUMA=true." : " CacheCoherentUMA=false.";
    } else {
        report += " D3D12 UMA properties unavailable.";
    }
    return report;
}

void probe_dx12(ov::Core& core, ov::RemoteContext& gpu, npu_api::level_zero::ZeroContext& npu,
                Capabilities& capabilities) {
    const ov::Shape shape{1, 32768};
    D3DResource resource;
    const bool handle_available = check_capability(capabilities, "dx12_shared_nt_handle", [&] {
        return allocate_shared_buffer(core, gpu, resource, 65536);
    });
    ov::RemoteTensor gpu_buffer;
    ov::RemoteTensor npu_buffer;
    if (handle_available) {
        // These parameters are the installed ClContext SharedBufferHandle overload's public API.
        const auto gpu_imported = check_capability(capabilities, "dx12_nt_handle_gpu_import", [&] {
            gpu_buffer = gpu.create_tensor(fp16, shape, {{gpu_api::shared_mem_type.name(),
                gpu_api::SharedMemType::BUFFER_FROM_HANDLE}, {gpu_api::os_handle.name(), resource.handle.value}});
            return properties(gpu_buffer.get_params());
        });
        const auto npu_imported = check_capability(capabilities, "dx12_nt_handle_npu_import", [&] {
            npu_buffer = npu.create_tensor(fp16, shape, resource.handle.value,
                                           npu_api::MemType::SHARED_BUF, npu_api::TensorType::INPUT);
            return properties(npu_buffer.get_params());
        });
        if (gpu_imported && npu_imported) {
            check_capability(capabilities, "dx12_shared_buffer_gpu_write_npu_read", [&] {
                const auto model = add_one(shape);
                auto gpu_model = compile(core, model, gpu, "GPU");
                auto npu_model = compile(core, model, npu, "NPU");
                ov::Tensor input(fp16, shape);
                auto producer = gpu_model.model.create_infer_request();
                auto consumer = npu_model.model.create_infer_request();
                producer.set_input_tensor(input);
                producer.set_output_tensor(gpu_buffer);
                consumer.set_input_tensor(npu_buffer);
                for (int i = 0; i < 2; ++i) {
                    fill(input.data<ov::float16>(), input.get_size(), i);
                    producer.infer();
                    consumer.infer();
                    verify(consumer.get_output_tensor(), shape, i, 2);
                }
                return "GPU output and NPU input bound to the same external allocation. Two patterns passed "
                       "after synchronous producer completion. Internal copies were not measured.";
            });
            return;
        }
    } else {
        capabilities.push_back({"dx12_nt_handle_gpu_import", "unverified", "No D3D12 resource handle."});
        capabilities.push_back({"dx12_nt_handle_npu_import", "unverified", "No D3D12 resource handle."});
    }
    capabilities.push_back({"dx12_shared_buffer_gpu_write_npu_read", "unverified",
                            "Requires successful imports on both devices."});
}

void probe_cpu_va(ov::Core& core, ov::RemoteContext& gpu, npu_api::level_zero::ZeroContext& npu,
                  Capabilities& capabilities) {
    const ov::Shape shape{1, 32768};
    const auto release = [](void* pointer) { VirtualFree(pointer, 0, MEM_RELEASE); };
    std::unique_ptr<void, decltype(release)> memory(
        VirtualAlloc(nullptr, 65536, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE), release);
    if (!memory) {
        capabilities.push_back({"same_cpu_va_buffer", "unverified", "VirtualAlloc failed."});
        return;
    }
    auto* data = static_cast<ov::float16*>(memory.get());
    std::uninitialized_value_construct_n(data, 32768);
    fill(data, 32768, 0);
    ov::RemoteTensor gpu_buffer;
    ov::RemoteTensor npu_buffer;
    const bool gpu_imported = check_capability(capabilities, "cpu_va_gpu_import", [&] {
        gpu_buffer = gpu.create_tensor(fp16, shape, {{gpu_api::shared_mem_type.name(), gpu_api::SharedMemType::CPU_VA},
            {gpu_api::cpu_va.name(), memory.get()}, {gpu_api::cpu_va_size.name(), int64_t{65536}},
            {gpu_api::cpu_va_access.name(), gpu_api::AccessMode::READ}});
        return properties(gpu_buffer.get_params());
    });
    const bool npu_imported = check_capability(capabilities, "cpu_va_npu_import", [&] {
        npu_buffer = npu.create_tensor(fp16, shape, memory.get(), npu_api::MemType::CPU_VA, npu_api::TensorType::INPUT);
        return properties(npu_buffer.get_params());
    });
    if (gpu_imported && npu_imported) {
        check_capability(capabilities, "same_cpu_va_buffer", [&] {
            const auto model = add_one(shape);
            auto gpu_model = compile(core, model, gpu, "GPU");
            auto npu_model = compile(core, model, npu, "NPU");
            auto gpu_request = gpu_model.model.create_infer_request();
            auto npu_request = npu_model.model.create_infer_request();
            gpu_request.set_input_tensor(gpu_buffer);
            npu_request.set_input_tensor(npu_buffer);
            for (int i = 0; i < 2; ++i) {
                fill(data, 32768, i);
                gpu_request.infer();
                npu_request.infer();
                verify(gpu_request.get_output_tensor(), shape, i, 1);
                verify(npu_request.get_output_tensor(), shape, i, 1);
            }
            return "Both devices consumed two patterns from one host allocation. Host sharing only.";
        });
    } else {
        capabilities.push_back({"same_cpu_va_buffer", "unverified", "Requires successful imports on both devices."});
    }
}

const std::array<const char*, 8> metric_names{
    "gpu_infer_submit", "gpu_infer_wait", "gpu_inference_total", "gpu_to_host_copy",
    "host_to_npu_copy", "npu_infer_submit", "npu_infer_wait", "npu_inference_total",
};

void timing_json(std::ostream& out, std::vector<double> values) {
    std::sort(values.begin(), values.end());
    const auto percentile = [&](double fraction) {
        return values[static_cast<std::size_t>(std::ceil(fraction * values.size())) - 1];
    };
    out << "{\"samples\": " << values.size() << ", \"mean\": "
        << std::accumulate(values.begin(), values.end(), 0.0) / values.size()
        << ", \"p50\": " << percentile(0.5) << ", \"p95\": " << percentile(0.95)
        << ", \"min\": " << values.front() << ", \"max\": " << values.back() << '}';
}

std::array<double, 3> infer_timed(ov::InferRequest& request) {
    const auto start = Clock::now();
    request.start_async();
    const auto submitted = Clock::now();
    request.wait();
    const auto finished = Clock::now();
    using Milliseconds = std::chrono::duration<double, std::milli>;
    return {Milliseconds(submitted - start).count(), Milliseconds(finished - submitted).count(),
            Milliseconds(finished - start).count()};
}

std::string stage(ov::Core& core, ov::RemoteContext& gpu, npu_api::level_zero::ZeroContext& npu,
                  std::size_t width, std::size_t height) {
    const ov::Shape shape{1, 3, height, width};
    const auto model = add_one(shape);
    auto gpu_model = compile(core, model, gpu, "GPU");
    auto npu_model = compile(core, model, npu, "NPU");
    ov::Tensor source;
    ov::Tensor staging;
    ov::Tensor output;
    ov::RemoteTensor gpu_output;
    npu_api::level_zero::ZeroBufferTensor npu_input;
    const double allocation = time_ms([&] {
        source = ov::Tensor(fp16, shape);
        staging = ov::Tensor(fp16, shape);
        output = ov::Tensor(fp16, shape);
        gpu_output = gpu.create_tensor(fp16, shape);
        npu_input = npu.create_l0_host_tensor(fp16, shape, npu_api::TensorType::INPUT);
    });
    ov::InferRequest gpu_request;
    ov::InferRequest npu_request;
    const double setup = time_ms([&] {
        gpu_request = gpu_model.model.create_infer_request();
        gpu_request.set_input_tensor(source);
        gpu_request.set_output_tensor(gpu_output);
        npu_request = npu_model.model.create_infer_request();
        npu_request.set_input_tensor(npu_input);
        npu_request.set_output_tensor(output);
    });

    std::array<std::vector<double>, 8> timings;
    for (auto& metric : timings) {
        metric.reserve(samples);
    }
    for (int i = 0; i < warmups + samples; ++i) {
        fill(source.data<ov::float16>(), source.get_size(), i);
        const auto gpu_times = infer_timed(gpu_request);
        const double to_host = time_ms([&] { gpu_output.copy_to(staging); });
        const double to_npu = time_ms([&] { npu_input.copy_from(staging); });
        const auto npu_times = infer_timed(npu_request);
        verify(staging, shape, i, 1);
        verify(output, shape, i, 2);
        if (i >= warmups) {
            const std::array<double, 8> values{gpu_times[0], gpu_times[1], gpu_times[2], to_host, to_npu,
                                               npu_times[0], npu_times[1], npu_times[2]};
            for (std::size_t j = 0; j < values.size(); ++j) {
                timings[j].push_back(values[j]);
            }
        }
    }

    std::ostringstream out;
    out << std::setprecision(12) << "{\"status\": \"passed\", \"width\": " << width << ", \"height\": " << height
        << ", \"bytes_per_frame\": " << source.get_byte_size() << ", \"verified_frames\": " << warmups + samples
        << ", \"gpu_compilation_ms\": " << gpu_model.compilation_ms << ", \"npu_compilation_ms\": "
        << npu_model.compilation_ms << ", \"allocation_ms\": " << allocation << ", \"request_setup_ms\": " << setup;
    for (const auto& [name, devices] : {std::pair{"gpu_execution_devices", &gpu_model.devices},
                                        std::pair{"npu_execution_devices", &npu_model.devices}}) {
        out << ", \"" << name << "\": [";
        for (std::size_t i = 0; i < devices->size(); ++i) {
            if (i > 0) {
                out << ", ";
            }
            json_string(out, devices->at(i));
        }
        out << ']';
    }
    out << ", \"gpu_output_memory\": ";
    json_string(out, properties(gpu_output.get_params()));
    out << ", \"npu_input_memory\": ";
    json_string(out, properties(npu_input.get_params()));
    out << ", \"timings_ms\": {";
    for (std::size_t i = 0; i < timings.size(); ++i) {
        out << (i ? ", " : "") << '"' << metric_names[i] << "\": ";
        timing_json(out, timings[i]);
    }
    out << "}}";
    std::cout << width << 'x' << height << " passed (" << warmups + samples << " frames). Mean GPU -> host "
              << std::accumulate(timings[3].begin(), timings[3].end(), 0.0) / samples << " ms, host -> NPU "
              << std::accumulate(timings[4].begin(), timings[4].end(), 0.0) / samples << " ms.\n";
    return out.str();
}

// Both import APIs address byte zero. Keep the entire allocation one dense tensor.
constexpr UINT64 page = D3D12_DEFAULT_RESOURCE_PLACEMENT_ALIGNMENT;
constexpr UINT64 payload = 32768 * sizeof(ov::float16);
static_assert(payload == page);

D3D12_RESOURCE_DESC placed_desc() {
    D3D12_RESOURCE_DESC desc{};
    desc.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER;
    desc.Alignment = page;
    desc.Width = payload;
    desc.Height = desc.DepthOrArraySize = desc.MipLevels = desc.SampleDesc.Count = 1;
    desc.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    desc.Flags = D3D12_RESOURCE_FLAG_ALLOW_CROSS_ADAPTER | D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
    return desc;
}

void validate_layout(const D3D12_RESOURCE_DESC& d, UINT64 offset, UINT64 size, UINT64 alignment) {
    const auto expected = placed_desc();
    if (offset != 0 || size != payload || alignment != page || d.Alignment != page ||
        d.Width != payload || d.Dimension != expected.Dimension || d.Layout != expected.Layout ||
        d.Flags != expected.Flags || d.Format != DXGI_FORMAT_UNKNOWN || d.Height != 1 ||
        d.DepthOrArraySize != 1 || d.MipLevels != 1 || d.SampleDesc.Count != 1 || d.SampleDesc.Quality)
        throw std::runtime_error("Incompatible heap allocation, offset or placed buffer layout");
}

void allocate_heap(D3DResource& r) {
    const auto desc = placed_desc();
    const auto info = r.device->GetResourceAllocationInfo(0, 1, &desc);
    validate_layout(desc, 0, info.SizeInBytes, info.Alignment);
    D3D12_HEAP_DESC heap{};
    heap.SizeInBytes = info.SizeInBytes;
    heap.Alignment = info.Alignment;
    heap.Properties.Type = D3D12_HEAP_TYPE_CUSTOM;
    heap.Properties.CPUPageProperty = D3D12_CPU_PAGE_PROPERTY_NOT_AVAILABLE;
    heap.Properties.MemoryPoolPreference = D3D12_MEMORY_POOL_L0;
    heap.Properties.CreationNodeMask = heap.Properties.VisibleNodeMask = 1;
    heap.Flags = D3D12_HEAP_FLAG_SHARED_CROSS_ADAPTER | D3D12_HEAP_FLAG_SHARED;
    require_success(r.device->CreateHeap(&heap, IID_PPV_ARGS(&r.heap)), "CreateHeap");
    require_success(r.device->CreatePlacedResource(r.heap.Get(), 0, &desc, D3D12_RESOURCE_STATE_UNORDERED_ACCESS,
                                                  nullptr, IID_PPV_ARGS(&r.buffer)), "CreatePlacedResource");
    const auto actual = r.heap->GetDesc();
    validate_layout(r.buffer->GetDesc(), 0, actual.SizeInBytes, actual.Alignment);
    require_success(r.device->CreateSharedHandle(r.heap.Get(), nullptr, GENERIC_ALL, nullptr, &r.handle.value),
                    "CreateSharedHandle(heap)");
}

void self_test_heap(const ov::Shape& shape) {
    auto reject = [](auto operation) {
        try { operation(); } catch (const std::runtime_error&) { return; }
        throw std::runtime_error("Negative control escaped detection");
    };
    auto desc = placed_desc();
    validate_layout(desc, 0, payload, page);
    reject([&] { validate_layout(desc, 1, payload, page); });
    reject([&] { validate_layout(desc, 0, payload - 1, page); });
    reject([&] { validate_layout(desc, 0, payload, page / 2); });
    desc.Flags = D3D12_RESOURCE_FLAG_NONE;
    reject([&] { validate_layout(desc, 0, payload, page); });
    ov::Tensor output(fp16, shape);
    auto* data = output.data<ov::float16>();
    for (int i = 0; i < 8; ++i) {
        fill(data, output.get_size(), i);
        for (size_t k = 0; k < output.get_size(); ++k)
            data[k] = ov::float16(static_cast<float>(data[k]) + 2.f);
        verify(output, shape, i, 2);
        reject([&] { verify(output, shape, i + 1, 2); });
        data[output.get_size() - 1] = ov::float16(500.f);
        reject([&] { verify(output, shape, i, 2); });
    }
    // Exercise partial construction cleanup with a kernel event, no graphics device.
    const auto name = L"Local\\NeuroBridgeCleanup_" + std::to_wstring(GetCurrentProcessId());
    reject([&] {
        D3DResource partial;
        partial.handle.value = CreateEventW(nullptr, TRUE, FALSE, name.c_str());
        if (!partial.handle.value || GetLastError() == ERROR_ALREADY_EXISTS)
            throw std::logic_error("Handle fixture setup failed");
        throw std::runtime_error("Simulated import failure");
    });
    WindowsHandle observer;
    observer.value = OpenEventW(SYNCHRONIZE, FALSE, name.c_str());
    if (observer.value || GetLastError() != ERROR_FILE_NOT_FOUND)
        throw std::runtime_error("Partial construction leaked an NT handle");
}

// The parent checks the existing live safety guard before permitting each operation.
void admission() {
    std::cout << "ready" << std::endl;
    std::string response;
    if (!std::getline(std::cin, response) || response != "go") throw std::runtime_error("Admission stopped");
}

int heap_trial(const std::string& mode) {
    const ov::Shape shape{1, 32768};
    const bool shared = mode == "A1";
    std::ostringstream out;
    out << "{\"mode\":\"" << mode << "\",\"openvino\":";
    json_string(out, ov::get_openvino_version().buildNumber);
    out << ",\"physical_zero_copy\":\"unverified\",\"fp16_shape\":[1,32768],\"bytes\":" << payload;
    const char* stage = "software";
    int verified = 0;
    try {
        self_test_heap(shape);
        out << ",\"software_checks\":\"passed\"";
        if (mode != "software") {
            stage = "contexts";
            admission();
            ov::Core core;
            auto gpu = core.get_default_context("GPU");
            npu_api::level_zero::ZeroContext npu(core);
            const auto gpu_context = properties(gpu.get_params());
            const auto npu_context = properties(npu.get_params());
            const auto version = core.get_property("NPU", npu_api::driver_version);
            out << ",\"npu_driver\":" << version << ",\"gpu_context\":";
            json_string(out, gpu_context);
            out << ",\"npu_context\":";
            json_string(out, npu_context);
            stage = "compile GPU";
            admission();
            auto model = add_one(shape);
            auto gm = compile(core, model, gpu, "GPU");
            stage = "compile NPU";
            admission();
            auto nm = compile(core, model, npu, "NPU");
            out << ",\"gpu_device\":";
            json_string(out, gm.devices.front());
            out << ",\"npu_device\":";
            json_string(out, nm.devices.front());
            out << ",\"gpu_compile_ms\":" << gm.compilation_ms << ",\"npu_compile_ms\":" << nm.compilation_ms;
            // Reverse destruction: requests, imports, NT handle, placed resource, heap, device.
            D3DResource r;
            ov::Tensor source(fp16, shape), output(fp16, shape), staging;
            ov::RemoteTensor produced, consumed;
            stage = "adapter";
            admission();
            create_matching_device(core, gpu, r);
            out << ",\"gpu_luid_match\":true";
            stage = "allocation";
            if (shared) {
                allocate_heap(r);
                out << ",\"heap_handle_created\":true,\"offset\":0,\"alignment\":" << page;
                stage = "heap import";
                auto attempt = [&](const char* device, auto import_tensor) {
                    admission();
                    try {
                        import_tensor();
                        out << ",\"" << device << "_import\":true";
                        return true;
                    } catch (const ov::Exception& e) {
                        out << ",\"" << device << "_import\":false,\"" << device << "_error\":";
                        json_string(out, e.what());
                        return false;
                    }
                };
                const bool gpu_ok = attempt("gpu", [&] {
                    produced = gpu.create_tensor(fp16, shape, {{gpu_api::shared_mem_type.name(),
                        gpu_api::SharedMemType::BUFFER_FROM_HANDLE}, {gpu_api::os_handle.name(), r.handle.value}});
                });
                const bool npu_ok = attempt("npu", [&] {
                    consumed = npu.create_tensor(fp16, shape, r.handle.value, npu_api::MemType::SHARED_BUF,
                                                 npu_api::TensorType::INPUT);
                });
                if (!gpu_ok || !npu_ok) throw std::runtime_error("Dual import failed");
            } else {
                staging = ov::Tensor(fp16, shape);
                produced = gpu.create_tensor(fp16, shape);
                consumed = npu.create_l0_host_tensor(fp16, shape, npu_api::TensorType::INPUT);
            }
            stage = "layout";
            for (const auto* tensor : {&produced, &consumed}) {
                if (tensor->get_element_type() != fp16 || tensor->get_shape() != shape ||
                    tensor->get_byte_size() != payload || tensor->get_strides() != ov::Strides{payload, 2})
                    throw std::runtime_error("Unexpected FP16 remote tensor layout");
            }
            stage = "bind";
            auto producer = gm.model.create_infer_request();
            auto consumer = nm.model.create_infer_request();
            producer.set_input_tensor(source);
            producer.set_output_tensor(produced);
            consumer.set_input_tensor(consumed);
            consumer.set_output_tensor(output);
            std::vector<double> gpu_ms, npu_ms, copy_ms;
            for (int i = 0; i < 8; ++i) {
                fill(source.data<ov::float16>(), source.get_size(), i);
                stage = "GPU write";
                admission();
                const double write = time_ms([&] { producer.infer(); });
                if (!shared) {
                    stage = "staging";
                    const double copy = time_ms([&] { produced.copy_to(staging); consumed.copy_from(staging); });
                    verify(staging, shape, i, 1);
                    if (i >= 2) copy_ms.push_back(copy);
                }
                stage = "NPU read";
                admission();
                const double read = time_ms([&] { consumer.infer(); });
                stage = "verify";
                verify(output, shape, i, 2);
                ++verified;
                if (i >= 2) {
                    gpu_ms.push_back(write);
                    npu_ms.push_back(read);
                }
            }
            out << ",\"application_bridge_copies_per_pattern\":" << (shared ? 0 : 2) << ",\"gpu_ms\":";
            timing_json(out, gpu_ms);
            out << ",\"npu_ms\":";
            timing_json(out, npu_ms);
            out << ",\"staging_ms\":";
            if (shared) out << "null"; else timing_json(out, copy_ms);
        }
        std::cout << out.str() << ",\"verified_device_patterns\":" << verified << ",\"status\":\"passed\"}\n";
        return 0;
    } catch (const std::exception& e) {
        out << ",\"verified_device_patterns\":" << verified << ",\"status\":\"failed\",\"stage\":";
        json_string(out, stage);
        out << ",\"error\":";
        json_string(out, e.what());
        std::cout << out.str() << "}\n";
        return 1;
    }
}

}  // namespace

int main(int argc, char** argv) {
    if (argc != 1) {
        if (argc == 2 && std::string(argv[1]) == "--heap-self-test") return heap_trial("software");
        if (argc == 2 && std::string(argv[1]) == "--heap-staged") return heap_trial("A0");
        if (argc == 2 && std::string(argv[1]) == "--heap-shared") return heap_trial("A1");
        return 2;
    }
    try {
        const auto started = std::chrono::system_clock::now();
        ov::Core core;
        Capabilities capabilities;
        auto gpu = core.get_default_context("GPU");
        auto npu = npu_api::level_zero::ZeroContext(core);
        capabilities.push_back({"gpu_default_remote_context", "supported", gpu.get_device_name() + ": " + properties(gpu.get_params())});
        capabilities.push_back({"npu_default_remote_context", "supported", npu.get_device_name() + ": " + properties(npu.get_params())});
        probe_dx12(core, gpu, npu, capabilities);
        probe_cpu_va(core, gpu, npu, capabilities);
        capabilities.push_back({"d3d11_surfaces_gpu_usm_and_mapped_files", "unverified",
                                "Declared in the installed headers. Alternate allocations were not exercised."});
        capabilities.push_back({"d3d12_cross_adapter_heap", "unverified",
                                "The probe requested a shared committed buffer on the matching GPU adapter."});
        capabilities.push_back({"gpu_npu_zero_copy", "unverified", "The probe does not trace internal copies."});
        for (const auto& entry : capabilities) {
            std::cout << entry.name << ": " << entry.status << " - " << entry.detail << '\n';
        }

        std::ostringstream json;
        json << "{\n  \"started_at_utc\": ";
        json_string(json, neurobridge::utc_timestamp("%Y-%m-%dT%H:%M:%S", started));
        json << ",\n  \"openvino\": ";
        json_string(json, ov::get_openvino_version().buildNumber);
        json << ",\n  \"gpu_name\": ";
        json_string(json, core.get_property("GPU", ov::device::full_name));
        json << ",\n  \"npu_name\": ";
        json_string(json, core.get_property("NPU", ov::device::full_name));
        json << ",\n  \"npu_driver_version\": " << core.get_property("NPU", npu_api::driver_version)
             << ",\n  \"workload\": \"synthetic FP16 NCHW RGB elementwise add-one\","
             << "\n  \"warmup_frames_per_resolution\": " << warmups
             << ",\n  \"timed_frames_per_resolution\": " << samples << ",\n  \"capabilities\": [";
        const char* separator = "\n";
        for (const auto& entry : capabilities) {
            json << separator << "    {\"name\": ";
            json_string(json, entry.name);
            json << ", \"status\": ";
            json_string(json, entry.status);
            json << ", \"detail\": ";
            json_string(json, entry.detail);
            json << '}';
            separator = ",\n";
        }
        json << "\n  ],\n  \"host_staging\": [";
        separator = "\n";
        bool passed = true;
        for (const auto& [width, height] : {std::pair{640, 360}, std::pair{1280, 720}}) {
            json << separator << "    ";
            separator = ",\n";
            try {
                json << stage(core, gpu, npu, width, height);
            } catch (const std::exception& error) {
                std::cerr << width << 'x' << height << ": " << error.what() << '\n';
                json << "{\"status\": \"error\", \"width\": " << width << ", \"height\": " << height
                     << ", \"error\": ";
                json_string(json, error.what());
                json << '}';
                passed = false;
            }
        }
        json << "\n  ]\n}\n";
        fs::create_directories("results");
        const auto path = fs::path("results") /
            ("native_interop_" + neurobridge::utc_timestamp("%Y%m%dT%H%M%S", started) + ".json");
        neurobridge::save_result(path, json.str());
        std::cout << "Saved: " << path.generic_string() << '\n';
        return passed ? 0 : 1;
    } catch (const std::exception& error) {
        std::cerr << "Native interoperability probe failed: " << error.what() << '\n';
        return 1;
    }
}
