#include <atomic>
#include <chrono>
#include <cmath>
#include <d3d12.h>
#include <d3dcompiler.h>
#include <dxgi1_6.h>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <windows.h>
#include <wrl/client.h>

using Microsoft::WRL::ComPtr;
using Res = ComPtr<ID3D12Resource>;
using Blob = ComPtr<ID3DBlob>;
using Clock = std::chrono::steady_clock;
constexpr UINT W = 1920, H = 1080, X = W / 8, Y = H / 8, Frames = 10;
constexpr UINT Pixels = W * H * 4, Plane = 256 * Y;
constexpr auto RGBA = DXGI_FORMAT_R8G8B8A8_UNORM;
constexpr auto Rate = D3D12_RESOURCE_STATE_SHADING_RATE_SOURCE;
constexpr auto UAV = D3D12_RESOURCE_STATE_UNORDERED_ACCESS;
constexpr auto RT = D3D12_RESOURCE_STATE_RENDER_TARGET;
constexpr auto Src = D3D12_RESOURCE_STATE_COPY_SOURCE;
constexpr auto Dst = D3D12_RESOURCE_STATE_COPY_DEST;
static std::string error, info;
static std::atomic<bool> cancelled;
#define API extern "C" __declspec(dllexport)
#define CHECK(expr)                                                                                                    \
    do                                                                                                                 \
    {                                                                                                                  \
        HRESULT hresult = (expr);                                                                                      \
        if (FAILED(hresult))                                                                                           \
        {                                                                                                              \
            std::ostringstream msg;                                                                                    \
            msg << #expr << " HRESULT 0x" << std::hex << hresult;                                                      \
            throw std::runtime_error(msg.str());                                                                       \
        }                                                                                                              \
    } while (0)
#define FAIL                                                                                                           \
    catch (const std::exception &e)                                                                                    \
    {                                                                                                                  \
        error = e.what();                                                                                              \
        return error.c_str();                                                                                          \
    }

Blob shaders[6];
API const char *compile65(const wchar_t *scene, const wchar_t *contrast, const wchar_t *intel)
try
{
    const char *entries[] = {"geometry", "shade", "hudVS", "hudPS", "main", "main"};
    CHECK(D3DReadFileToBlob(intel, &shaders[5]));
    for (int i = 0; i < 5; i++)
    {
        Blob log;
        auto hr = D3DCompileFromFile(i < 4 ? scene : contrast, nullptr, D3D_COMPILE_STANDARD_FILE_INCLUDE, entries[i],
                                     i >= 4  ? "cs_5_1"
                                     : i % 2 ? "ps_5_1"
                                             : "vs_5_1",
                                     D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &shaders[i], &log);
        if (FAILED(hr) && log)
            throw std::runtime_error((char *)log->GetBufferPointer());
        CHECK(hr);
    }
    return nullptr;
}
FAIL

    D3D12_SHADER_BYTECODE
    code(int i)
{
    return {shaders[i]->GetBufferPointer(), shaders[i]->GetBufferSize()};
}

struct Lab
{
    ComPtr<ID3D12Device> device;
    ComPtr<ID3D12CommandQueue> queue;
    ComPtr<ID3D12GraphicsCommandList5> cmd;
    ComPtr<ID3D12CommandAllocator> alloc;
    ComPtr<ID3D12Fence> fence;
    ComPtr<ID3D12DescriptorHeap> views, rtv, dsv;
    ComPtr<ID3D12QueryHeap> timer, stats;
    ComPtr<ID3D12RootSignature> graphics, compute;
    ComPtr<ID3D12PipelineState> pso[4];
    Res color, depth, tex, mask, upload, readback, queries, oracle[Frames];
    UINT64 serial = 0, hz = 0, mapBytes = 0;
    bool pending = false;
    UINT stride = 0;
    HANDLE event = nullptr;

    ~Lab()
    {
        if (event)
            CloseHandle(event);
    }
    void begin()
    {
        CHECK(alloc->Reset());
        CHECK(cmd->Reset(alloc.Get(), nullptr));
    }
    double submit(Clock::time_point start)
    {
        CHECK(cmd->Close());
        ID3D12CommandList *lists[] = {cmd.Get()};
        pending = true;
        queue->ExecuteCommandLists(1, lists);
        CHECK(queue->Signal(fence.Get(), ++serial));
        auto cpu = std::chrono::duration<double, std::milli>(Clock::now() - start).count();
        CHECK(fence->SetEventOnCompletion(serial, event));
        if (WaitForSingleObject(event, 5000) != WAIT_OBJECT_0)
            throw std::runtime_error("D3D12 fence timeout");
        CHECK(device->GetDeviceRemovedReason());
        pending = false;
        return cpu;
    }
    void transition(ID3D12Resource *r, D3D12_RESOURCE_STATES from, D3D12_RESOURCE_STATES to)
    {
        D3D12_RESOURCE_BARRIER b{};
        b.Transition = {r, 0, from, to};
        cmd->ResourceBarrier(1, &b);
    }
    Res resource(UINT w, UINT h, DXGI_FORMAT fmt, D3D12_RESOURCE_FLAGS flags, D3D12_RESOURCE_STATES state,
                 D3D12_HEAP_TYPE heap = D3D12_HEAP_TYPE_DEFAULT)
    {
        D3D12_HEAP_PROPERTIES props{heap};
        D3D12_RESOURCE_DESC desc{};
        desc.Dimension = h ? D3D12_RESOURCE_DIMENSION_TEXTURE2D : D3D12_RESOURCE_DIMENSION_BUFFER;
        desc.Width = w;
        desc.Height = h ? h : 1;
        desc.Format = fmt;
        desc.DepthOrArraySize = desc.MipLevels = desc.SampleDesc.Count = 1;
        desc.Layout = h ? D3D12_TEXTURE_LAYOUT_UNKNOWN : D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
        desc.Flags = flags;
        Res result;
        CHECK(device->CreateCommittedResource(&props, D3D12_HEAP_FLAG_NONE, &desc, state, nullptr,
                                              IID_PPV_ARGS(&result)));
        if (fmt == DXGI_FORMAT_R8_UINT)
            mapBytes = device->GetResourceAllocationInfo(0, 1, &desc).SizeInBytes;
        return result;
    }
    void copy(Res &surface, Res &buffer, bool write, UINT offset = 0)
    {
        auto d = surface->GetDesc();
        D3D12_TEXTURE_COPY_LOCATION t{surface.Get(), D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX};
        D3D12_TEXTURE_COPY_LOCATION b{buffer.Get(), D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT};
        b.PlacedFootprint = {offset, {d.Format, UINT(d.Width), d.Height, 1, d.Width == X ? 256 : UINT(d.Width) * 4}};
        cmd->CopyTextureRegion(write ? &t : &b, 0, 0, 0, write ? &b : &t, nullptr);
    }

    void pipeline(bool cs)
    {
        D3D12_DESCRIPTOR_RANGE range{cs ? D3D12_DESCRIPTOR_RANGE_TYPE_UAV : D3D12_DESCRIPTOR_RANGE_TYPE_SRV,
                                     cs ? 4u : 1u, 0, 0, 0};
        D3D12_ROOT_PARAMETER p[2]{};
        p[0].ParameterType = D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;
        p[0].Constants = {0, 0, cs ? 13u : 3u};
        p[1].DescriptorTable = {1, &range};
        D3D12_STATIC_SAMPLER_DESC sampler{};
        sampler.Filter = D3D12_FILTER_MIN_MAG_MIP_LINEAR;
        sampler.AddressU = sampler.AddressV = sampler.AddressW = D3D12_TEXTURE_ADDRESS_MODE_WRAP;
        sampler.ComparisonFunc = D3D12_COMPARISON_FUNC_ALWAYS;
        sampler.MaxLOD = D3D12_FLOAT32_MAX;
        D3D12_ROOT_SIGNATURE_DESC desc{2, p, cs ? 0u : 1u, cs ? nullptr : &sampler};
        Blob blob;
        CHECK(D3D12SerializeRootSignature(&desc, D3D_ROOT_SIGNATURE_VERSION_1, &blob, nullptr));
        auto &sig = cs ? compute : graphics;
        CHECK(device->CreateRootSignature(0, blob->GetBufferPointer(), blob->GetBufferSize(), IID_PPV_ARGS(&sig)));
        for (int i = 0; i < 2; i++)
        {
            if (cs)
            {
                D3D12_COMPUTE_PIPELINE_STATE_DESC c{};
                c.pRootSignature = sig.Get();
                c.CS = code(4 + i);
                CHECK(device->CreateComputePipelineState(&c, IID_PPV_ARGS(&pso[2 + i])));
                continue;
            }
            D3D12_GRAPHICS_PIPELINE_STATE_DESC g{};
            g.pRootSignature = sig.Get();
            g.VS = code(i * 2);
            g.PS = code(i * 2 + 1);
            g.RasterizerState.FillMode = D3D12_FILL_MODE_SOLID;
            g.RasterizerState.CullMode = D3D12_CULL_MODE_NONE;
            g.RasterizerState.DepthClipEnable = TRUE;
            g.DepthStencilState.DepthEnable = !i;
            g.DepthStencilState.DepthFunc = D3D12_COMPARISON_FUNC_LESS;
            g.DepthStencilState.DepthWriteMask = D3D12_DEPTH_WRITE_MASK_ALL;
            g.BlendState.RenderTarget[0].RenderTargetWriteMask = D3D12_COLOR_WRITE_ENABLE_ALL;
            g.PrimitiveTopologyType = D3D12_PRIMITIVE_TOPOLOGY_TYPE_TRIANGLE;
            g.SampleMask = UINT_MAX;
            g.SampleDesc.Count = g.NumRenderTargets = 1;
            g.RTVFormats[0] = RGBA;
            g.DSVFormat = DXGI_FORMAT_D32_FLOAT;
            CHECK(device->CreateGraphicsPipelineState(&g, IID_PPV_ARGS(&pso[i])));
        }
    }

    void init()
    {
        ComPtr<IDXGIFactory4> factory;
        CHECK(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
        DXGI_ADAPTER_DESC1 a{};
        for (UINT i = 0; !device; i++)
        {
            ComPtr<IDXGIAdapter1> adapter;
            CHECK(factory->EnumAdapters1(i, &adapter));
            CHECK(adapter->GetDesc1(&a));
            if (a.VendorId == 0x8086 && !(a.Flags & DXGI_ADAPTER_FLAG_SOFTWARE))
                CHECK(D3D12CreateDevice(adapter.Get(), D3D_FEATURE_LEVEL_12_0, IID_PPV_ARGS(&device)));
        }
        D3D12_FEATURE_DATA_D3D12_OPTIONS6 caps{};
        CHECK(device->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS6, &caps, sizeof(caps)));
        D3D12_FEATURE_DATA_D3D12_OPTIONS10 extra{};
        auto ext = device->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS10, &extra, sizeof(extra));
        D3D12_COMMAND_QUEUE_DESC q{};
        CHECK(device->CreateCommandQueue(&q, IID_PPV_ARGS(&queue)));
        CHECK(queue->GetTimestampFrequency(&hz));
        char name[512]{};
        WideCharToMultiByte(CP_UTF8, 0, a.Description, -1, name, sizeof(name), nullptr, nullptr);
        std::ostringstream out;
        out << "{\"adapter\":\"" << name << "\",\"device_id\":" << a.DeviceId
            << ",\"luid_low\":" << a.AdapterLuid.LowPart << ",\"luid_high\":" << a.AdapterLuid.HighPart
            << ",\"timestamp_hz\":" << hz << ",\"tier\":" << int(caps.VariableShadingRateTier)
            << ",\"tile\":" << caps.ShadingRateImageTileSize
            << ",\"additional\":" << caps.AdditionalShadingRatesSupported
            << ",\"viewport_index\":" << caps.PerPrimitiveShadingRateSupportedWithViewportIndexing
            << ",\"sum_combiner\":"
            << (SUCCEEDED(ext) ? std::to_string(extra.VariableRateShadingSumCombinerSupported) : "null") << "}";
        info = out.str();
        if (!hz || caps.VariableShadingRateTier != D3D12_VARIABLE_SHADING_RATE_TIER_2 ||
            caps.ShadingRateImageTileSize != 8)
            throw std::runtime_error("Requires Tier 2 with 8px tiles and timestamps");
        CHECK(device->CreateCommandAllocator(q.Type, IID_PPV_ARGS(&alloc)));
        CHECK(device->CreateCommandList(0, q.Type, alloc.Get(), nullptr, IID_PPV_ARGS(&cmd)));
        CHECK(device->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&fence)));
        event = CreateEvent(nullptr, FALSE, FALSE, nullptr);
        if (!event)
            throw std::runtime_error("Fence event creation failed");
        D3D12_QUERY_HEAP_DESC query{D3D12_QUERY_HEAP_TYPE_TIMESTAMP, 5};
        CHECK(device->CreateQueryHeap(&query, IID_PPV_ARGS(&timer)));
        query = {D3D12_QUERY_HEAP_TYPE_PIPELINE_STATISTICS, 1};
        CHECK(device->CreateQueryHeap(&query, IID_PPV_ARGS(&stats)));
        D3D12_DESCRIPTOR_HEAP_DESC heap{D3D12_DESCRIPTOR_HEAP_TYPE_RTV, 1};
        CHECK(device->CreateDescriptorHeap(&heap, IID_PPV_ARGS(&rtv)));
        heap.Type = D3D12_DESCRIPTOR_HEAP_TYPE_DSV;
        CHECK(device->CreateDescriptorHeap(&heap, IID_PPV_ARGS(&dsv)));
        heap = {D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV, 5, D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE};
        CHECK(device->CreateDescriptorHeap(&heap, IID_PPV_ARGS(&views)));
        stride = device->GetDescriptorHandleIncrementSize(heap.Type);
        color = resource(W, H, RGBA,
                         D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET | D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS, RT);
        depth = resource(W, H, DXGI_FORMAT_D32_FLOAT, D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL,
                         D3D12_RESOURCE_STATE_DEPTH_WRITE);
        tex = resource(256, 256, RGBA, D3D12_RESOURCE_FLAG_NONE, Dst);
        mask = resource(X, Y, DXGI_FORMAT_R8_UINT, D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS, Rate);
        for (auto &m : oracle)
            m = resource(X, Y, DXGI_FORMAT_R8_UINT, D3D12_RESOURCE_FLAG_NONE, Rate);
        upload = resource(512 * 1024, 0, DXGI_FORMAT_UNKNOWN, D3D12_RESOURCE_FLAG_NONE,
                          D3D12_RESOURCE_STATE_GENERIC_READ, D3D12_HEAP_TYPE_UPLOAD);
        readback =
            resource(Pixels + Plane, 0, DXGI_FORMAT_UNKNOWN, D3D12_RESOURCE_FLAG_NONE, Dst, D3D12_HEAP_TYPE_READBACK);
        queries = resource(256, 0, DXGI_FORMAT_UNKNOWN, D3D12_RESOURCE_FLAG_NONE, Dst, D3D12_HEAP_TYPE_READBACK);
        device->CreateRenderTargetView(color.Get(), nullptr, rtv->GetCPUDescriptorHandleForHeapStart());
        device->CreateDepthStencilView(depth.Get(), nullptr, dsv->GetCPUDescriptorHandleForHeapStart());
        auto h = views->GetCPUDescriptorHandleForHeapStart();
        device->CreateShaderResourceView(tex.Get(), nullptr, h);
        for (int i = 0; i < 4; i++)
        {
            h.ptr += stride;
            if (i < 2)
                device->CreateUnorderedAccessView(i ? color.Get() : mask.Get(), nullptr, nullptr, h);
            else
            {
                D3D12_UNORDERED_ACCESS_VIEW_DESC u{};
                u.Format = i == 2 ? DXGI_FORMAT_R32_UINT : DXGI_FORMAT_R32G32_FLOAT;
                u.ViewDimension = D3D12_UAV_DIMENSION_TEXTURE2D;
                device->CreateUnorderedAccessView(nullptr, nullptr, &u, h);
            }
        }
        pipeline(false);
        pipeline(true);
        BYTE *data;
        CHECK(upload->Map(0, nullptr, (void **)&data));
        for (int y = 0; y < 256; y++)
            for (int x = 0; x < 256; x++)
            {
                *data++ = BYTE(128 + 100 * sin(x * .392699));
                *data++ = BYTE(128 + 100 * cos(y * .392699));
                *data++ = (x % 32 < 2 || y % 32 < 2) ? 92 : BYTE(185 + ((x / 8 + y / 8) % 2) * 44);
                *data++ = 255;
            }
        upload->Unmap(0, nullptr);
        copy(tex, upload, true);
        transition(tex.Get(), Dst, D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
        submit(Clock::now());
    }

    void maps(const BYTE *data, int count)
    {
        BYTE *dst;
        CHECK(upload->Map(0, nullptr, (void **)&dst));
        for (int y = 0; y < count * Y; y++)
            memcpy(dst + y * 256, data + y * X, X);
        upload->Unmap(0, nullptr);
        begin();
        for (int i = 0; i < count; i++)
        {
            auto &m = count == 1 ? mask : oracle[i];
            transition(m.Get(), Rate, Dst);
            copy(m, upload, true, i * Plane);
            transition(m.Get(), Dst, Rate);
        }
        submit(Clock::now());
    }

    void frame(int mode, UINT scene, UINT tick, UINT lights, double *out, BYTE *image)
    {
        auto start = Clock::now();
        begin();
        auto &m = mode == 5 ? oracle[tick] : mode == 6 ? oracle[tick ? tick - 1 : 0] : mask;
        auto stamp = [&](int n) { cmd->EndQuery(timer.Get(), D3D12_QUERY_TYPE_TIMESTAMP, n); };
        ID3D12DescriptorHeap *heaps[] = {views.Get()};
        cmd->SetDescriptorHeaps(1, heaps);
        auto gpu = views->GetGPUDescriptorHandleForHeapStart();
        stamp(0);
        if (mode == 3 || mode == 4)
        {
            transition(color.Get(), RT, UAV);
            transition(mask.Get(), Rate, UAV);
            cmd->SetComputeRootSignature(compute.Get());
            cmd->SetPipelineState(pso[mode == 3 ? 3 : 2].Get());
            struct
            {
                UINT w, h, tile;
                float sensitivity, ambient, k, weber;
                UINT use, velocity, quarter, scaledW, scaledH, upscaled;
            } params{W, H, 8, .2f, .05f, 2.f, 1.f, 0, 0, 0, W, H, 0};
            cmd->SetComputeRoot32BitConstants(0, 13, &params, 0);
            cmd->SetComputeRootDescriptorTable(1, {gpu.ptr + stride});
            cmd->Dispatch((X + 7) / 8, (Y + 7) / 8, 1);
            transition(mask.Get(), UAV, Rate);
            transition(color.Get(), UAV, RT);
        }
        stamp(1);
        auto r = rtv->GetCPUDescriptorHandleForHeapStart();
        auto d = dsv->GetCPUDescriptorHandleForHeapStart();
        float sky[] = {.24f, .43f, .64f, 1.f};
        cmd->ClearRenderTargetView(r, sky, 0, nullptr);
        cmd->ClearDepthStencilView(d, D3D12_CLEAR_FLAG_DEPTH, 1, 0, 0, nullptr);
        cmd->OMSetRenderTargets(1, &r, FALSE, &d);
        D3D12_VIEWPORT vp{0, 0, float(W), float(H), 0, 1};
        D3D12_RECT scissor{0, 0, W, H};
        cmd->RSSetViewports(1, &vp);
        cmd->RSSetScissorRects(1, &scissor);
        cmd->SetGraphicsRootSignature(graphics.Get());
        UINT constants[] = {tick, scene, lights};
        cmd->SetGraphicsRoot32BitConstants(0, 3, constants, 0);
        cmd->SetGraphicsRootDescriptorTable(1, gpu);
        cmd->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        cmd->SetPipelineState(pso[0].Get());
        if (image)
            cmd->BeginQuery(stats.Get(), D3D12_QUERY_TYPE_PIPELINE_STATISTICS, 0);
        stamp(2);
        if (mode >= 2)
        {
            D3D12_SHADING_RATE_COMBINER pair[] = {D3D12_SHADING_RATE_COMBINER_PASSTHROUGH,
                                                  D3D12_SHADING_RATE_COMBINER_OVERRIDE};
            cmd->RSSetShadingRateImage(m.Get());
            cmd->RSSetShadingRate(D3D12_SHADING_RATE_1X1, pair);
        }
        if (mode != 1)
            cmd->DrawInstanced(36, 52, 0, 0);
        if (mode >= 2)
        {
            cmd->RSSetShadingRateImage(nullptr);
            cmd->RSSetShadingRate(D3D12_SHADING_RATE_1X1, nullptr);
        }
        if (image)
            cmd->EndQuery(stats.Get(), D3D12_QUERY_TYPE_PIPELINE_STATISTICS, 0);
        stamp(3);
        cmd->SetPipelineState(pso[1].Get());
        cmd->DrawInstanced(6, 1, 0, 0);
        stamp(4);
        cmd->ResolveQueryData(timer.Get(), D3D12_QUERY_TYPE_TIMESTAMP, 0, 5, queries.Get(), 0);
        if (image)
        {
            cmd->ResolveQueryData(stats.Get(), D3D12_QUERY_TYPE_PIPELINE_STATISTICS, 0, 1, queries.Get(), 48);
            transition(color.Get(), RT, Src);
            copy(color, readback, false);
            transition(color.Get(), Src, RT);
            if (mode >= 2)
            {
                transition(m.Get(), Rate, Src);
                copy(m, readback, false, Pixels);
                transition(m.Get(), Src, Rate);
            }
        }
        out[3] = submit(start);
        out[4] = std::chrono::duration<double, std::milli>(Clock::now() - start).count();
        UINT64 *q;
        CHECK(queries->Map(0, nullptr, (void **)&q));
        double unit = 1000. / hz;
        out[0] = (q[4] - q[0]) * unit;
        out[1] = (q[1] - q[0]) * unit;
        out[2] = (q[3] - q[2]) * unit;
        if (image)
            out[5] = reinterpret_cast<D3D12_QUERY_DATA_PIPELINE_STATISTICS *>(q + 6)->PSInvocations;
        queries->Unmap(0, nullptr);
        if (image)
        {
            BYTE *p;
            CHECK(readback->Map(0, nullptr, (void **)&p));
            memcpy(image, p, Pixels);
            if (mode >= 2)
                for (UINT y = 0; y < Y; y++)
                    memcpy(image + Pixels + y * X, p + Pixels + y * 256, X);
            readback->Unmap(0, nullptr);
        }
    }
};

static std::unique_ptr<Lab> lab;
API void cancel55()
{
    cancelled = true;
}
API void close65()
{
    // A failed signal or timeout ends this one-shot process. Never recycle
    // a command allocator or release borrowed resources without confirmation.
    if (lab && lab->pending)
        lab.release();
    else
        lab.reset();
}
API const char *caps65()
{
    return info.c_str();
}
API const char *init65()
try
{
    lab = std::make_unique<Lab>();
    lab->init();
    info.pop_back();
    info += ",\"map_alloc_bytes\":" + std::to_string(lab->mapBytes) + "}";
    return nullptr;
}
FAIL API const char *maps65(const BYTE *data, int count)
try
{
    if (!data || (count != 1 && count != Frames) || cancelled)
        return "Invalid or cancelled map upload";
    lab->maps(data, count);
    return nullptr;
}
FAIL API const char *draw65(int mode, UINT scene, UINT tick, UINT lights, double *out, BYTE *image)
try
{
    if (cancelled || tick >= Frames || mode < 0 || mode > 6 || scene > 1 || lights > 6 || !out)
        return "Cancelled or invalid raster frame";
    lab->frame(mode, scene, tick, lights, out, image);
    return nullptr;
}
FAIL
