#pragma once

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

// Both import APIs address byte zero. Keep the entire allocation one dense tensor.
constexpr UINT64 page = D3D12_DEFAULT_RESOURCE_PLACEMENT_ALIGNMENT;
constexpr UINT64 payload = 32768 * sizeof(ov::float16);
static_assert(payload == page);

D3D12_RESOURCE_DESC placed_desc(UINT64 bytes = payload) {
    D3D12_RESOURCE_DESC desc{};
    desc.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER;
    desc.Alignment = page;
    desc.Width = bytes;
    desc.Height = desc.DepthOrArraySize = desc.MipLevels = desc.SampleDesc.Count = 1;
    desc.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    desc.Flags = D3D12_RESOURCE_FLAG_ALLOW_CROSS_ADAPTER | D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
    return desc;
}

void validate_layout(const D3D12_RESOURCE_DESC& d, UINT64 offset, UINT64 size, UINT64 alignment, UINT64 bytes = payload) {
    const auto expected = placed_desc(bytes);
    if (offset != 0 || size != ((bytes + page - 1) / page) * page || alignment != page || d.Alignment != page ||
        d.Width != bytes || d.Dimension != expected.Dimension || d.Layout != expected.Layout ||
        d.Flags != expected.Flags || d.Format != DXGI_FORMAT_UNKNOWN || d.Height != 1 ||
        d.DepthOrArraySize != 1 || d.MipLevels != 1 || d.SampleDesc.Count != 1 || d.SampleDesc.Quality)
        throw std::runtime_error("Incompatible heap allocation, offset or placed buffer layout");
}

void allocate_heap(D3DResource& r, UINT64 bytes = payload) {
    const auto desc = placed_desc(bytes);
    const auto info = r.device->GetResourceAllocationInfo(0, 1, &desc);
    validate_layout(desc, 0, info.SizeInBytes, info.Alignment, bytes);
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
    validate_layout(r.buffer->GetDesc(), 0, actual.SizeInBytes, actual.Alignment, bytes);
    require_success(r.device->CreateSharedHandle(r.heap.Get(), nullptr, GENERIC_ALL, nullptr, &r.handle.value),
                    "CreateSharedHandle(heap)");
}

}  // namespace
