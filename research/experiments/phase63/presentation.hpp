#pragma once
#include <dcomp.h>

// Keep the original nine-int ABI. 256..279 are GPU play profiles only.
// Low two bits: Sharp, stretch, EASU, EASU + RCAS. Bit 2: smooth.
// Each block of eight selects HWND, DirectComposition or unredirected HWND.
struct PreviewProfile {
    int policy;
    bool play() const { return policy>=256 && policy<280; }
    bool smooth() const { return policy==90 || (play() && (policy&4)); }
    bool composition() const { return policy==93 || (policy>=264 && policy<272); }
    bool unredirected() const { return composition() || policy==94 || (play() && policy>=272); }
    int scaler() const { return play() ? policy%4 : int(policy==89); }
};

// The tree owns the visual until the last submitted resource has retired.
// No per-frame Commit, CPU texture access or second presentation queue.
struct PreviewSurface {
    ComPtr<IDCompositionDevice> device;
    ComPtr<IDCompositionTarget> target;
    ComPtr<IDCompositionVisual> visual;
    ComPtr<IDXGISwapChain3> swap;

    void open(PreviewProfile profile, IDXGIFactory4* factory, IDXGIDevice* dx,
              ID3D12CommandQueue* queue, HWND window, DXGI_SWAP_CHAIN_DESC1 desc) {
        ComPtr<IDXGISwapChain1> chain;
        if(profile.composition()){
            desc.SwapEffect=DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL;
            desc.Scaling=DXGI_SCALING_STRETCH;
            desc.AlphaMode=DXGI_ALPHA_MODE_IGNORE;
            HR(factory->CreateSwapChainForComposition(queue,&desc,nullptr,&chain));
            HR(DCompositionCreateDevice(dx,IID_PPV_ARGS(&device)));
            HR(device->CreateTargetForHwnd(window,TRUE,&target));
            HR(device->CreateVisual(&visual));
            HR(visual->SetContent(chain.Get()));
            HR(target->SetRoot(visual.Get()));
            HR(device->Commit());
        } else {
            HR(factory->CreateSwapChainForHwnd(queue,window,&desc,nullptr,nullptr,&chain));
        }
        HR(chain.As(&swap));
    }
};
