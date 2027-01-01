// Diagnostic only. Exercise the app's own handlers during excluded warm-up.
// Do not send system-wide key events or change another window's focus.
if (s.lifecycle && s.frame==8) {
    HWND window=g_hWnd;
    SetWindowLongPtr(window,GWL_STYLE,WS_OVERLAPPEDWINDOW|WS_VISIBLE);
    RECT area={0,0,1600,900};
    AdjustWindowRect(&area,WS_OVERLAPPEDWINDOW,FALSE);
    SetWindowPos(window,nullptr,40,40,area.right-area.left,area.bottom-area.top,
                 SWP_NOZORDER|SWP_FRAMECHANGED);
    probe::check(g_DisplayWidth==1600 && g_DisplayHeight==900,108);
}
if (s.lifecycle && s.frame==16) {
    HWND window=g_hWnd;
    SetFocus(nullptr);
    s.focusLost=(GetFocus()!=window);
    ShowWindow(window,SW_MINIMIZE);
    probe::check(IsIconic(window),109);
    ShowWindow(window,SW_RESTORE);
    SetWindowLongPtr(window,GWL_STYLE,WS_POPUP|WS_VISIBLE);
    SetWindowPos(window,nullptr,0,0,1920,1080,SWP_NOZORDER|SWP_FRAMECHANGED);
    SetFocus(window);
    s.restored=(GetFocus()==window && !IsIconic(window));
    probe::check(g_DisplayWidth==1920 && g_DisplayHeight==1080,110);
}
