#define wmain unused63
#include "window_capture.cpp"
#undef wmain

bool safety63(){
    thread_local CounterQuery query;
    return sample(query).safe();
}
D3D11_BOX crop63(HWND hwnd,int w,int h,int sw,int sh){
    auto c=geometry(hwnd,{sw,sh},desktop_client(hwnd));
    require(c.width==w&&c.height==h,"Source client size changed");
    return {UINT(c.x),UINT(c.y),0,UINT(c.x+w),UINT(c.y+h),1};
}
static thread_local std::unique_ptr<Window> display63;
HWND open63(HWND hwnd,int w,int h,bool visible,bool noRedirect){
    struct Size {int width,height;};
    display63=std::make_unique<Window>(Size{w,h},true,true,hwnd,noRedirect);
    auto out=display63->hwnd;
    SetWindowTextW(out,L"NeuroBridge");
    if(visible) ShowWindow(out,SW_SHOWNOACTIVATE);
    return out;
}
void close63(){
    display63.reset();
    UnregisterClassW(L"NeuroBridgeESPCNOutput",GetModuleHandleW(nullptr));
}
