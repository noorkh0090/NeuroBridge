#include <windows.h>
#include "capture_color.hpp"
#include <pdh.h>
#include <pdhmsg.h>
#include <psapi.h>
#include <d3d11.h>
#include <dwmapi.h>
#include <dxgi1_3.h>
#include <windows.graphics.capture.interop.h>
#include <windows.graphics.directx.direct3d11.interop.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <iostream>
#include <iomanip>
#include <map>
#include <memory>
#include <numeric>
#include <optional>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string_view>
#include <vector>

namespace {
namespace wgc = winrt::Windows::Graphics::Capture;
namespace dx = winrt::Windows::Graphics::DirectX;
using winrt::Windows::Graphics::SizeInt32;
using Seconds = std::chrono::duration<double>;
namespace fs = std::filesystem;
constexpr auto format = DXGI_FORMAT_B8G8R8A8_UNORM;
constexpr auto pool_format = dx::DirectXPixelFormat::B8G8R8A8UIntNormalized;
constexpr int pool_depth = 2;
constexpr double abort_limit_c = 95.0;
constexpr COLORREF background = RGB(25, 82, 146);
constexpr COLORREF swatch = RGB(212, 49, 100);
std::atomic_bool interrupted{false};

BOOL WINAPI stop_console(DWORD event) {
    if (event != CTRL_C_EVENT && event != CTRL_BREAK_EVENT) return FALSE;
    interrupted = true;
    return TRUE;
}

double qpc_seconds() {
    static const auto frequency = [] {
        LARGE_INTEGER value{};
        QueryPerformanceFrequency(&value);
        return static_cast<double>(value.QuadPart);
    }();
    LARGE_INTEGER value{};
    QueryPerformanceCounter(&value);
    return value.QuadPart / frequency;
}

void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

struct CounterQuery {
    PDH_HQUERY query{};
    PDH_HCOUNTER high{}, coarse{}, throttle{}, passive{}, cpu{}, power{}, engines{};
    std::vector<PDH_FMT_COUNTERVALUE_ITEM_W> buffer;
    std::map<std::string, unsigned long> codes;
    std::set<std::wstring> zones;
    double last_sample{};
    bool thermal_affected{};

    PDH_HCOUNTER add(const wchar_t* path) {
        PDH_HCOUNTER result{};
        auto& code = codes["add " + winrt::to_string(path)];
        code = PdhAddEnglishCounterW(query, path, 0, &result);
        return code == ERROR_SUCCESS ? result : nullptr;
    }

    explicit CounterQuery(bool enabled=true) {
        if (!enabled) return;
        if ((codes["open"] = PdhOpenQueryW(nullptr, 0, &query)) != ERROR_SUCCESS) return;
        high = add(L"\\Thermal Zone Information(*)\\High Precision Temperature");
        coarse = add(L"\\Thermal Zone Information(*)\\Temperature");
#ifndef NB_RUNTIME63
        throttle = add(L"\\Thermal Zone Information(*)\\Throttle Reasons");
        passive = add(L"\\Thermal Zone Information(*)\\% Passive Limit");
        cpu = add(L"\\Processor(_Total)\\% Processor Time");
        power = add(L"\\Energy Meter(*)\\Power");
        engines = add(L"\\GPU Engine(*)\\Utilization Percentage");
#endif
        codes["prime"] = PdhCollectQueryData(query);
    }

    ~CounterQuery() { if (query) PdhCloseQuery(query); }

    std::map<std::wstring, double> values(PDH_HCOUNTER counter, std::string safety = {}) {
        DWORD bytes = 0, count = 0;
        constexpr DWORD style = PDH_FMT_DOUBLE | PDH_FMT_NOCAP100;
        if (!counter) return {};
        auto code = PdhGetFormattedCounterArrayW(counter, style, &bytes, &count, nullptr);
        if (!safety.empty()) codes[safety + " size"] = code;
        if (code != PDH_MORE_DATA || !bytes) return {};
        buffer.resize((bytes + sizeof(buffer[0]) - 1) / sizeof(buffer[0]));
        code = PdhGetFormattedCounterArrayW(counter, style, &bytes, &count, buffer.data());
        if (!safety.empty()) codes[safety + " read"] = code;
        if (code != ERROR_SUCCESS) return {};
        std::map<std::wstring, double> result;
        for (DWORD i = 0; i < count; ++i) {
            const auto& item = buffer[i];
            auto status = item.FmtValue.CStatus;
            if (!safety.empty()) codes[safety + " item"] = status;
            if (item.szName && (status == PDH_CSTATUS_VALID_DATA || status == PDH_CSTATUS_NEW_DATA) &&
                std::isfinite(item.FmtValue.doubleValue))
                result.emplace(item.szName, item.FmtValue.doubleValue);
        }
        if (!safety.empty() && result.size() != count) return {};
        return result;
    }
};

constexpr bool safe_sample(double celsius) {
    return celsius >= 0 && celsius < abort_limit_c;
}
static_assert(safe_sample(85) && safe_sample(94.99) && !safe_sample(95) && !safe_sample(-1));

struct Reading {
    double qpc{};
    std::optional<double> high_raw, coarse_kelvin, temperature, throttle, passive;
    std::optional<double> working_set, peak_working_set, ram_used, cpu, power, gpu_engine;
    bool safety_valid{};
    bool safe() const {
        // ACPI watchdog. The live supervisor independently checks per-core SM2 data.
        return safety_valid && temperature && safe_sample(*temperature);
    }
};

Reading sample(CounterQuery& pdh) {
    Reading r{};
    r.qpc = qpc_seconds();
#ifndef NB_RUNTIME63
    MEMORYSTATUSEX memory{sizeof(MEMORYSTATUSEX)};
    if (GlobalMemoryStatusEx(&memory)) r.ram_used = double(memory.ullTotalPhys - memory.ullAvailPhys);
    PROCESS_MEMORY_COUNTERS process{};
    if (GetProcessMemoryInfo(GetCurrentProcess(), &process, sizeof(process))) {
        r.working_set = double(process.WorkingSetSize);
        r.peak_working_set = double(process.PeakWorkingSetSize);
    }
#endif
    if (!pdh.query || (pdh.codes["collect"] = PdhCollectQueryData(pdh.query)) != ERROR_SUCCESS) return r;
#ifndef NB_RUNTIME63
    PDH_FMT_COUNTERVALUE cpu{};
    if (pdh.cpu && PdhGetFormattedCounterValue(pdh.cpu, PDH_FMT_DOUBLE, nullptr, &cpu) == ERROR_SUCCESS &&
        (cpu.CStatus == PDH_CSTATUS_VALID_DATA || cpu.CStatus == PDH_CSTATUS_NEW_DATA) &&
        0 <= cpu.doubleValue && cpu.doubleValue <= 100)
        r.cpu = cpu.doubleValue;
    const auto power = pdh.values(pdh.power);
    for (const auto& [name, value] : power)
        if (_wcsicmp(name.c_str(), L"RAPL_Package0_PKG") == 0 && value >= 0) r.power = value / 1000;
    const auto prefix = L"pid_" + std::to_wstring(GetCurrentProcessId()) + L"_";
    for (const auto& [name, value] : pdh.values(pdh.engines))
        if (name.compare(0, prefix.size(), prefix) == 0 && 0 <= value && value <= 100)
            r.gpu_engine = std::max(r.gpu_engine.value_or(value), value);
#endif
    const auto high = pdh.values(pdh.high, "high");
    const auto coarse = pdh.values(pdh.coarse, "coarse");
    const auto throttle = pdh.values(pdh.throttle, "throttle");
    const auto passive = pdh.values(pdh.passive, "passive");
    if (pdh.zones.empty())
        for (const auto& entry : high) pdh.zones.insert(entry.first);
    const auto now = qpc_seconds();
    r.safety_valid = pdh.codes["prime"] == ERROR_SUCCESS && now - r.qpc <= 3 &&
        (!pdh.last_sample || now - pdh.last_sample <= 3) &&
        !high.empty() && high.size() == pdh.zones.size() && high.size() == coarse.size();
    pdh.last_sample = r.qpc;
    for (const auto& [zone, raw] : high) {
        if (!pdh.zones.count(zone)) r.safety_valid = false;
        r.high_raw = std::max(r.high_raw.value_or(raw), raw);
        if (auto it = coarse.find(zone); it != coarse.end()) {
            r.coarse_kelvin = std::max(r.coarse_kelvin.value_or(it->second), it->second);
            if (std::abs(raw / 10 - it->second) > 1.0) r.safety_valid = false;
        } else r.safety_valid = false;
        if (auto it = throttle.find(zone); it != throttle.end() && it->second >= 0)
            r.throttle = std::max(r.throttle.value_or(it->second), it->second);
        if (auto it = passive.find(zone); it != passive.end() && it->second >= 0 && it->second <= 100)
            r.passive = std::min(r.passive.value_or(it->second), it->second);
        const double celsius = raw / 10 - 273.15;
        if (celsius < 0 || celsius > 130) r.safety_valid = false;
        else r.temperature = std::max(r.temperature.value_or(celsius), celsius);
    }
    if ((r.throttle && *r.throttle != 0) || (r.passive && *r.passive < 100))
        pdh.thermal_affected = true;
    return r;
}

#ifdef NB_TRACE59
struct Paint59 { double due, start, submit, returned; };
std::vector<Paint59> trace59;
#endif
class Fixture {
    HWND hwnd_{};
    HBRUSH background_brush_{CreateSolidBrush(background)};
    HBRUSH swatch_brush_{CreateSolidBrush(swatch)};
    HDC backing_{CreateCompatibleDC(nullptr)};
    HBITMAP bitmap_{};
    HGDIOBJ original_{};
    int width_{}, height_{};
    unsigned peak_bytes_{};

    void allocate(int width, int height) {
        if (bitmap_) {
            SelectObject(backing_, original_);
            DeleteObject(bitmap_);
        }
        BITMAPINFO info{};
        info.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
        info.bmiHeader.biWidth = width;
        info.bmiHeader.biHeight = -height;
        info.bmiHeader.biPlanes = 1;
        info.bmiHeader.biBitCount = 32;
        info.bmiHeader.biCompression = BI_RGB;
        void* pixels{};
        bitmap_ = CreateDIBSection(backing_, &info, DIB_RGB_COLORS, &pixels, nullptr, 0);
        require(bitmap_ != nullptr, "Could not allocate the fixture paint buffer.");
        original_ = SelectObject(backing_, bitmap_);
        width_ = width;
        height_ = height;
        peak_bytes_ = std::max(peak_bytes_, unsigned(width * height * 4));
    }

    static LRESULT CALLBACK dispatch(HWND hwnd, UINT msg, WPARAM wparam, LPARAM lparam) {
        if (msg == WM_ERASEBKGND) return 1;
        if (msg == WM_PAINT) {
            PAINTSTRUCT paint{};
            BeginPaint(hwnd, &paint);
            EndPaint(hwnd, &paint);
            return 0;
        }
        return DefWindowProcW(hwnd, msg, wparam, lparam);
    }

public:
    Fixture(int width, int height) {
        const auto instance = GetModuleHandleW(nullptr);
        WNDCLASSW klass{};
        klass.lpfnWndProc = dispatch;
        klass.hInstance = instance;
        klass.lpszClassName = L"NeuroBridgeCaptureFixture";
        require(RegisterClassW(&klass) != 0, "Could not register the test window.");
        hwnd_ = CreateWindowExW(WS_EX_APPWINDOW, klass.lpszClassName, L"NeuroBridge capture test",
            WS_POPUP, 10, 10, width, height, nullptr, nullptr, instance, nullptr);
        require(hwnd_ && backing_ && background_brush_ && swatch_brush_, "Could not create the test window.");
        ShowWindow(hwnd_, SW_SHOWNORMAL);
        UpdateWindow(hwnd_);
    }
    ~Fixture() {
        close();
        if (bitmap_) {
            SelectObject(backing_, original_);
            DeleteObject(bitmap_);
        }
        DeleteDC(backing_);
        DeleteObject(background_brush_);
        DeleteObject(swatch_brush_);
    }
    HWND hwnd() const { return hwnd_; }
    unsigned peak_bytes() const { return peak_bytes_; }
    void close() {
        if (IsWindow(hwnd_)) DestroyWindow(hwnd_);
    }
    void resize(int width, int height) {
        require(SetWindowPos(hwnd_, nullptr, 0, 0, width, height, SWP_NOMOVE | SWP_NOZORDER) != 0,
                "Could not resize the test window.");
    }
    void draw(unsigned id) {
        RECT rect{};
        require(GetClientRect(hwnd_, &rect) != 0, "Could not read the test window size.");
        if (rect.right != width_ || rect.bottom != height_) allocate(rect.right, rect.bottom);
        FillRect(backing_, &rect, background_brush_);
        RECT chip{12, 12, 36, 36};
        FillRect(backing_, &chip, swatch_brush_);
        RECT motion{40 + int((id * 7) % (rect.right - 108)), 104, 0, 156};
        motion.right = motion.left + 38;
        FillRect(backing_, &motion, swatch_brush_);
        const auto marker = (id & 0xffffu) | ((~id & 0xffffu) << 16);
        for (int bit = 0; bit < 32; ++bit) {
            RECT patch{8 + 12 * bit, 46, 18 + 12 * bit, 66};
            const auto brush = GetStockObject((marker >> bit) & 1 ? WHITE_BRUSH : BLACK_BRUSH);
            FillRect(backing_, &patch, static_cast<HBRUSH>(brush));
        }
        auto dc = GetDC(hwnd_);
        require(dc != nullptr, "Could not paint the test window.");
#ifdef NB_TRACE59
        if(id) trace59.back().submit=qpc_seconds();
#endif
        const auto painted = BitBlt(dc, 0, 0, width_, height_, backing_, 0, 0, SRCCOPY);
        GdiFlush();
        ReleaseDC(hwnd_, dc);
        require(painted != 0, "Could not present the fixture paint buffer.");
    }
};

struct Signals {
    winrt::handle frame{CreateEventW(nullptr, FALSE, FALSE, nullptr)};
    winrt::handle closed{CreateEventW(nullptr, TRUE, FALSE, nullptr)};
};

wgc::GraphicsCaptureItem window_item(HWND window) {
    wgc::GraphicsCaptureItem item{nullptr};
    auto interop = winrt::get_activation_factory<wgc::GraphicsCaptureItem, IGraphicsCaptureItemInterop>();
    winrt::check_hresult(interop->CreateForWindow(window, winrt::guid_of<wgc::IGraphicsCaptureItem>(),
        winrt::put_abi(item)));
    return item;
}

void validate_target(HWND window, DWORD expected_pid) {
    DWORD pid{};
    wchar_t name[256]{};
    require(expected_pid && IsWindow(window) && GetAncestor(window, GA_ROOT) == window &&
            IsWindowVisible(window) && !IsIconic(window) &&
            GetWindowThreadProcessId(window, &pid) && pid == expected_pid &&
            GetClassNameW(window, name, 256), "Selected window closed, changed owner, or is unavailable.");
    const std::wstring_view class_name(name);
    require(class_name != L"NeuroBridgeESPCNOutput" && class_name != L"Progman" && class_name != L"WorkerW" &&
            class_name != L"Shell_TrayWnd" && class_name != L"Shell_SecondaryTrayWnd",
            "Select a source application window separate from the desktop shell and NeuroBridge output.");
}

struct Crop {
    int x{}, y{}, width{}, height{};
    constexpr bool same(Crop b) const {
        return x == b.x && y == b.y && width == b.width && height == b.height;
    }
};

// All rectangles share physical desktop coordinates. Never infer symmetric borders.
constexpr Crop client_box(RECT client, RECT visible, RECT outer, int w, int h) {
    const bool dwm = visible.right - visible.left == w && visible.bottom - visible.top == h;
    const bool win = outer.right - outer.left == w && outer.bottom - outer.top == h;
    if ((!dwm && !win) || (dwm && win && (visible.left != outer.left || visible.top != outer.top)))
        return {};
    const auto frame = dwm ? visible : outer;
    if (client.left < frame.left || client.top < frame.top || client.right > frame.right ||
        client.bottom > frame.bottom || client.right <= client.left || client.bottom <= client.top)
        return {};
    return {int(client.left - frame.left), int(client.top - frame.top),
            int(client.right - client.left), int(client.bottom - client.top)};
}

constexpr bool check_boxes(int w, int h, int border, int title) {
    const RECT c{-1800, -500, -1800+w, -500+h};
    const RECT f{c.left-border, c.top-title, c.right+border, c.bottom+border};
    const RECT outer{f.left-7, f.top-7, f.right+7, f.bottom+7};
    return client_box(c, f, outer, w+2*border, h+title+border).same({border,title,w,h})
        && client_box(c, c, c, w, h).same({0,0,w,h})
        && !client_box(c, f, outer, w+2*border+1, h+title+border).width;
}
// Simulate DPI-dependent nonclient extents in physical pixels.
constexpr bool check_dpi(int dpi) {
    return check_boxes(1280, 720, (dpi + 48) / 96, (30*dpi + 48) / 96);
}
static_assert(check_dpi(96) && check_dpi(120) && check_dpi(144) && check_dpi(192));
static_assert(check_boxes(1024,576,1,38) && check_boxes(1360,768,2,32));
static_assert(check_boxes(1366,768,2,45) && check_boxes(1920,1080,0,0));
static_assert(check_boxes(640,360,1,30) && check_boxes(960,540,2,45));
static_assert(check_boxes(1280,720,1,38) && check_boxes(1600,900,3,60));
static_assert(!client_box({-1,0,9,10}, {0,0,10,10}, {}, 10,10).width);
static_assert(!client_box({1,1,9,9}, {0,0,10,10}, {1,0,11,10}, 10,10).width);
static_assert(!Crop{1,38,1280,720}.same({1,39,1280,719}));

RECT desktop_client(HWND hwnd) {
    RECT r{};
    require(GetClientRect(hwnd, &r), "Cannot query source client dimensions.");
    POINT a{r.left,r.top}, b{r.right,r.bottom};
    require(ClientToScreen(hwnd, &a) && ClientToScreen(hwnd, &b), "Cannot locate source client.");
    return {std::min(a.x,b.x), std::min(a.y,b.y), std::max(a.x,b.x), std::max(a.y,b.y)};
}

Crop geometry(HWND hwnd, SizeInt32 surface, RECT client) {
    RECT visible{}, outer{};
    require(GetWindowRect(hwnd, &outer) &&
            SUCCEEDED(DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, &visible, sizeof(visible))),
            "Cannot establish DWM capture bounds.");
    const auto crop = client_box(client, visible, outer, surface.Width, surface.Height);
    require(crop.width > 0, "Ambiguous WGC/client geometry. Restore the window or try borderless mode.");
    return crop;
}

#include "output_window.hpp"

// One admission per absolute rate bin. Empty bins expire, never accrue credit.
constexpr bool phase_due(int64_t ns, int64_t last, int rate = 30) {
    constexpr int64_t second = 1000000000;
    return !rate || last < 0 || ((ns - last) * (2 * rate) >= second &&
        (ns / second != last / second || ns % second * rate / second > last % second * rate / second));
}
static_assert(phase_due(0, -1) && !phase_due(33333333, 0) && phase_due(33333334, 0));
static_assert(!phase_due(34000000, 33000000) && phase_due(51000000, 33000000));
static_assert(phase_due(1000000000, 900000000) && !phase_due(1020000000, 1000000000));

static_assert(!phase_due(22222222, 0, 45) && phase_due(22222223, 0, 45));
static_assert(!phase_due(16666666, 0, 60) && phase_due(16666667, 0, 60));
static_assert(phase_due(1, 0, 0) && !phase_due(1000000001, 999999999, 60));

class Capture {
public:
    winrt::com_ptr<ID3D11Device> device;
    winrt::com_ptr<ID3D11DeviceContext> context;
    dx::Direct3D11::IDirect3DDevice projected{nullptr};
    wgc::GraphicsCaptureItem item{nullptr};
    wgc::Direct3D11CaptureFramePool pool{nullptr};
    wgc::GraphicsCaptureSession session{nullptr};
    std::shared_ptr<Signals> signals{std::make_shared<Signals>()};
    winrt::com_ptr<ID3D11Texture2D> staging;
    std::vector<unsigned char> rgb;
    SizeInt32 size{};
    Crop crop{};
    std::unique_ptr<Window> output;
    winrt::com_ptr<IDXGISwapChain2> swap;
    winrt::handle capacity;
    RECT display{};
    bool available{};
    double next{};
    void spatial_output(HWND source) {
        output = std::make_unique<Window>(crop, true, true, source);
        require(GetClientRect(output->hwnd, &display) && display.right > crop.width && display.bottom > crop.height,
                "Spatial scaling would not enlarge the client. Use native bypass.");
        winrt::com_ptr<IDXGIAdapter> adapter;
        winrt::check_hresult(device.as<IDXGIDevice>()->GetAdapter(adapter.put()));
        winrt::com_ptr<IDXGIFactory2> factory;
        winrt::check_hresult(adapter->GetParent(__uuidof(IDXGIFactory2), factory.put_void()));
        DXGI_SWAP_CHAIN_DESC1 desc{};
        desc.Width = crop.width;
        desc.Height = crop.height;
        desc.Format = format;
        desc.SampleDesc.Count = 1;
        desc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
        desc.BufferCount = 2;
        desc.Scaling = DXGI_SCALING_STRETCH;
        desc.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
        desc.Flags = DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT;
        winrt::com_ptr<IDXGISwapChain1> chain;
        winrt::check_hresult(factory->CreateSwapChainForHwnd(device.get(), output->hwnd, &desc,
                                                           nullptr, nullptr, chain.put()));
        swap = chain.as<IDXGISwapChain2>();
        winrt::check_hresult(swap->SetMaximumFrameLatency(1));
        capacity.attach(swap->GetFrameLatencyWaitableObject());
        require(bool(capacity), "Missing spatial capacity event.");
    }
    const char* blocked(HWND source, int cap, double now, bool due) {
        const bool show = GetForegroundWindow() == source;
        if (show != bool(IsWindowVisible(output->hwnd)))
            ShowWindow(output->hwnd, show ? SW_SHOWNOACTIVATE : SW_HIDE);
        if (!show) return "background";
        if (!due || (cap && now < next)) return "pacing";
        if (!available) {
            const auto state = WaitForSingleObject(capacity.get(), 0);
            require(state != WAIT_FAILED, "Spatial capacity wait failed.");
            available = state == WAIT_OBJECT_0;
        }
        if (!available) return "capacity";
        available = false;
        if (cap) next = now + 1.0 / cap;
        return nullptr;
    }
    bool dxgi_output1{};
    int recreations{};
    int adapter_vendor{}, adapter_device{};
    unsigned staging_bytes{}, row_pitch{};
    unsigned max_staging_bytes{}, max_rgb_bytes{};
    wgc::GraphicsCaptureItem::Closed_revoker on_closed;
    wgc::Direct3D11CaptureFramePool::FrameArrived_revoker on_frame;

    explicit Capture(wgc::GraphicsCaptureItem target, SizeInt32 expected = {}, Crop region = {}, HWND spatial = nullptr) : item(std::move(target)) {
        require(bool(signals->frame) && bool(signals->closed), "Could not allocate capture events.");
        require(wgc::GraphicsCaptureSession::IsSupported(), "Windows Graphics Capture is unsupported.");
        winrt::check_hresult(D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr,
            D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION, device.put(), nullptr, context.put()));
        auto dxgi_device = device.as<IDXGIDevice>();
        winrt::com_ptr<IDXGIAdapter> adapter;
        winrt::check_hresult(dxgi_device->GetAdapter(adapter.put()));
        DXGI_ADAPTER_DESC desc{};
        winrt::check_hresult(adapter->GetDesc(&desc));
        adapter_vendor = desc.VendorId;
        adapter_device = desc.DeviceId;
        for (UINT i = 0;; ++i) {
            winrt::com_ptr<IDXGIOutput> output;
            const auto status = adapter->EnumOutputs(i, output.put());
            if (status == DXGI_ERROR_NOT_FOUND) break;
            winrt::check_hresult(status);
            dxgi_output1 = dxgi_output1 || bool(output.try_as<IDXGIOutput1>());
        }
        winrt::com_ptr<::IInspectable> inspectable;
        winrt::check_hresult(CreateDirect3D11DeviceFromDXGIDevice(dxgi_device.get(), inspectable.put()));
        projected = inspectable.as<dx::Direct3D11::IDirect3DDevice>();
        const auto initial = item.Size();
        require(!expected.Width || (initial.Width == expected.Width && initial.Height == expected.Height),
                "Selected source size changed before capture could start.");
        if (spatial) {
            size = initial;
            crop = region;
            spatial_output(spatial);
        } else allocate(initial, region);
        pool = wgc::Direct3D11CaptureFramePool::CreateFreeThreaded(projected, pool_format, pool_depth, size);
        session = pool.CreateCaptureSession(item);
        session.IsCursorCaptureEnabled(false);
        on_closed = item.Closed(winrt::auto_revoke, [state = signals](auto&&, auto&&) { SetEvent(state->closed.get()); });
        on_frame = pool.FrameArrived(winrt::auto_revoke, [state = signals](auto&&, auto&&) { SetEvent(state->frame.get()); });
        session.StartCapture();
    }

    ~Capture() {
        on_frame.revoke();
        on_closed.revoke();
        try { if (session) session.Close(); } catch (const winrt::hresult_error&) {}
        try { if (pool) pool.Close(); } catch (const winrt::hresult_error&) {}
    }

    void allocate(SizeInt32 new_size, Crop region = {}) {
        require(new_size.Width > 0 && new_size.Height > 0 &&
                new_size.Width <= 1920 && new_size.Height <= 1080, "Unexpected or unsupported capture size.");
        size = new_size;
        crop = region.width ? region : Crop{0, 0, size.Width, size.Height};
        D3D11_TEXTURE2D_DESC desc{};
        desc.Width = crop.width;
        desc.Height = crop.height;
        desc.MipLevels = desc.ArraySize = desc.SampleDesc.Count = 1;
        desc.Format = format;
        desc.Usage = D3D11_USAGE_STAGING;
        desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
        staging = nullptr;
        winrt::check_hresult(device->CreateTexture2D(&desc, nullptr, staging.put()));
        rgb.resize(static_cast<size_t>(crop.width) * crop.height * 3);
        max_rgb_bytes = std::max(max_rgb_bytes, static_cast<unsigned>(rgb.size()));
    }

    void resize(SizeInt32 new_size) {
        allocate(new_size);
        pool.Recreate(projected, pool_format, pool_depth, new_size);
        ++recreations;
    }

    bool transfer(const wgc::Direct3D11CaptureFrame& frame, double& submit_ms, double& map_ms, double& convert_ms,
                  uint64_t* mapped_count, bool bgr) {
        auto access = frame.Surface().as<::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess>();
        winrt::com_ptr<ID3D11Texture2D> surface;
        winrt::check_hresult(access->GetInterface(__uuidof(ID3D11Texture2D), surface.put_void()));
        D3D11_TEXTURE2D_DESC desc{};
        surface->GetDesc(&desc);
        require(desc.Format == format && desc.Width >= UINT(size.Width) && desc.Height >= UINT(size.Height),
                "Unexpected WGC texture format or dimensions.");
        const auto copy_start = qpc_seconds();
        D3D11_BOX box{UINT(crop.x), UINT(crop.y), 0, UINT(crop.x+crop.width), UINT(crop.y+crop.height), 1};
        if (swap) {
            winrt::com_ptr<ID3D11Texture2D> target;
            winrt::check_hresult(swap->GetBuffer(0, __uuidof(ID3D11Texture2D), target.put_void()));
            context->CopySubresourceRegion(target.get(), 0, 0, 0, 0, surface.get(), 0, &box);
            const auto hr = swap->Present(1, DXGI_PRESENT_DO_NOT_WAIT);
            if (hr == DXGI_ERROR_WAS_STILL_DRAWING || hr == DXGI_STATUS_OCCLUDED) return false;
            winrt::check_hresult(hr);
            return hr == S_OK;
        }
        context->CopySubresourceRegion(staging.get(), 0, 0, 0, 0, surface.get(), 0, &box);
        const auto copy_end = qpc_seconds();
        D3D11_MAPPED_SUBRESOURCE mapped{};
        winrt::check_hresult(context->Map(staging.get(), 0, D3D11_MAP_READ, 0, &mapped));
        const auto map_end = qpc_seconds();
        row_pitch = mapped.RowPitch;
        if (row_pitch < UINT(crop.width) * 4 || !mapped.pData) {
            context->Unmap(staging.get(), 0);
            throw std::runtime_error("Invalid staging buffer row pitch or data.");
        }
        if (mapped_count) ++*mapped_count;
        staging_bytes = row_pitch * crop.height;
        max_staging_bytes = std::max(max_staging_bytes, staging_bytes);
        capture_color::pack(static_cast<const unsigned char*>(mapped.pData), row_pitch,
                            rgb.data(), crop.width, crop.height, bgr);
        const auto conversion_end = qpc_seconds();
        context->Unmap(staging.get(), 0);
        submit_ms = (copy_end - copy_start) * 1000;
        map_ms = (map_end - copy_end) * 1000;
        convert_ms = (conversion_end - map_end) * 1000;
        return true;
    }

};

struct Settings {
    fs::path root{L"results"};
    std::wstring mailbox, stop_event;
    bool early{};
    bool bgr{};
    int width{640}, height{360}, fps{30}, seconds{3};
    HWND target{};
    bool spatial{}, paint_log{};
    int spatial_rate{30}, phase_rate{30};
    bool phase{};
    DWORD target_pid{};
    bool interactive{}, enabled{}, thermal_only{}, lifecycle{}, info{}, fixture_source{}, exit_hotkey{};
};

Settings arguments(int argc, wchar_t** argv) {
    Settings s;
    for (int i = 1; i < argc; ++i) {
        const std::wstring option = argv[i];
        const auto next = [&] {
            require(i + 1 < argc, "Missing argument value.");
            return std::wstring(argv[++i]);
        };
        const auto integer = [&] {
            const auto value = next();
            size_t used{};
            const int n = std::stoi(value, &used);
            require(used == value.size(), "Expected an integer argument.");
            return n;
        };
        if (option == L"--test-window") s.enabled = true;
        else if (option == L"--fixture-source") s.fixture_source = true;
        else if (option == L"--thermal-only") s.thermal_only = true;
        else if (option == L"--exit-hotkey") s.exit_hotkey = true;
        else if (option == L"--interactive-window") s.interactive = true;
        else if (option == L"--window-info") s.info = true;
        else if (option == L"--window-handle" || option == L"--window-pid") {
            const auto value = next();
            size_t used{};
            const auto number = std::stoull(value, &used, 0);
            require(used == value.size() && number > 0, "Expected a nonzero HWND or process ID.");
            if (option == L"--window-handle") s.target = reinterpret_cast<HWND>(static_cast<uintptr_t>(number));
            else {
                require(number <= MAXDWORD, "Invalid process ID.");
                s.target_pid = static_cast<DWORD>(number);
            }
        }
        else if (option == L"--lifecycle") s.lifecycle = true;
        else if (option == L"--width") s.width = integer();
        else if (option == L"--height") s.height = integer();
        else if (option == L"--phase-pacing") s.phase = true;
        else if (option == L"--spatial-cap") { s.spatial = true; s.spatial_rate = integer(); }
        else if (option == L"--phase-rate") { s.phase = true; s.phase_rate = integer(); }
        else if (option == L"--paint-log") s.paint_log = true;
        else if (option == L"--fps") s.fps = integer();
        else if (option == L"--seconds") s.seconds = integer();
        else if (option == L"--output-dir") s.root = next();
        else if (option == L"--live-mailbox") s.mailbox = next();
        else if (option == L"--early-admission") s.early = true;
        else if (option == L"--direct-bgr") s.bgr = true;
        else if (option == L"--stop-event") s.stop_event = next();
        else throw std::runtime_error("Unknown argument.");
    }
    const auto valid = [](int n) { return n == 0 || n == 30 || n == 45 || n == 60; };
    require(!s.phase || (s.target && valid(s.phase_rate) &&
            (s.spatial ? s.spatial_rate == s.phase_rate : s.early && s.bgr)),
            "Phase rate must match Spatial or use demand-driven Detail.");
    require(!s.spatial || (s.target && s.mailbox.empty() && valid(s.spatial_rate)),
            "Spatial requires an external client and rate 0, 30, 45 or 60.");
    require(!s.paint_log || s.fixture_source, "Paint log requires the controlled fixture.");
    require(!s.early || !s.mailbox.empty(), "Early admission requires a live mailbox.");
    require(!s.bgr || !s.mailbox.empty(), "BGR24 v1 requires a live mailbox.");
    require(!s.interactive || (s.target && s.exit_hotkey && !s.seconds && !s.fixture_source && !s.thermal_only),
            "Interactive mode requires continuous external gameplay.");
    require(!s.exit_hotkey || s.target, "Exit hotkey requires an external source.");
    require(int(s.enabled) + int(s.thermal_only) + int(s.fixture_source) + int(!!s.target) == 1,
            "Select exactly one capture, fixture, or thermal mode.");
    require(!s.info || s.target, "Window info requires an explicitly selected HWND.");
    require(!s.target || (s.target_pid && !s.lifecycle && (s.info || s.spatial || !s.mailbox.empty())),
            "External capture requires the selected process ID and a fixed-size live mailbox.");
    if (s.enabled || s.thermal_only)
        require((s.width == 640 && s.height == 360) || (s.width == 1280 && s.height == 720),
                "Select 640x360 or 1280x720.");
    else
        require(s.width >= 16 && s.height >= 16 && s.width <= 1920 && s.height <= 1080 &&
                (s.spatial || s.width * s.height <= 1024 * 1024 || (s.width == 1600 && s.height == 900)) &&
                (!s.fixture_source || (s.width >= 400 && s.height >= 160)),
                "Unsupported static resolution.");
    require(s.fps == 30 || s.fps == 60 || (s.fixture_source && s.fps == 120), "Select 30/60 FPS or 120 for the fixture source.");
    require((s.target && s.seconds == 0) || (s.seconds >= 2 && s.seconds <= (s.fixture_source ? 180 : s.target ? 60 : 6)), "Duration is outside this mode's bounds.");
    require(s.mailbox.empty() || s.target || (s.enabled && !s.lifecycle && s.width == 640 && s.height == 360),
            "The live mailbox requires the fixed 640x360 test window.");
    return s;
}

void number(std::ostream& out, std::optional<double> value) {
    if (value) out << *value;
    else out << "null";
}

void reading_json(std::ostream& out, const Reading& r) {
    out << "{\"qpc_seconds\":" << r.qpc;
    const auto property = [&](const char* name, auto value) {
        out << ",\"" << name << "\":";
        number(out, value);
    };
    property("acpi_high_precision_tenths_kelvin", r.high_raw);
    property("acpi_coarse_kelvin", r.coarse_kelvin);
    property("acpi_max_celsius", r.temperature);
    property("throttle_reasons", r.throttle);
    property("passive_limit_percent", r.passive);
    property("system_ram_used_bytes", r.ram_used);
    property("process_working_set_bytes", r.working_set);
    property("process_peak_working_set_bytes", r.peak_working_set);
    property("system_cpu_percent", r.cpu);
    property("package_watts", r.power);
    property("capture_process_busiest_gpu_engine_percent", r.gpu_engine);
    out << ",\"safety_valid\":" << r.safety_valid << '}';
}

struct Timing {
    std::vector<double> ms;
    size_t cursor{};
    void add(double value) {
        require(std::isfinite(value) && value >= 0, "Invalid timing samples.");
        if (ms.size() < 8192) ms.push_back(value);
        else ms[cursor++ % 8192] = value;
    }
    void write(std::ostream& out) {
        if (ms.empty()) { out << "null"; return; }
        std::sort(ms.begin(), ms.end());
        const auto p = [&](double rank) { return ms[size_t(std::ceil(rank * ms.size())) - 1]; };
        out << "{\"samples\":" << ms.size() << ",\"mean\":"
            << std::accumulate(ms.begin(), ms.end(), 0.0) / ms.size()
            << ",\"p50\":" << p(.50) << ",\"p95\":" << p(.95) << ",\"p99\":" << p(.99)
            << ",\"median\":" << (ms[(ms.size()-1)/2] + ms[ms.size()/2]) / 2
            << ",\"max\":" << ms.back() << '}';
    }
};

// Python owns the named objects. The mutex covers metadata, pixels and acknowledgement.
class LiveMailbox {
    struct Header {
        uint64_t sequence, acknowledged, marker;
        double paint_qpc, dequeue_qpc, copied_qpc, deadline_qpc;
    };
    static_assert(sizeof(Header) == 56);
    winrt::handle mapping_, mutex_, ready_, stop_, demand_;
    void* view_{};
    size_t payload_bytes_{};

public:
    uint64_t published{}, replaced{}, busy{};
    Timing copy;

    LiveMailbox(const std::wstring& name, size_t payload_bytes, bool early, bool bgr)
        : mapping_(OpenFileMappingW(FILE_MAP_WRITE, FALSE, (name + (bgr ? L".bgr24-v1.pixels" : L".pixels")).c_str())),
          mutex_(OpenMutexW(SYNCHRONIZE | MUTEX_MODIFY_STATE, FALSE, (name + L".mutex").c_str())),
          ready_(OpenEventW(EVENT_MODIFY_STATE, FALSE, (name + L".ready").c_str())),
          stop_(OpenEventW(SYNCHRONIZE, FALSE, (name + L".stop").c_str())), payload_bytes_(payload_bytes) {
        require(bool(mapping_), "Missing pixel mapping or incompatible mailbox format.");
        require(mutex_ && ready_ && stop_, "Could not open live mailbox objects.");
        if (early) {
            demand_.attach(OpenEventW(SYNCHRONIZE | EVENT_MODIFY_STATE, FALSE, (name + L".demand").c_str()));
            require(bool(demand_), "Missing early admission event.");
        }
        view_ = MapViewOfFile(mapping_.get(), FILE_MAP_WRITE, 0, 0, sizeof(Header) + payload_bytes_);
        require(view_ != nullptr, "Could not map the live mailbox.");
    }
    ~LiveMailbox() { if (view_) UnmapViewOfFile(view_); }

    bool stopped() const { return WaitForSingleObject(stop_.get(), 0) == WAIT_OBJECT_0; }

    bool wanted() const {
        const auto code = WaitForSingleObject(demand_.get(), 0);
        require(code == WAIT_OBJECT_0 || code == WAIT_TIMEOUT, "Admission event failed.");
        return code == WAIT_OBJECT_0;
    }

    void publish(const std::vector<unsigned char>& pixels, uint64_t marker,
                 double paint, double dequeue, double deadline) {
        require(pixels.size() == payload_bytes_, "Unexpected size for a live frame.");
        const auto lock = WaitForSingleObject(mutex_.get(), 0);
        if (lock == WAIT_TIMEOUT) { ++busy; return; }
        if (lock == WAIT_ABANDONED) ReleaseMutex(mutex_.get());
        require(lock == WAIT_OBJECT_0, "Live mailbox mutex was lost.");
        // Consume one grant only on publication. Busy writers and invalid markers
        // leave it open for the next surface, even if the consumer is asleep.
        if (demand_ && !ResetEvent(demand_.get())) {
            ReleaseMutex(mutex_.get());
            throw std::runtime_error("Could not acknowledge admission.");
        }
        auto* bytes = static_cast<unsigned char*>(view_);
        Header header{};
        std::memcpy(&header, bytes, sizeof(header));
        if (header.sequence != header.acknowledged) ++replaced;
        const auto started = qpc_seconds();
        std::memcpy(bytes + sizeof(Header), pixels.data(), pixels.size());
        const auto copied = qpc_seconds();
        ++published;
        header = {published, header.acknowledged, marker, paint, dequeue, copied, deadline};
        std::memcpy(bytes, &header, sizeof(header));
        ReleaseMutex(mutex_.get());
        SetEvent(ready_.get());
        copy.add((copied - started) * 1000);
    }
};

struct Run {
    struct Opportunity { uint64_t id; int64_t ns; const char* decision; int64_t returned{}; };
    std::vector<Opportunity> opportunities;
    Opportunity* record(int64_t ns, const char* decision) {
        if (opportunities.size() >= 4096) return nullptr;
        opportunities.push_back({received, ns, decision});
        return &opportunities.back();
    }
    uint64_t received{}, rejected{}, read_back{}, converted{};
    std::array<double, 512> drawn{};
    std::array<bool, 512> seen{};
    uint64_t submitted{}, distinct{}, skipped{}, frames{}, duplicate{}, mismatched{}, regression{}, unknown{};
    unsigned last_id{};
    uint64_t future_surface_timestamps{}, missing_surface_timestamps{};
    int last_width{}, last_height{};
    SizeInt32 changed_size{};
    uint64_t future_after_readback{};
    bool window_closed{};
    double elapsed{}, begin{}, previous_arrival{}, previous_draw{}, last_surface{};
    std::set<std::pair<int, int>> verified_sizes;
    Timing age, interval, source_interval, repaint_latency, submit, map, conversion;
    Timing surface_lead, spatial_age;
};

void run_capture(const Settings& config, Fixture* fixture, Capture& capture, CounterQuery& pdh,
                 Run& run, std::vector<Reading>& readings, const char*& status, LiveMailbox* mailbox,
                 HANDLE stop_event) {
    unsigned id = 0;
    if (fixture) fixture->draw(id);
    int64_t last = -1;
    const bool trace = config.target && config.seconds && (config.spatial || config.early);
    if (trace) run.opportunities.reserve(4096);
    const double setup = qpc_seconds();
    const double begin = setup + 0.50;
    run.begin = begin;
    // A finite sentinel keeps the IPC nanosecond conversion valid.
    const double deadline = config.seconds ? begin + config.seconds : 9e9;
    double next_draw = setup + 1.0 / config.fps;
    double next_sample = config.interactive ? deadline : setup + 1;
    bool resized = false;
    double close_deadline = 0;
    winrt::handle timer{CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,
                                              TIMER_MODIFY_STATE | SYNCHRONIZE)};
    require(bool(timer), "Could not create a high-resolution source pacing timer.");
    struct ExitKey {
        bool registered{};
        ~ExitKey() { if (registered) UnregisterHotKey(nullptr, 1); }
    } exit_key;
    if (config.exit_hotkey) {
        exit_key.registered = RegisterHotKey(nullptr, 1, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_F10) != FALSE;
        require(exit_key.registered, "Ctrl+Alt+F10 is already reserved or unavailable.");
    }
    const HANDLE handles[] = {capture.signals->closed.get(), capture.signals->frame.get(), timer.get()};
    while (true) {
        if (interrupted || (mailbox && mailbox->stopped()) ||
            (stop_event && WaitForSingleObject(stop_event, 0) == WAIT_OBJECT_0)) {
            status = "interrupted"; break;
        }
        MSG msg{};
        bool manual_exit = false;
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
            if ((config.spatial && msg.message == WM_QUIT) || (exit_key.registered && msg.message == WM_HOTKEY && msg.wParam == 1)) manual_exit = true;
            else DispatchMessageW(&msg);
        }
        if (manual_exit) { status = "manual_exit"; break; }
        const auto now = qpc_seconds();
        if (WaitForSingleObject(handles[0], 0) == WAIT_OBJECT_0 || (config.target && !IsWindow(config.target))) {
            run.window_closed = true;
            status = config.target ? "source_closed" : config.lifecycle && close_deadline ? "completed" : "window_closed";
            break;
        }
        DWORD owner{};
        if (config.target && (!GetWindowThreadProcessId(config.target, &owner) || owner != config.target_pid ||
            IsIconic(config.target) || !IsWindowVisible(config.target) ||
            now - (run.last_surface ? run.last_surface : begin) > 3.0)) {
            status = "source_unavailable";
            break;
        }
        if (fixture && !IsWindow(fixture->hwnd()) && !close_deadline) close_deadline = now + 0.5;
        if (!config.interactive && now >= next_sample) {
            if (readings.size() >= 128) readings.erase(readings.begin());
            readings.push_back(sample(pdh));
            if (!readings.back().safe()) { status = "thermal_stop"; break; }
            next_sample = now + 1;
        }
        if (config.lifecycle && !resized && now >= begin + config.seconds / 2.0) {
            fixture->resize(config.width == 640 ? 1280 : 640, config.height == 360 ? 720 : 360);
            resized = true;
        }
        if (config.target && now >= deadline) { status = "completed"; break; }
        if (now >= deadline + 0.15 && !close_deadline) {
            if (!config.lifecycle) { status = "completed"; break; }
            fixture->close();
            close_deadline = now + 0.5;
        }
        if (close_deadline && now >= close_deadline) { status = "closure_event_timeout"; break; }

        if (fixture && now >= next_draw && now < deadline && !close_deadline) {
            const auto behind = static_cast<unsigned>((now - next_draw) * config.fps);
            next_draw += (behind + 1.0) / config.fps;
            const auto submission = qpc_seconds();
            ++id;
            require(id < run.drawn.size(), "Fixture frame capacity exceeded.");
            if (submission >= begin) {
                run.drawn[id] = submission;
                ++run.submitted;
                run.skipped += behind;
                if (run.previous_draw) run.source_interval.add((submission - run.previous_draw) * 1000);
                run.previous_draw = submission;
            }
            fixture->draw(id);
        }

        for (int i = 0; i < pool_depth; ++i) {
            auto frame = capture.pool.TryGetNextFrame();
            if (!frame) break;
            auto dequeued = qpc_seconds();
            // Coalesce only the current pool batch. Never retain a surface across waits.
            if ((config.early || config.spatial) && i == 0 && frame.ContentSize().Width == capture.size.Width &&
                frame.ContentSize().Height == capture.size.Height) {
                if (auto newer = capture.pool.TryGetNextFrame()) {
                    if (dequeued >= begin && dequeued < deadline) {
                        ++run.received;
                        if (trace) run.record(std::llround((dequeued-begin)*1e9), "coalesced");
                        ++run.rejected;
                        if (run.previous_arrival) run.interval.add((dequeued - run.previous_arrival) * 1000);
                        run.previous_arrival = dequeued;
                    }
                    frame.Close();
                    frame = std::move(newer);
                    dequeued = qpc_seconds();
                    ++i;
                }
            }
            const bool measured = dequeued >= begin && dequeued < deadline;
            if (measured) {
                ++run.received;
                run.last_surface = dequeued;
                if (config.early || config.spatial) {
                    if (run.previous_arrival) run.interval.add((dequeued - run.previous_arrival) * 1000);
                    run.previous_arrival = dequeued;
                }
            }
            const auto size = frame.ContentSize();
            const bool surface_changed = size.Width != capture.size.Width || size.Height != capture.size.Height;
            RECT client{};
            if (config.target) client = desktop_client(config.target);
            const bool resized = config.target && (client.right-client.left != capture.crop.width ||
                                                   client.bottom-client.top != capture.crop.height);
            if (surface_changed || resized ||
                (config.target && !capture.crop.same(geometry(config.target, size, client)))) {
                if (measured) ++run.rejected;
                frame.Close();
                if (config.target) {
                    run.changed_size = {int(client.right-client.left), int(client.bottom-client.top)};
                    status = "source_resized";
                    run.elapsed = std::clamp(dequeued - begin, 0.0, deadline - begin);
                    return;
                }
                capture.resize(size);
                break;
            }
            const auto ns = std::llround((dequeued-begin)*1e9);
            const bool due = !config.phase || phase_due(ns, last, config.phase_rate);
            if (config.early && ((!measured && config.target) || (measured && (!due || !mailbox->wanted())))) {
                if (trace && measured) run.record(ns, due ? "no_demand" : "pacing");
                frame.Close();
                if (measured) ++run.rejected;
                continue;
            }
            const auto stamp = frame.SystemRelativeTime().count() * 1e-7;
            double submit{}, map{}, convert{};
            if (config.spatial) {
                // No staging texture, host mailbox, or queue of pending surfaces.
                const auto reason = measured ? capture.blocked(config.target, config.phase ? 0 : config.spatial_rate,
                                                               dequeued, due) : "setup";
                if (reason) {
                    if (measured && trace) run.record(ns, reason);
                    if (measured) ++run.rejected;
                    frame.Close();
                    continue;
                }
                last = ns;
                auto* entry = trace ? run.record(ns, "not_submitted") : nullptr;
                ++run.frames;
                run.last_width = capture.crop.width;
                run.last_height = capture.crop.height;
                if (capture.transfer(frame, submit, map, convert, nullptr, false)) {
                    const double returned = qpc_seconds();
                    if (returned < deadline) ++run.distinct;
                    if (entry) {
                        entry->decision = returned < deadline ? "submitted" : "late";
                        entry->returned = std::llround((returned-begin)*1e9);
                    }
                    run.spatial_age.add((returned - dequeued)*1000);
                }
                frame.Close();
                continue;
            }
            if (measured && config.early) {
                last = ns;
                if (trace) run.record(ns, "readback");
            }
            capture.transfer(frame, submit, map, convert, measured ? &run.read_back : nullptr, config.bgr);
            if (measured) ++run.converted;
            const auto marker = fixture ? capture_color::marker(capture.rgb.data(), size.Width, config.bgr,
                                                                 swatch, background) : std::optional<unsigned>{};
            frame.Close();
            const auto readback_done = qpc_seconds();
            if (dequeued < begin) continue;
            const bool in_window = dequeued < deadline;
            if (in_window) {
                ++run.frames;
                run.last_width = capture.crop.width;
                run.last_height = capture.crop.height;
                if (stamp <= 0) ++run.missing_surface_timestamps;
                else if (dequeued < stamp) {
                    ++run.future_surface_timestamps;
                    run.surface_lead.add((stamp - dequeued) * 1000);
                    if (readback_done < stamp) ++run.future_after_readback;
                }
                else run.age.add((dequeued - stamp) * 1000);
                if (!config.early) {
                    if (run.previous_arrival) run.interval.add((dequeued - run.previous_arrival) * 1000);
                    run.previous_arrival = dequeued;
                }
                run.submit.add(submit);
                run.map.add(map);
                run.conversion.add(convert);
                if (fixture && !marker) ++run.mismatched;
                else run.verified_sizes.emplace(capture.crop.width, capture.crop.height);
            }
            if (!fixture) {
                if (in_window) {
                    ++run.distinct;
                    mailbox->publish(capture.rgb, (config.early || config.spatial) ? run.received : run.distinct, 0, dequeued, deadline);
                }
                continue;
            }
            if (!marker) continue;
            if (*marker > id) { if (in_window) ++run.unknown; continue; }
            if (*marker < run.last_id) { if (in_window) ++run.regression; continue; }
            run.last_id = *marker;
            if (!run.drawn[*marker]) continue;
            if (run.seen[*marker]) { if (in_window) ++run.duplicate; continue; }
            run.seen[*marker] = true;
            ++run.distinct;
            if (in_window && mailbox) mailbox->publish(capture.rgb, *marker, run.drawn[*marker], dequeued, deadline);
            if (dequeued >= run.drawn[*marker])
                run.repaint_latency.add((dequeued - run.drawn[*marker]) * 1000);
        }
        const auto wake = fixture ? std::min({next_sample, close_deadline ? close_deadline : deadline + 0.15,
                                             now < deadline ? next_draw : deadline + 0.15})
                                  : std::min(next_sample, deadline);
        LARGE_INTEGER delay{};
        delay.QuadPart = -std::max(1LL, static_cast<long long>((wake - qpc_seconds()) * 1e7));
        require(SetWaitableTimer(timer.get(), &delay, 0, nullptr, nullptr, FALSE) != 0,
                "Could not arm the source pacing timer.");
        MsgWaitForMultipleObjectsEx(3, handles, 100, QS_ALLINPUT, MWMO_INPUTAVAILABLE);
    }
    run.elapsed = std::clamp(qpc_seconds() - begin, 0.0, deadline - begin);
}

fs::path write_result(const Settings& config, const std::string& contents) {
    fs::create_directories(config.root);
    SYSTEMTIME utc{};
    GetSystemTime(&utc);
    wchar_t name[128]{};
    swprintf_s(name, L"window_capture_%04d%02d%02dT%02d%02d%02d.%03dZ_%lu.json", utc.wYear,
        utc.wMonth, utc.wDay, utc.wHour, utc.wMinute, utc.wSecond, utc.wMilliseconds, GetCurrentProcessId());
    const auto path = config.root / name;
    FILE* file{};
    require(_wfopen_s(&file, path.c_str(), L"wbx") == 0, "Could not create timestamped result file.");
    const bool written = std::fwrite(contents.data(), 1, contents.size(), file) == contents.size();
    const bool closed = std::fclose(file) == 0;
    require(written && closed, "Could not write the full capture result.");
    return path;
}

int animate_fixture(const Settings& config, CounterQuery& pdh) {
    SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    Fixture fixture(config.width, config.height);
    fixture.draw(0);
    std::cout << "Fixture HWND: " << reinterpret_cast<uintptr_t>(fixture.hwnd()) << std::endl;
    const auto deadline = qpc_seconds() + config.seconds;
    auto next = qpc_seconds();
    auto thermal = next + 1;
    unsigned frame = 0;
#ifdef NB_TRACE59
    trace59.reserve(config.fps*config.seconds+2);
#endif
    std::vector<double> paints;
    winrt::handle tick;
    if (config.paint_log || config.fps == 120) {
        tick.attach(CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,
                                          TIMER_MODIFY_STATE | SYNCHRONIZE));
        require(bool(tick), "Could not create fixture pacing timer.");
    }
    if (config.paint_log) paints.reserve(config.fps * config.seconds + 1);
    bool emergency = false;
    while (!interrupted && IsWindow(fixture.hwnd()) && qpc_seconds() < deadline) {
        MSG message{};
        while (PeekMessageW(&message, nullptr, 0, 0, PM_REMOVE)) DispatchMessageW(&message);
        const auto now = qpc_seconds();
        if (!IsWindow(fixture.hwnd())) break;
        if (now >= thermal) {
            if (!sample(pdh).safe()) { emergency = true; break; }
            thermal = now + 1;
        }
        if (now >= next) {
#ifdef NB_TRACE59
            trace59.push_back({next,qpc_seconds(),0,0});
#endif
            fixture.draw(++frame);
#ifdef NB_TRACE59
            trace59.back().returned=qpc_seconds();
#endif
            if (config.paint_log) paints.push_back(qpc_seconds());
            next += (std::floor((now - next) * config.fps) + 1) / config.fps;
        }
        if (tick) {
            const auto handle = tick.get();
            LARGE_INTEGER delay{};
            delay.QuadPart = -std::max(1LL, std::llround((next - qpc_seconds()) * 1e7));
            require(SetWaitableTimer(handle, &delay, 0, nullptr, nullptr, FALSE) != 0,
                    "Could not arm fixture timer.");
            require(MsgWaitForMultipleObjectsEx(1, &handle, 100, QS_ALLINPUT, MWMO_INPUTAVAILABLE)
                    != WAIT_FAILED, "Fixture timer wait failed.");
        } else {
            MsgWaitForMultipleObjectsEx(0, nullptr, 2, QS_ALLINPUT, MWMO_INPUTAVAILABLE);
        }
    }
#ifdef NB_TRACE59
    std::cout<<std::fixed<<std::setprecision(6);
    for(auto p:trace59) std::cout<<1000*p.due<<' '<<1000*p.start<<' '<<1000*p.submit<<' '<<1000*p.returned<<'\n';
#else
    if (config.paint_log) {
        std::ostringstream out;
        out << std::fixed << std::setprecision(9) << "{\"paint_return_qpc_s\":[";
        for (size_t i = 0; i < paints.size(); ++i) out << (i ? "," : "") << paints[i];
        out << "]}\n";
        write_result(config, out.str());
    }
#endif
    if (emergency) return 4;
    return interrupted ? 130 : 0;
}

int execute(const Settings& config) {
    if (config.target)
        require(SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2) != nullptr,
                "Per-monitor DPI awareness unavailable.");
    if (config.info) {
        validate_target(config.target, config.target_pid);
        const auto size = window_item(config.target).Size();
        const auto crop = geometry(config.target, size, desktop_client(config.target));
        std::cout << "{\"resolution_wh\":[" << size.Width << ',' << size.Height
                  << "],\"client_wh\":[" << crop.width << ',' << crop.height
                  << "],\"crop_xywh\":[" << crop.x << ',' << crop.y << ',' << crop.width << ',' << crop.height << "]}\n";
        return 0;
    }
    winrt::handle stop_event{config.stop_event.empty() ? nullptr :
        OpenEventW(SYNCHRONIZE, FALSE, config.stop_event.c_str())};
    require(config.stop_event.empty() || bool(stop_event), "Could not open capture stop event.");
    CounterQuery pdh(!config.interactive);
    std::vector<Reading> readings;
    readings.reserve(20);
    const char* status = "completed";
    std::unique_ptr<Fixture> fixture;
    std::unique_ptr<Capture> capture;
    std::unique_ptr<LiveMailbox> mailbox;
    Run run;
    std::cout << std::boolalpha;
    for (int i = 0; !config.interactive && i < (config.thermal_only ? 5 : 1); ++i) {
        if (i) Sleep(1000);
        readings.push_back(sample(pdh));
        const auto& reading = readings.back();
        if (interrupted || (stop_event && WaitForSingleObject(stop_event.get(), 0) == WAIT_OBJECT_0)) {
            status = "interrupted"; break;
        }
        if (!reading.safety_valid || !reading.safe()) {
            status = reading.safety_valid ? "thermal_stop" : "thermal_unavailable";
            break;
        }
    }
    if (config.fixture_source && std::string_view(status) == "completed") return animate_fixture(config, pdh);
    if ((config.enabled || config.target) && std::string_view(status) == "completed") {
        try {
            if (!config.mailbox.empty())
                mailbox = std::make_unique<LiveMailbox>(config.mailbox, size_t(config.width) * config.height * 3,
                                                        config.early, config.bgr);
            SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
            if (config.target) {
                validate_target(config.target, config.target_pid);
                auto item = window_item(config.target);
                const auto size = item.Size();
                const auto crop = geometry(config.target, size, desktop_client(config.target));
                if (crop.width != config.width || crop.height != config.height) {
                    run.changed_size = {crop.width, crop.height};
                    status = "source_resized";
                } else capture = std::make_unique<Capture>(std::move(item), size, crop, config.spatial ? config.target : nullptr);
            } else {
                fixture = std::make_unique<Fixture>(config.width, config.height);
                capture = std::make_unique<Capture>(window_item(fixture->hwnd()));
            }
            if (capture)
                run_capture(config, fixture.get(), *capture, pdh, run, readings, status, mailbox.get(), stop_event.get());
            if (readings.size() >= 128) readings.erase(readings.begin());
            if (!config.interactive) {
                readings.push_back(sample(pdh));
                if (!readings.back().safe()) status = "thermal_stop";
            }
            const bool dimensions = capture && (config.lifecycle
                ? run.verified_sizes.count({640, 360}) && run.verified_sizes.count({1280, 720}) && run.window_closed
                : capture->recreations == 0 && run.last_width == config.width && run.last_height == config.height);
            if (std::string_view(status) == "completed" &&
                (!run.frames || !run.distinct || run.unknown || run.mismatched || run.regression || !dimensions))
                status = "verification_failed";
        } catch (const winrt::hresult_error& error) {
            std::cerr << "Capture HRESULT 0x" << std::hex << uint32_t(error.code().value) << std::dec
                      << ": " << winrt::to_string(error.message()) << '\n';
            status = "capture_api_error";
        } catch (const std::exception& error) {
            std::cerr << error.what() << '\n';
            status = "capture_error";
        }
    }

    if (run.begin && !run.elapsed && (std::string_view(status) == "capture_error" ||
                                       std::string_view(status) == "capture_api_error"))
        run.elapsed = std::max(0.0, qpc_seconds() - run.begin);
    const auto* c = capture.get();
    std::ostringstream out;
    out << std::boolalpha << std::fixed;
    out.precision(6);
    out << "{\n\"status\":\"" << status << "\",\"test\":\""
        << (config.thermal_only ? "thermal_only" : config.target ? "external_window_capture" :
            config.lifecycle ? "window_lifecycle" : "window_capture")
        << "\",\"target\":\"" << (config.target ? "selected_external_window" : "owned_explicit_test_window")
        << "\",\"readback_path\":\"" << (config.spatial ? "DXGI_stretch_no_host_readback" : "WGC_D3D11_BGRA_to_staging_Map_to_CPU_RGB") << "\","
        << "\n\"source_resolution_wh\":[" << config.width << ',' << config.height << "],\"changed_source_wh\":";
    if (run.changed_size.Width || run.changed_size.Height)
        out << '[' << run.changed_size.Width << ',' << run.changed_size.Height << ']';
    else out << "null";
    if (capture && config.target) {
        const auto c = capture->crop;
        out << ",\"wgc_wh\":[" << capture->size.Width << ',' << capture->size.Height
            << "],\"client_wh\":[" << c.width << ',' << c.height
            << "],\"crop_xywh\":[" << c.x << ',' << c.y << ',' << c.width << ',' << c.height << ']';
    }
    out << ",\"source_target_fps\":";
    if (config.target) out << "null"; else out << config.fps;
    out << ",\"duration_requested_s\":" << config.seconds << ",\"measurement_elapsed_s\":" << run.elapsed
        << ",\"warmup_seconds\":0.5,\"marker_drain_seconds\":" << (config.target ? 0 : 0.15)
        << ",\"measurement_start_qpc_seconds\":" << run.begin
        << ",\"captured_frames\":" << ((config.early || config.spatial) ? run.received : run.frames) << ",\"captured_fps\":";
    number(out, run.elapsed ? std::optional<double>{((config.early || config.spatial) ? run.received : run.frames) / run.elapsed} : std::nullopt);
    if (!run.opportunities.empty()) {
        out << ",\"phase_pacing\":" << config.phase << ",\"opportunities\":[";
        bool first = true;
        for (const auto& e : run.opportunities) {
            if (!first) out << ',';
            first = false;
            out << '[' << e.id << ',' << e.ns << ",\"" << e.decision << "\"," << e.returned << ']';
        }
        out << ']';
    }
    if (config.spatial && c && c->output)
        out << ",\"display_wh\":[" << c->display.right << ',' << c->display.bottom << ']';
    if (config.spatial)
        out << ",\"spatial_processed\":" << run.frames << ",\"spatial_submitted\":" << run.distinct
            << ",\"spatial_skipped\":" << run.rejected;
    if (config.target)
        out << ",\"capture_sequence_count\":" << ((config.early || config.spatial) ? run.received : run.distinct)
            << ",\"source_submissions\":null,\"source_submitted_fps\":null,\"distinct_measured_markers\":null"
            << ",\"source_timer_ticks_skipped\":null,\"submitted_markers_not_observed\":null"
            << ",\"duplicate_measured_markers\":null,\"integrity_failures\":null,\"unknown_markers\":null,\"out_of_order_markers\":null";
    else {
        out << ",\"source_submissions\":" << run.submitted << ",\"source_submitted_fps\":";
        number(out, run.elapsed ? std::optional<double>{run.submitted / run.elapsed} : std::nullopt);
        out << ",\"distinct_measured_markers\":" << run.distinct << ",\"source_timer_ticks_skipped\":" << run.skipped
            << ",\"submitted_markers_not_observed\":" << run.submitted - run.distinct
            << ",\"duplicate_measured_markers\":" << run.duplicate << ",\"integrity_failures\":" << run.mismatched
            << ",\"unknown_markers\":" << run.unknown << ",\"out_of_order_markers\":" << run.regression;
    }
    out
        << ",\"future_surface_timestamps\":" << run.future_surface_timestamps
        << ",\"future_surface_timestamps_after_readback\":" << run.future_after_readback
        << ",\"missing_surface_timestamps\":" << run.missing_surface_timestamps
        << ",\"verified_sizes_wh\":[";
    bool comma = false;
    for (auto [w, h] : run.verified_sizes) {
        if (comma) out << ',';
        out << '[' << w << ',' << h << ']';
        comma = true;
    }
    out << "],\"window_closed_event\":" << run.window_closed << ",\"capabilities\":{\"wgc_session_started\":"
        << bool(c) << ",\"dxgi_output1_available\":";
    if (c) out << c->dxgi_output1;
    else out << "null";
    out << ",\"desktop_duplication_tested\":false,\"adapter_vendor_id\":";
    if (c) out << c->adapter_vendor;
    else out << "null";
    out << ",\"adapter_device_id\":";
    if (c) out << c->adapter_device;
    else out << "null";
    out << "},\"resources\":{\"wgc_pool_depth\":" << pool_depth << ",\"staging_textures\":" << (config.spatial ? 0 : 1) << ",\"pool_recreations\":";
    number(out, c ? std::optional<double>{double(c->recreations)} : std::nullopt);
    out << ",\"max_mapped_staging_footprint_bytes\":";
    number(out, c ? std::optional<double>{double(c->max_staging_bytes)} : std::nullopt);
    out << ",\"max_cpu_rgb_bytes\":";
    number(out, c ? std::optional<double>{double(c->max_rgb_bytes)} : std::nullopt);
    out << ",\"max_fixture_paint_buffer_bytes\":";
    number(out, fixture ? std::optional<double>{double(fixture->peak_bytes())} : std::nullopt);
    out << ",\"gpu_utilization_scope\":\"busiest matched capture process engine, excludes external compositor process\""
        << ",\"npu_utilization\":null,\"npu_utilization_reason\":\"No NPU workload or device monitoring\"},"
        << "\n\"live_mailbox\":";
    if (mailbox) {
        out << "{\"format\":\"" << (config.bgr ? "BGR24-v1" : "RGB24") << "\",\"received\":" << run.received
            << ",\"rejected_before_readback\":" << run.rejected
            << ",\"read_back\":" << run.read_back << ",\"converted\":" << run.converted
            << ",\"published\":" << mailbox->published << ",\"replaced\":" << mailbox->replaced
            << ",\"writer_busy_drops\":" << mailbox->busy << ",\"native_copy_ms\":";
        mailbox->copy.write(out);
        out << '}';
    } else out << "null";
    out << ",\"pdh_last_status_hex\":{";
    comma = false;
    for (const auto& [key, code] : pdh.codes) {
        if (comma) out << ',';
        out << std::quoted(key) << ":\"0x" << std::hex << std::setw(8) << std::setfill('0') << code << std::dec << '"';
        comma = true;
    }
    out << "},\"thermal_instances\":[";
    comma = false;
    for (const auto& zone : pdh.zones) {
        if (comma) out << ',';
        out << std::quoted(winrt::to_string(zone));
        comma = true;
    }
    out << "],\"thermal_affected\":" << std::boolalpha << (config.interactive ? "null" : pdh.thermal_affected ? "true" : "false")
        << ",\"thermal_limits_c\":{\"abort_at_or_above\":" << abort_limit_c << "},\"telemetry\":[";
    for (size_t i = 0; i < readings.size(); ++i) {
        if (i) out << ',';
        reading_json(out, readings[i]);
    }
    out << "],\n\"latency_ms\":{";
    const auto print = [&](const char* name, Timing& timing, bool first = false) {
        if (!first) out << ',';
        out << '\"' << name << "\":";
        timing.write(out);
    };
    print("surface_timestamp_to_dequeue", run.age, true);
    if (config.spatial) print("dequeue_to_present_return", run.spatial_age);
    print("future_surface_lead_at_dequeue", run.surface_lead);
    print("dequeue_interval", run.interval);
    print("source_paint_interval", run.source_interval);
    print("first_observation_from_paint", run.repaint_latency);
    print("d3d_copy_submit", run.submit);
    print("staging_map_wait", run.map);
    print(config.bgr ? "bgra_to_bgr" : "bgra_to_rgb", run.conversion);
    out << "}}\n";
    capture.reset();
    fixture.reset();
    const auto file = write_result(config, out.str());
    std::wcout << L"Result: " << file.wstring() << L"\n";
    std::cout << "Status: " << status << ", frames: " << run.frames << '\n';
    if (std::string_view(status) == "interrupted") return 130;
    if (std::string_view(status) == "source_resized") return 5;
    if (std::string_view(status) == "source_unavailable") return 7;
    if (std::string_view(status) == "source_closed") return 6;
    if (std::string_view(status) == "thermal_unavailable" || std::string_view(status) == "thermal_stop") return 4;
    return std::string_view(status) == "completed" || std::string_view(status) == "manual_exit" ? 0 : 1;
}
} // namespace

int wmain(int argc, wchar_t** argv) {
    try {
        const auto config = arguments(argc, argv);
        require(SetConsoleCtrlHandler(stop_console, TRUE) != 0, "Could not register Ctrl+C handler.");
        winrt::init_apartment(winrt::apartment_type::multi_threaded);
        const int status = execute(config);
        winrt::uninit_apartment();
        return status;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    } catch (const winrt::hresult_error& error) {
        std::cerr << winrt::to_string(error.message()) << '\n';
        return 1;
    }
}
