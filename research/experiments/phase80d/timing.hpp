#pragma once
#include "early.hpp"
#include "Depth80.h"
#include "Gpu80.h"
#include "Fused80.h"
#include "Local80.h"
#include "Rate80.h"

// The host retains its native graphics queue, state tracker, PS statistics
// and final presentation fence. This second query heap measures pass boundaries.
namespace early {
using Microsoft::WRL::ComPtr;
using probe::check;
#include "adaptive.hpp"
struct Trace {
    Adaptive80 adaptive;
    static constexpr UINT Count=9;
    UINT arm=probe::option("NB_ARM");
    UINT calibrate=probe::option("NB_CAL");
    UINT64 generation=1;
    UINT rate=probe::option("NB_RATE");
    bool fused=probe::option("NB_FUSE")!=0;
    ID3D12Resource* input=nullptr;
    bool produced=false;
    D3D12_FEATURE_DATA_D3D12_OPTIONS6 vrs{};
    ComPtr<ID3D12QueryHeap> queries;
    ComPtr<ID3D12Resource> times;
    ComPtr<ID3D12Resource> samples;
    static constexpr UINT Input=4*90*160*2, Output=90*160*2;
    UINT copied[2]={};
    RootSignature sig;
    ComputePSO pack{L"Depth features"};
    Record records[probe::Session::Max]={};
    Record& current(){return records[probe::session().frame];}

    void init(ID3D12Device* device, ID3D12CommandQueue* q){
        auto& s=probe::session();
        check(!fused || ((needsPack(arm) || rate) && s.level>0),122);
        check(!needsPack(arm) || (s.width==1280 && s.mode==2),112);
        check(SUCCEEDED(device->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS6,&vrs,sizeof(vrs))),113);
        check(rate==(arm==FullRate?1u:arm==Coarse?5u:arm==Half?4u:arm==Mixed?6u:0u),129);
        if(rate){
            check(fused && s.level==2 && (adaptive.enabled || (s.width==1280 && s.mode==2)) &&
                  vrs.VariableShadingRateTier==D3D12_VARIABLE_SHADING_RATE_TIER_2 &&
                  vrs.ShadingRateImageTileSize==8,126);
            D3D12_FEATURE_DATA_FORMAT_SUPPORT fmt={DXGI_FORMAT_R8_UINT};
            check(SUCCEEDED(device->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT,&fmt,sizeof(fmt))) &&
                  (fmt.Support2&D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE),127);
        }
        D3D12_QUERY_HEAP_DESC h={D3D12_QUERY_HEAP_TYPE_TIMESTAMP,s.total()*Count};
        check(SUCCEEDED(device->CreateQueryHeap(&h,IID_PPV_ARGS(&queries))),114);
        auto b=s.stamps->GetDesc();
        b.Width=8ull*h.Count;
        D3D12_HEAP_PROPERTIES mem={D3D12_HEAP_TYPE_READBACK};
        check(SUCCEEDED(device->CreateCommittedResource(&mem,D3D12_HEAP_FLAG_NONE,&b,
                D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&times))),115);
        if(needsPack(arm)){
            b.Width=4*(Input+Output);
            check(SUCCEEDED(device->CreateCommittedResource(&mem,D3D12_HEAP_FLAG_NONE,&b,
                    D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&samples))),118);
        }
        if(needsPack(arm) || rate){
            if(fused){
                // Preserve the first four SSAO parameters, bind the export at u5.
                sig.Reset(5,0);
                sig[0].InitAsConstants(0,4);
                sig[1].InitAsConstantBuffer(1);
                sig[2].InitAsDescriptorRange(D3D12_DESCRIPTOR_RANGE_TYPE_UAV,0,5);
                sig[3].InitAsDescriptorRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,0,5);
                if(rate) sig[4].InitAsDescriptorRange(D3D12_DESCRIPTOR_RANGE_TYPE_UAV,6,1);
                else sig[4].InitAsBufferUAV(5);
            }else{
                sig.Reset(3,0);
                sig[0].InitAsConstants(0,1);
                sig[1].InitAsDescriptorRange(D3D12_DESCRIPTOR_RANGE_TYPE_SRV,0,1);
                sig[2].InitAsBufferUAV(0);
            }
            sig.Finalize(L"Early depth");
            pack.SetRootSignature(sig);
            if(rate) pack.SetComputeShader(Rate80,sizeof(Rate80));
            else if(fused && arm==GpuMap) pack.SetComputeShader(Local80,sizeof(Local80));
            else if(fused) pack.SetComputeShader(Fused80,sizeof(Fused80));
            else if(arm==GpuMap) pack.SetComputeShader(Gpu80,sizeof(Gpu80));
            else pack.SetComputeShader(Depth80,sizeof(Depth80));
            pack.Finalize();
        }
        adaptive.init(device,rate);
        init80(device,q,arm);
    }
    static void barrier(ID3D12GraphicsCommandList* list,ID3D12Resource* r,
                        D3D12_RESOURCE_STATES from,D3D12_RESOURCE_STATES to){
        D3D12_RESOURCE_BARRIER b={};
        b.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
        b.Transition={r,D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES,from,to};
        list->ResourceBarrier(1,&b);
    }
    void sample(ID3D12GraphicsCommandList* list,ID3D12Resource* buffer,UINT out){
        auto& s=probe::session();
        if(s.frame<s.warm+s.measured) return;
        UINT at=s.frame-s.warm-s.measured;
        if(at==20) at=3;
        else if(at>2) return;
        constexpr auto uav=D3D12_RESOURCE_STATE_UNORDERED_ACCESS;
        constexpr auto read=D3D12_RESOURCE_STATE_COPY_SOURCE;
        barrier(list,buffer,uav,read);
        list->CopyBufferRegion(samples.Get(),at*(Input+Output)+(out?Input:0),buffer,0,out?Output:Input);
        barrier(list,buffer,read,uav);
        copied[out]|=1u<<at;
    }
    void mark(ID3D12GraphicsCommandList* list,UINT k){
        UINT at=probe::session().frame*Count;
        list->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,at+k);
        if(k==Count-1) list->ResolveQueryData(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,at,Count,
                                             times.Get(),8ull*at);
    }
    void reserve(){
        auto& r=current();
        auto& s=probe::session();
        r.id=s.frame+1;
        r.generation=generation;
        adaptive.choose(rate,generation);
        produced=false;
        input=needsPack(arm)?reserve80(&r,s.fence->GetCompletedValue()):nullptr;
    }
    void produce(GraphicsContext& gfx,DepthBuffer& depth,float zMagic){
        auto& r=current();
        if(input && !fused){
            check(depth.GetWidth()==1280 && depth.GetHeight()==720,123);
            auto& ctx=gfx.GetComputeContext();
            ctx.TransitionResource(depth,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
            ctx.SetRootSignature(sig);
            ctx.SetPipelineState(pack);
            ctx.SetConstant(0,0,zMagic);
            ctx.SetDynamicDescriptor(1,0,depth.GetDepthSRV());
            auto list=ctx.GetCommandList();
            list->SetComputeRootUnorderedAccessView(2,input->GetGPUVirtualAddress());
            ctx.Dispatch(10,18,1);
            produced=true;
        }
        if(input || rate) check(produced,124);
        if(input){
            auto list=gfx.GetCommandList();
            // A UAV barrier publishes the placed buffer. No GPU access again
            // before the worker terminates and the frame fence retires.
            D3D12_RESOURCE_BARRIER barrier={};
            barrier.Type=D3D12_RESOURCE_BARRIER_TYPE_UAV;
            barrier.UAV.pResource=input;
            list->ResourceBarrier(1,&barrier);
            if(arm!=GpuMap) sample(list,input,0);
        }
        mark(gfx.GetCommandList(),1);
        if(needsSplit(arm)){
            r.beforeFlush=probe::now();
            gfx.Flush(false);
            r.afterFlush=probe::now();
        }
        if(input) submit80(&r);
        mark(gfx.GetCommandList(),2);
        if(!fused) r.ao=probe::now();
    }
    void finish(){
        auto& s=probe::session();
        close80(s.dir.c_str());
        adaptive.finish();
        if(samples){
            // Write only initialized tensor bytes for valid samples.
            char* p;
            check(SUCCEEDED(samples->Map(0,nullptr,(void**)&p)),119);
            std::ofstream file(s.dir+"tiles.bin",std::ios::binary);
            file.write((char*)copied,sizeof(copied));
            for(UINT i=0;i<4;i++,p+=Input+Output){
                if(copied[0]&(1<<i)) file.write(p,Input);
                if(copied[1]&(1<<i)) file.write(p+Input,Output);
            }
            file.close();
            check(file.good(),120);
            samples->Unmap(0,nullptr);
            samples.Reset();
        }
        UINT64* data;
        check(SUCCEEDED(times->Map(0,nullptr,(void**)&data)),116);
        std::ofstream f(s.dir+"early.txt");
        f<<arm<<" "<<int(vrs.VariableShadingRateTier)<<" "<<vrs.ShadingRateImageTileSize
         <<" "<<vrs.AdditionalShadingRatesSupported<<" "<<rate<<"\n";
        for(UINT i=0;i<s.total();++i){
            const auto& r=records[i];
            f<<r.id<<" "<<r.generation<<" "<<r.slot<<" "<<r.beforeFlush<<" "<<r.afterFlush<<" "
             <<r.published<<" "<<r.wake<<" "<<r.submit<<" "<<r.returned<<" "<<r.callback<<" "
             <<r.terminal<<" "<<r.ao<<" "<<r.shading<<" "<<r.dof<<" "<<r.post<<" "<<r.decision
             <<" "<<r.hit<<" "<<r.consumed;
            for(UINT k=0;k<Count;++k) f<<" "<<*data++;
            f<<" "<<r.retired<<"\n";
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
