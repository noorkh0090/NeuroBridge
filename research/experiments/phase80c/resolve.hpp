#pragma once
#include <d3d12.h>
#include <stdexcept>

// Borrowed bindings. Host owns the queue, state tracker, RTV and descriptor
// lifetimes, including old generations until their last submission retires.
namespace nb {
enum class Method { Identity, Easu };
struct Frame {
    UINT64 id;
    ID3D12Resource *color, *target;
    ID3D12Resource *depth = nullptr, *motion = nullptr;
    float jitterX = 0, jitterY = 0, exposure = 1; // spatial path ignores these
};
struct Resolve {
    ID3D12Device *device = nullptr;
    UINT w=0,h=0,outW=0,outH=0;
    UINT64 last=0;
    Method method=Method::Identity;

    void resize(ID3D12Device* d, Method m, UINT x,UINT y,UINT ox,UINT oy) {
        if(!d || !x || !y || ox>1920 || oy>1080 || x>ox || y>oy ||
           (m==Method::Identity && (x!=ox || y!=oy)))
            throw std::invalid_argument("Unsupported resolution");
        device=d; method=m; w=x; h=y; outW=ox; outH=oy;
    }
    void shutdown(){ *this=Resolve(); }

    // Spatial inputs in pixel SRV state and output in RTV state. Record on
    // the same direct list after host barriers, before restoring Present.
    // The host binds viewport, root signature, t0/t1 and s0. EASU and
    // non-scaled PSOs share a 4-word b0 at the supplied root index.
    void record(ID3D12GraphicsCommandList* list, const Frame& f, UINT root,
                ID3D12PipelineState* native, ID3D12PipelineState* easu) {
        if(!device || !list || f.id<=last || !f.color || !f.target || f.color==f.target)
            throw std::logic_error("Invalid resolve identity");
        auto src=f.color->GetDesc(), dst=f.target->GetDesc();
        auto pso=method==Method::Easu ? easu : native;
        if(!pso || src.Width!=w || src.Height!=h || dst.Width!=outW || dst.Height!=outH ||
           src.SampleDesc.Count!=1 || dst.SampleDesc.Count!=1)
            throw std::logic_error("Resolve binding mismatch");
        UINT constants[]={w,h,outW,outH};
        list->SetPipelineState(pso);
        list->SetGraphicsRoot32BitConstants(root,4,constants,0);
        last=f.id;
    }
};
}
