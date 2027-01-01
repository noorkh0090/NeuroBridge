#pragma once
// Shared by the two Windows executables inside their anonymous namespaces.
void output_check(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}
LRESULT CALLBACK output_proc(HWND window, UINT msg, WPARAM wp, LPARAM lp) {
    if (msg == WM_DESTROY) {
        PostQuitMessage(0);
        return 0;
    }
    if (msg == WM_MOUSEACTIVATE) return MA_NOACTIVATE;
    return DefWindowProcW(window, msg, wp, lp);
}

constexpr RECT game_rect(RECT monitor, int w=16, int h=9) {
    const LONG mw = std::min(1920L, monitor.right-monitor.left);
    const LONG mh = std::min(1080L, monitor.bottom-monitor.top);
    const LONG width = std::min(mw, (mh*w+h/2)/h);
    const LONG height = std::min(mh, (mw*h+w/2)/w);
    const LONG left = monitor.left + (monitor.right-monitor.left-width)/2;
    const LONG top = monitor.top + (monitor.bottom-monitor.top-height)/2;
    return {left,top,left+width,top+height};
}
static_assert(game_rect({0,0,3840,2160}).left == 960);
static_assert(game_rect({0,0,1920,1080},1360,768).right == 1916);
static_assert(game_rect({0,0,1920,1080},1366,768).bottom == 1079);
static_assert(game_rect({0, 0, 1920, 1080}).bottom == 1080);
static_assert(game_rect({0, 0, 2560, 1080}).left == 320);
static_assert(game_rect({-1280, 0, 0, 1024}).top == 152);
static_assert(game_rect({-1280, 0, 0, 1024}).left == -1280);

struct Window {
    HWND hwnd{};
    template<class S> Window(S surface, bool general, bool borderless, HWND source, bool noRedirect=false) {
        SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        HINSTANCE instance = GetModuleHandleW(nullptr);
        WNDCLASSW cls{};
        cls.lpfnWndProc = output_proc;
        cls.hInstance = instance;
        cls.lpszClassName = L"NeuroBridgeESPCNOutput";
        output_check(RegisterClassW(&cls), "Could not register output window.");
        const DWORD style = borderless ? WS_POPUP : WS_OVERLAPPEDWINDOW;
        RECT rect{0, 0, surface.width, surface.height};
        if (source) {
            MONITORINFO monitor{sizeof(MONITORINFO)};
            output_check(
                  GetMonitorInfoW(MonitorFromWindow(source, MONITOR_DEFAULTTONULL), &monitor),
                  "Game output requires visible source monitor.");
            rect = game_rect(monitor.rcMonitor, surface.width, surface.height);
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
        const DWORD extended = WS_EX_NOACTIVATE | (source ? game_style : 0) |
            (noRedirect ? WS_EX_NOREDIRECTIONBITMAP : 0);
        hwnd = CreateWindowExW(extended, cls.lpszClassName, L"NeuroBridge ESPCN Output", style,
            source ? rect.left : borderless ? 0 : general ? CW_USEDEFAULT : 647,
            source ? rect.top : borderless ? 0 : general ? CW_USEDEFAULT : 16,
            rect.right - rect.left, rect.bottom - rect.top, nullptr, nullptr, instance, nullptr);
        output_check(hwnd, "Could not create output window.");
        if (source && !SetLayeredWindowAttributes(hwnd, 0, 255, LWA_ALPHA)) {
            DestroyWindow(hwnd);
            throw std::runtime_error("Could not configure click-through presentation.");
        }
        if (!source) ShowWindow(hwnd, SW_SHOWNOACTIVATE);
    }
    ~Window() { if (IsWindow(hwnd)) DestroyWindow(hwnd); }
};
