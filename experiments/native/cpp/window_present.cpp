#include <windows.h>
#include <d3d11.h>
#include <dxgi1_3.h>
#include <wrl/client.h>
#include <psapi.h>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>
#include <deque>
#include "bgr_conversion.hpp"

namespace {
using Microsoft::WRL::ComPtr;
struct Size {
    int width{1280}, height{720};
    size_t bytes() const { return size_t(width) * height * 3; }
};
struct Header {
    uint64_t sequence, acknowledged, marker;
    double paint, dequeue, output_ready, published, deadline;
};
static_assert(sizeof(Header) == 64);

void check(bool ok, const char* operation) {
    if (!ok) throw std::runtime_error(operation);
}

void hr(HRESULT code, const char* operation) {
    if (FAILED(code)) {
        char message[200]{};
        sprintf_s(message, "%s failed (0x%08lX)", operation, static_cast<unsigned long>(code));
        throw std::runtime_error(message);
    }
}

double qpc() {
    static const auto frequency = [] {
        LARGE_INTEGER value{};
        QueryPerformanceFrequency(&value);
        return double(value.QuadPart);
    }();
    LARGE_INTEGER value{};
    QueryPerformanceCounter(&value);
    return value.QuadPart / frequency;
}

struct Handle {
    HANDLE value{};
    explicit Handle(HANDLE h = nullptr) : value(h) {}
    ~Handle() { if (value) CloseHandle(value); }
    Handle(const Handle&) = delete;
    Handle& operator=(const Handle&) = delete;
};

struct Mailbox {
    Handle mapping, lock, available, stop, started;
    unsigned char* view{};

    explicit Mailbox(const std::wstring& name, size_t bytes)
        : mapping(OpenFileMappingW(FILE_MAP_WRITE, FALSE, (name + L".out-pixels").c_str())),
          lock(OpenMutexW(SYNCHRONIZE | MUTEX_MODIFY_STATE, FALSE, (name + L".out-lock").c_str())),
          available(OpenEventW(SYNCHRONIZE, FALSE, (name + L".out-ready").c_str())),
          stop(OpenEventW(SYNCHRONIZE, FALSE, (name + L".out-stop").c_str())),
          started(OpenEventW(EVENT_MODIFY_STATE, FALSE, (name + L".out-started").c_str())) {
        check(mapping.value && lock.value && available.value && stop.value && started.value,
              "Could not open presenter mailbox.");
        view = static_cast<unsigned char*>(MapViewOfFile(mapping.value, FILE_MAP_WRITE, 0, 0, sizeof(Header) + bytes));
        check(view, "Could not map presenter mailbox.");
    }
    ~Mailbox() { if (view) UnmapViewOfFile(view); }

    enum class Read { busy, empty, frame };

    Read read(Header& header, std::vector<uint8_t>& bgr, double& copied_ms) {
        const auto state = WaitForSingleObject(lock.value, 0);
        if (state == WAIT_TIMEOUT) return Read::busy;
        if (state == WAIT_ABANDONED) ReleaseMutex(lock.value);
        check(state == WAIT_OBJECT_0, "Presenter lost mailbox ownership.");
        std::memcpy(&header, view, sizeof(header));
        const bool fresh = header.sequence != header.acknowledged;
        if (fresh) {
            const auto start = qpc();
            std::memcpy(bgr.data(), view + sizeof(Header), bgr.size());
            copied_ms = (qpc() - start) * 1000;
            header.acknowledged = header.sequence;
            std::memcpy(view, &header, sizeof(header));
        }
        ReleaseMutex(lock.value);
        return fresh ? Read::frame : Read::empty;
    }
};

LRESULT CALLBACK window_proc(HWND window, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_DESTROY) {
        PostQuitMessage(0);
        return 0;
    }
    if (msg == WM_MOUSEACTIVATE) return MA_NOACTIVATE;
    return DefWindowProcW(window, msg, wp, lp);
}

// Both game outputs are 16:9. Fit whole multiples to avoid independent axis rounding.
constexpr RECT game_rect(RECT monitor) {
    const LONG units = std::min((monitor.right - monitor.left) / 16, (monitor.bottom - monitor.top) / 9);
    const LONG left = monitor.left + (monitor.right - monitor.left - 16 * units) / 2;
    const LONG top = monitor.top + (monitor.bottom - monitor.top - 9 * units) / 2;
    return {left, top, left + 16 * units, top + 9 * units};
}
static_assert(game_rect({0, 0, 1920, 1080}).bottom == 1080);
static_assert(game_rect({0, 0, 2560, 1080}).left == 320);
static_assert(game_rect({-1280, 0, 0, 1024}).top == 152);
static_assert(game_rect({-1280, 0, 0, 1024}).left == -1280);

struct Window {
    HWND hwnd{};
    Window(Size surface, bool general, bool borderless, HWND source) {
        SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        HINSTANCE instance = GetModuleHandleW(nullptr);
        WNDCLASSW cls{};
        cls.lpfnWndProc = window_proc;
        cls.hInstance = instance;
        cls.lpszClassName = L"NeuroBridgeESPCNOutput";
        check(RegisterClassW(&cls), "Could not register output window.");
        const DWORD style = borderless ? WS_POPUP : WS_OVERLAPPEDWINDOW;
        RECT rect{0, 0, surface.width, surface.height};
        if (source) {
            MONITORINFO monitor{sizeof(MONITORINFO)};
            check(surface.width * 9 == surface.height * 16 &&
                  GetMonitorInfoW(MonitorFromWindow(source, MONITOR_DEFAULTTONULL), &monitor),
                  "Game output requires a 16:9 surface and visible source monitor.");
            rect = game_rect(monitor.rcMonitor);
        } else if (general) {
            RECT work{};
            if (SystemParametersInfoW(SPI_GETWORKAREA, 0, &work, 0)) {
                const auto scale = std::min({1.0, std::max(320L, work.right - work.left - 32) / double(surface.width),
                                             std::max(240L, work.bottom - work.top - 70) / double(surface.height)});
                rect.right = std::max(1L, LONG(rect.right * scale));
                rect.bottom = std::max(1L, LONG(rect.bottom * scale));
            }
        }
        AdjustWindowRect(&rect, style, FALSE);
        // Place the output next to the capture fixture. Capture remains bound to the source HWND.
        // Layered + transparent lets pointer input reach the underlying desktop.
        constexpr DWORD game_style = WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_LAYERED | WS_EX_TRANSPARENT;
        const DWORD extended = WS_EX_NOACTIVATE | (source ? game_style : 0);
        hwnd = CreateWindowExW(extended, cls.lpszClassName, L"NeuroBridge ESPCN Output", style,
            source ? rect.left : borderless ? 0 : general ? CW_USEDEFAULT : 647,
            source ? rect.top : borderless ? 0 : general ? CW_USEDEFAULT : 16,
            rect.right - rect.left, rect.bottom - rect.top, nullptr, nullptr, instance, nullptr);
        check(hwnd, "Could not create output window.");
        if (source && !SetLayeredWindowAttributes(hwnd, 0, 255, LWA_ALPHA)) {
            DestroyWindow(hwnd);
            throw std::runtime_error("Could not configure click-through presentation.");
        }
        if (!source) ShowWindow(hwnd, SW_SHOWNOACTIVATE);
    }
    ~Window() { if (IsWindow(hwnd)) DestroyWindow(hwnd); }
};

struct Graphics {
    ComPtr<ID3D11Device> device;
    ComPtr<ID3D11DeviceContext> context;
    ComPtr<IDXGISwapChain2> swap;
    ComPtr<ID3D11Texture2D> target;
    Handle latency;
    Graphics(HWND hwnd, Size surface) {
        hr(D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT,
            nullptr, 0, D3D11_SDK_VERSION, &device, nullptr, &context), "Create D3D11 device");
        ComPtr<IDXGIDevice> dxgi;
        ComPtr<IDXGIAdapter> adapter;
        ComPtr<IDXGIFactory2> factory;
        hr(device.As(&dxgi), "Query IDXGIDevice");
        hr(dxgi->GetAdapter(&adapter), "Get adapter");
        hr(adapter->GetParent(IID_PPV_ARGS(&factory)), "Get DXGI factory");
        hr(factory->MakeWindowAssociation(hwnd, DXGI_MWA_NO_ALT_ENTER), "Disable exclusive mode switch");
        DXGI_SWAP_CHAIN_DESC1 desc{};
        desc.Width = surface.width;
        desc.Height = surface.height;
        desc.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
        desc.SampleDesc.Count = 1;
        desc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
        desc.BufferCount = 2;
        desc.Scaling = DXGI_SCALING_STRETCH;
        desc.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
        desc.Flags = DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT;
        ComPtr<IDXGISwapChain1> chain;
        hr(factory->CreateSwapChainForHwnd(device.Get(), hwnd, &desc, nullptr, nullptr, &chain), "Create swap chain");
        hr(chain.As(&swap), "Query IDXGISwapChain2");
        hr(swap->SetMaximumFrameLatency(1), "Set maximum frame latency");
        latency.value = swap->GetFrameLatencyWaitableObject();
        check(latency.value, "Could not get the frame-latency wait handle.");
        hr(swap->GetBuffer(0, IID_PPV_ARGS(&target)), "Get swap chain back buffer");
        D3D11_TEXTURE2D_DESC actual{};
        target->GetDesc(&actual);
        check(actual.Width == UINT(surface.width) && actual.Height == UINT(surface.height) && actual.Format == desc.Format,
              "Unexpected swap chain back buffer dimensions or format.");
    }
};

bool marker_valid(const std::vector<uint8_t>& pixels, uint64_t marker) {
    uint32_t bits = 0;
    for (unsigned i = 0; i < 32; ++i) {
        // Interior of each upscaled black or white source patch.
        const size_t offset = (size_t(110) * 1280 + 2 * (12 + 12 * i)) * 3;
        const unsigned value = unsigned(pixels[offset]) + pixels[offset + 1] + pixels[offset + 2];
        if (value > 3 * 192) bits |= uint32_t(1) << i;
        else if (value > 3 * 63) return false;
    }
    return (bits & 0xffffu) == marker && (bits >> 16) == ((~marker) & 0xffffu);
}

struct Sample {
    uint64_t marker;
    double start, end, deadline, dequeue;
    double copy, queue, wait, convert, upload, call, output_to_submit, capture_to_submit, age;
};

void stats(std::ostream& out, const std::deque<Sample>& samples, double Sample::*member) {
    if (samples.empty()) { out << "null"; return; }
    std::vector<double> values;
    double total = 0;
    for (const auto& sample : samples) {
        if (!std::isfinite(sample.*member)) continue;
        values.push_back(sample.*member);
        total += sample.*member;
    }
    if (values.empty()) { out << "null"; return; }
    std::sort(values.begin(), values.end());
    const auto p = [&](int percent) { return values[(values.size() * percent + 99) / 100 - 1]; };
    out << "{\"samples\":" << values.size() << ",\"mean\":" << total / values.size()
        << ",\"p50\":" << p(50) << ",\"p95\":" << p(95) << ",\"p99\":" << p(99)
            << ",\"median\":" << (values[(values.size()-1)/2] + values[values.size()/2]) / 2
            << ",\"max\":" << values.back() << '}';
}

void save_bmp(const std::filesystem::path& path, const std::vector<uint8_t>& pixels, Size surface) {
    check(!std::filesystem::exists(path), "Controlled output sample already exists.");
    BITMAPFILEHEADER file{};
    BITMAPINFOHEADER info{};
    file.bfType = 0x4d42;
    file.bfOffBits = sizeof(file) + sizeof(info);
    const auto row = size_t(surface.width) * 3;
    const auto stride = (row + 3) & ~size_t(3);
    file.bfSize = DWORD(file.bfOffBits + stride * surface.height);
    info.biSize = sizeof(info);
    info.biWidth = surface.width;
    info.biHeight = -surface.height;
    info.biPlanes = 1;
    info.biBitCount = 24;
    info.biCompression = BI_RGB;
    info.biSizeImage = DWORD(stride * surface.height);
    std::ofstream out(path, std::ios::binary);
    out.write(reinterpret_cast<const char*>(&file), sizeof(file));
    out.write(reinterpret_cast<const char*>(&info), sizeof(info));
    constexpr char padding[3]{};
    for (int y = 0; y < surface.height; ++y) {
        out.write(reinterpret_cast<const char*>(pixels.data() + y * row), row);
        out.write(padding, stride - row);
    }
    check(bool(out), "Could not write controlled output sample.");
}

int run(const std::wstring& name, const std::filesystem::path& output, bool image, bool simulate,
        Size surface, bool general, bool borderless, HWND source) {
    check(!std::filesystem::exists(output), "Presentation result already exists.");
    Mailbox mailbox(name, surface.bytes());
    Window window(surface, general, borderless, source);
    Graphics gpu(window.hwnd, surface);
    ComPtr<ID3D11Texture2D> sample_staging;
    if (image) {
        D3D11_TEXTURE2D_DESC desc{};
        gpu.target->GetDesc(&desc);
        desc.Usage = D3D11_USAGE_STAGING;
        desc.BindFlags = 0;
        desc.MiscFlags = 0;
        desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
        hr(gpu.device->CreateTexture2D(&desc, nullptr, &sample_staging), "Allocate validation readback");
    }
    std::vector<uint8_t> bgr(surface.bytes());
    std::vector<uint32_t> bgra(size_t(surface.width) * surface.height);
    const auto convert = has_shuffle() ? shuffle_bgra : original_bgra;
    std::vector<uint8_t> snapshot(image ? surface.bytes() : 0);
    std::deque<Sample> samples;
    uint64_t submitted = 0, in_window = 0;
    uint64_t snapshot_marker = 0, last_marker = 0;
    uint64_t first_sequence = 0, first_marker = 0;
    double first_ready = 0, first_dequeue = 0, last_status = 0;
    const auto title = L"NeuroBridge | NPU | " + std::to_wstring(surface.width / 2) + L"x" +
        std::to_wstring(surface.height / 2) + L" -> " + std::to_wstring(surface.width) + L"x" +
        std::to_wstring(surface.height);
    if (general) SetWindowTextW(window.hwnd, (title + L" | Ready -- | Submit -- | Skipped -- | Latency --").c_str());
    uint64_t acquired = 0, expired = 0, busy = 0, occluded = 0;
    RECT initial{};
    GetClientRect(window.hwnd, &initial);
    unsigned client_size_changes = 0;
    RECT earlier = initial;
    bool closed = false, pending = false, capacity = false, simulate_started = false;
    double simulated_until = 0, capacity_wait_started = 0, capacity_ms = 0;
    check(SetEvent(mailbox.started.value), "Could not signal that presenter started.");
    while (WaitForSingleObject(mailbox.stop.value, 0) != WAIT_OBJECT_0) {
        MSG msg{};
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
            if (msg.message == WM_QUIT) closed = true;
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        if (closed) break;
        if (source) {
            const bool show = GetForegroundWindow() == source && !IsIconic(source) && IsWindowVisible(source);
            if (show != bool(IsWindowVisible(window.hwnd)))
                ShowWindow(window.hwnd, show ? SW_SHOWNOACTIVATE : SW_HIDE);
        }
        RECT current{};
        GetClientRect(window.hwnd, &current);
        if (current.right != earlier.right || current.bottom != earlier.bottom) ++client_size_changes;
        earlier = current;
        // Observe the output notification separately from DXGI's queue capacity.
        if (WaitForSingleObject(mailbox.available.value, 0) == WAIT_OBJECT_0 && !pending) {
            pending = true;
        }
        if (simulate && pending && !simulate_started) {
            simulated_until = qpc() + .35;
            simulate_started = true;
            check(SetWindowPos(window.hwnd, nullptr, 0, 0, 965, 575,
                               SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE),
                  "Could not resize the controlled output window.");
        }
        if (pending && !capacity) {
            if (!capacity_wait_started) capacity_wait_started = qpc();
            capacity = WaitForSingleObject(gpu.latency.value, 0) == WAIT_OBJECT_0;
            if (capacity) {
                capacity_ms = (qpc() - capacity_wait_started) * 1000;
                capacity_wait_started = 0;
            }
        }
        if (pending && capacity && !IsIconic(window.hwnd) && qpc() >= simulated_until) {
            Header h{};
            double copied = 0;
            const auto read = mailbox.read(h, bgr, copied);
            if (read == Mailbox::Read::empty) pending = false;
            if (read == Mailbox::Read::frame) {
                pending = false;
                ++acquired;
                const auto copied_at = qpc();
                check((general ? h.paint == 0 : h.paint > 0 && h.paint <= h.dequeue) && h.dequeue <= h.output_ready &&
                      h.output_ready <= h.published && h.published <= copied_at && h.dequeue < h.deadline,
                      "Output mailbox timestamps are out of order.");
                if (copied_at - h.output_ready > .100 || (general && copied_at - h.dequeue > .250)) { ++expired; continue; }
                check(last_marker < h.marker && (general || marker_valid(bgr, h.marker)),
                      "Output marker failed integrity or order validation.");
                last_marker = h.marker;
                convert(bgr, bgra);
                const auto converted = qpc();
                gpu.context->UpdateSubresource(gpu.target.Get(), 0, nullptr, bgra.data(), surface.width * 4, 0);
                const auto submit_start = qpc();
                const bool readback = image && !snapshot_marker;
                if (readback)
                    gpu.context->CopyResource(sample_staging.Get(), gpu.target.Get());
                const auto present_start = readback ? qpc() : submit_start;
                const auto code = gpu.swap->Present(1, DXGI_PRESENT_DO_NOT_WAIT);
                const auto submit_end = qpc();
                capacity = false;
                if (code == DXGI_ERROR_WAS_STILL_DRAWING) { ++busy; continue; }
                if (code == DXGI_STATUS_OCCLUDED) { ++occluded; continue; }
                hr(code, "DXGI Present");
                check(code == S_OK, "Unexpected Present result.");
                ++submitted;
                if (submit_end < h.deadline) ++in_window;
                if (samples.size() == 8192) samples.pop_front();
                samples.push_back({h.marker, present_start, submit_end, h.deadline, h.dequeue, copied,
                    (copied_at - h.published) * 1000, capacity_ms, (converted - copied_at) * 1000,
                    (submit_start - converted) * 1000, (submit_end - present_start) * 1000,
                    (submit_end - h.output_ready) * 1000, (submit_end - h.dequeue) * 1000,
                    general ? std::numeric_limits<double>::quiet_NaN() : (submit_end - h.paint) * 1000});
                if (general && !first_sequence) {
                    first_sequence = h.sequence;
                    first_marker = h.marker;
                    first_dequeue = h.dequeue;
                    first_ready = h.output_ready;
                }
                if (general && samples.size() > 1 && h.output_ready > first_ready && h.dequeue > first_dequeue &&
                    submit_end > samples.front().end && submit_end - last_status >= .25) {
                    wchar_t suffix[200]{};
                    swprintf_s(suffix, L" | Capture IDs %.1f/s | Ready %.1f FPS | Submit %.1f/s | Skipped %llu | Dequeue to submit %.1f ms",
                               (h.marker - first_marker) / (h.dequeue - first_dequeue),
                               (h.sequence - first_sequence) / (h.output_ready - first_ready),
                               (samples.size() - 1) / (submit_end - samples.front().end),
                               static_cast<unsigned long long>(h.marker - submitted),
                               (submit_end - h.dequeue) * 1000);
                    SetWindowTextW(window.hwnd, (title + suffix).c_str());
                    last_status = submit_end;
                }
                if (image && !snapshot_marker) {
                    snapshot_marker = h.marker;
                    std::copy(bgr.begin(), bgr.end(), snapshot.begin());
                }
            }
        }
        // The message pump stays responsive even if the compositor stops signaling readiness.
        // A pending mailbox or capacity notification is remembered until consumed.
        HANDLE handles[3]{mailbox.stop.value};
        DWORD count = 1;
        if (!pending) handles[count++] = mailbox.available.value;
        if (pending && !capacity) handles[count++] = gpu.latency.value;
        const auto event = MsgWaitForMultipleObjectsEx(count, handles, pending ? 2 : 15,
                                                        QS_ALLINPUT, MWMO_INPUTAVAILABLE);
        if (event > WAIT_OBJECT_0 && event < WAIT_OBJECT_0 + count) {
            if (handles[event] == mailbox.available.value) {
                pending = true;
            } else {
                capacity = true;
                capacity_ms = (qpc() - capacity_wait_started) * 1000;
                capacity_wait_started = 0;
            }
        } else if (event == WAIT_FAILED) {
            throw std::runtime_error("Presentation event wait failed.");
        }
    }
    if (snapshot_marker) {
        D3D11_MAPPED_SUBRESOURCE mapped{};
        hr(gpu.context->Map(sample_staging.Get(), 0, D3D11_MAP_READ, 0, &mapped), "Map validation readback");
        bool equal = mapped.pData && mapped.RowPitch >= UINT(surface.width) * 4;
        for (int y = 0; y < surface.height && equal; ++y) {
            const auto* row = static_cast<const uint8_t*>(mapped.pData) + size_t(y) * mapped.RowPitch;
            for (int x = 0; x < surface.width; ++x) {
                const size_t pixel = (size_t(y) * surface.width + x) * 3;
                if (std::memcmp(row + 4*x, snapshot.data() + pixel, 3) != 0 || row[4*x+3] != 255) {
                    equal = false;
                    break;
                }
            }
        }
        gpu.context->Unmap(sample_staging.Get(), 0);
        check(equal, "GPU back buffer did not match the controlled BGR sample.");
        save_bmp(output.parent_path() / L"output-sample.bmp", snapshot, surface);
    }
    PROCESS_MEMORY_COUNTERS memory{};
    const bool have_memory = GetProcessMemoryInfo(GetCurrentProcess(), &memory, sizeof(memory)) != FALSE;
    std::ofstream out(output);
    check(bool(out), "Could not write native presentation result.");
    out << std::fixed << std::setprecision(6)
        << "{\"status\":\"" << (closed ? "window_closed" : "completed")
        << "\",\"conversion\":\"" << (convert == shuffle_bgra ? "ssse3" : "scalar")
        << "\",\"backbuffer_wh\":[" << surface.width << ',' << surface.height
        << "],\"fixture_marker_validation\":" << (general ? "null" : "true")
        << ",\"initial_client_wh\":[" << initial.right << ',' << initial.bottom
        << "],\"client_size_changes\":" << client_size_changes << ",\"acquired\":" << acquired
        << ",\"expired\":" << expired << ",\"dxgi_busy\":" << busy << ",\"occluded\":" << occluded
        << ",\"submitted_for_presentation\":" << submitted << ",\"submitted_in_window\":" << in_window << ",\"snapshot_marker\":";
    if (snapshot_marker) out << snapshot_marker; else out << "null";
    out << ",\"snapshot_gpu_readback_equal\":" << (snapshot_marker ? "true" : "null")
        << ",\"physical_displayed_frames\":null,\"gpu_upload_completion_ms\":null"
        << ",\"peak_process_working_set_bytes\":";
    if (have_memory) out << memory.PeakWorkingSetSize; else out << "null";
    out << ",\"simulated_stall\":" << (simulate ? "true" : "false") << ",\"latency_ms\":{";
    const std::array timings{
        std::pair{"native_mailbox_copy", &Sample::copy}, std::pair{"published_to_native_copy_done", &Sample::queue},
        std::pair{"dxgi_capacity_wait", &Sample::wait}, std::pair{"bgr_to_bgra_and_marker_check", &Sample::convert},
        std::pair{"texture_upload_call", &Sample::upload}, std::pair{"present_call", &Sample::call},
        std::pair{"output_ready_to_present_return", &Sample::output_to_submit},
        std::pair{"dequeue_to_present_return", &Sample::capture_to_submit},
        std::pair{"paint_to_present_return", &Sample::age}};
    bool comma = false;
    for (const auto& [label, member] : timings) {
        if (comma) out << ',';
        out << '"' << label << "\":";
        stats(out, samples, member);
        comma = true;
    }
    std::deque<Sample> intervals;
    for (size_t i = 1; i < samples.size(); ++i) {
        auto record = samples[i];
        record.call = (record.end - samples[i-1].end) * 1000;
        intervals.push_back(record);
    }
    out << ",\"present_return_interval\":";
    stats(out, intervals, &Sample::call);
    out << "},\"submissions\":[";
    comma = false;
    for (const auto& s : samples) {
        if (comma) out << ',';
        out << std::setprecision(9) << "{\"marker\":" << s.marker << ",\"dequeue_qpc_s\":" << s.dequeue
            << ",\"start_qpc_s\":" << s.start
            << ",\"return_qpc_s\":" << s.end << ",\"in_window\":"
            << (s.end < s.deadline ? "true" : "false") << '}';
        comma = true;
    }
    out << "]}\n";
    return closed ? 130 : 0;
}
}  // namespace

int wmain(int argc, wchar_t** argv) {
    try {
        check(argc == 5 || argc == 7 || ((argc == 8 || argc == 9) && std::wstring(argv[7]) == L"borderless"),
              "Usage: native_window_present mailbox result-json sample(0/1) stall(0/1) [width height [borderless [source-hwnd]]]");
        Size surface{};
        if (argc >= 7) {
            surface = {std::stoi(argv[5]), std::stoi(argv[6])};
            check(surface.width >= 32 && surface.width <= 3840 && surface.height >= 32 && surface.height <= 2160 &&
                  surface.width % 2 == 0 && surface.height % 2 == 0 &&
                  (size_t(surface.width) * surface.height <= 4 * 1024 * 1024 ||
                   (surface.width == 3200 && surface.height == 1800)), "Output dimensions exceed the workspace.");
        }
        const HWND source = argc == 9 ? reinterpret_cast<HWND>(std::stoull(argv[8])) : nullptr;
        check(argc != 9 || IsWindow(source), "Invalid game source window.");
        return run(argv[1], argv[2], std::wstring(argv[3]) == L"1", std::wstring(argv[4]) == L"1",
                   surface, argc >= 7, argc >= 8, source);
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
