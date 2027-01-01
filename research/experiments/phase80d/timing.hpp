#pragma once
#include "early.hpp"
#include "Depth80.h"

// The host retains its native graphics queue, state tracker, PS statistics
// and final presentation fence. This second query heap measures pass boundaries.
namespace early {
using Microsoft::WRL::ComPtr;
using probe::check;
struct Trace {
    static constexpr UINT Count=9;
    UINT arm=probe::option("NB_ARM");
    UINT64 generation=1;
    D3D12_FEATURE_DATA_D3D12_OPTIONS6 vrs{};
    ComPtr<ID3D12QueryHeap> queries;
    ComPtr<ID3D12Resource> times;
    RootSignature sig;
    ComputePSO pack{L"Depth features"};
    Record records[probe::Session::Max]={};
    Record& current(){return records[probe::session().frame];}

    void init(ID3D12Device* device, ID3D12CommandQueue* q){
        auto& s=probe::session();
        check(arm<Pack || (s.width==1280 && s.mode==2),112);
        check(SUCCEEDED(device->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS6,&vrs,sizeof(vrs))),113);
        D3D12_QUERY_HEAP_DESC h={D3D12_QUERY_HEAP_TYPE_TIMESTAMP,s.total()*Count};
        check(SUCCEEDED(device->CreateQueryHeap(&h,IID_PPV_ARGS(&queries))),114);
        auto b=s.stamps->GetDesc();
        b.Width=8ull*h.Count;
        D3D12_HEAP_PROPERTIES mem={D3D12_HEAP_TYPE_READBACK};
        check(SUCCEEDED(device->CreateCommittedResource(&mem,D3D12_HEAP_FLAG_NONE,&b,
                D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&times))),115);
        if(arm>=Pack){
            sig.Reset(3,0);
            sig[0].InitAsConstants(0,1);
            sig[1].InitAsDescriptorRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,0,1);
            sig[2].InitAsBufferUAV(0);
            sig.Finalize(L"Early depth");
            pack.SetRootSignature(sig);
            pack.SetComputeShader(Depth80,sizeof(Depth80));
            pack.Finalize();
        }
        init80(device,q,arm);
    }
    void mark(ID3D12GraphicsCommandList* list,UINT k){
        UINT at=probe::session().frame*Count;
        list->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,at+k);
        if(k==Count-1) list->ResolveQueryData(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,at,Count,
                                             times.Get(),8ull*at);
    }
    void produce(GraphicsContext& gfx,DepthBuffer& depth,float zMagic){
        auto& r=current();
        auto& s=probe::session();
        r.id=s.frame+1;
        r.generation=generation;
        ID3D12Resource* input=nullptr;
        if(arm>=Pack) input=reserve80(&r,s.fence->GetCompletedValue());
        if(input){
            auto& ctx=gfx.GetComputeContext();
            ctx.TransitionResource(depth,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
            ctx.SetRootSignature(sig);
            ctx.SetPipelineState(pack);
            ctx.SetConstant(0,0,zMagic);
            ctx.SetDynamicDescriptor(1,0,depth.GetDepthSRV());
            auto list=ctx.GetCommandList();
            list->SetComputeRootUnorderedAccessView(2,input->GetGPUVirtualAddress());
            ctx.Dispatch(10,18,1);
            // A UAV barrier publishes the placed buffer. No GPU access again
            // before the worker terminates and the frame fence retires.
            D3D12_RESOURCE_BARRIER barrier={};
            barrier.Type=D3D12_RESOURCE_BARRIER_TYPE_UAV;
            barrier.UAV.pResource=input;
            list->ResourceBarrier(1,&barrier);
        }
        mark(gfx.GetCommandList(),1);
        if(arm>=Split){
            r.beforeFlush=probe::now();
            gfx.Flush(false);
            r.afterFlush=probe::now();
            if(input) submit80(&r);
        }
        mark(gfx.GetCommandList(),2);
        r.ao=probe::now();
    }
    void finish(){
        auto& s=probe::session();
        close80(s.dir.c_str());
        UINT64* data;
        check(SUCCEEDED(times->Map(0,nullptr,(void**)&data)),116);
        std::ofstream f(s.dir+"early.txt");
        f<<arm<<" "<<int(vrs.VariableShadingRateTier)<<" "<<vrs.ShadingRateImageTileSize
         <<" "<<vrs.AdditionalShadingRatesSupported<<"\n";
        for(UINT i=0;i<s.total();++i){
            const auto& r=records[i];
            f<<r.id<<" "<<r.generation<<" "<<r.slot<<" "<<r.beforeFlush<<" "<<r.afterFlush<<" "
             <<r.published<<" "<<r.wake<<" "<<r.submit<<" "<<r.returned<<" "<<r.callback<<" "
             <<r.terminal<<" "<<r.ao<<" "<<r.shading<<" "<<r.dof<<" "<<r.post<<" "<<r.decision
             <<" "<<r.hit<<" "<<r.consumed;
            for(UINT k=0;k<Count;++k) f<<" "<<*data++;
            f<<"\n";
        }
        f.close();
        check(f.good(),117);
        times->Unmap(0,nullptr);
        times.Reset();
        queries.Reset();
    }
};
inline Trace& trace(){static Trace t;return t;}
}
