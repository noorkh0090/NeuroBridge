#pragma once
#include "budget.hpp"

// Per-replay storage. No readback of live shading images during measurement.
// Invocations are resolved separately before, inside, and after opaque scenery.
struct Adaptive80 {
    using Resource=Microsoft::WRL::ComPtr<ID3D12Resource>;
    UINT enabled=probe::option("NB_ADAPT"), target=probe::option("NB_TARGET");
    UINT selected=0, cols=0, rows=0, stride=0, mask=0;
    UINT choices[probe::Session::Max]={};
    UINT64 sampled[probe::Session::Max]={};
    UINT64 last=0, generation=0, *stamps=nullptr;
    Budget80 budget;
    Resource samples, counts, timer;
    Microsoft::WRL::ComPtr<ID3D12QueryHeap> heap;
    static constexpr UINT pairSize=2*sizeof(D3D12_QUERY_DATA_PIPELINE_STATISTICS);
    void init(ID3D12Device* device,UINT rate){
        if(!enabled) return;
        auto& s=probe::session();
        probe::check(!target || ((target==30 || target==45 || target==60) && rate==6),130);
        auto create=[&](Resource& r,UINT size){
            auto desc=s.stamps->GetDesc();
            desc.Width=size;
            D3D12_HEAP_PROPERTIES props={D3D12_HEAP_TYPE_READBACK};
            probe::check(SUCCEEDED(device->CreateCommittedResource(&props,D3D12_HEAP_FLAG_NONE,&desc,
                D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&r))),131);
        };
        cols=s.width/8; rows=(s.width*9/16+7)/8;
        stride=(rows*256+511)&~511u;
        if(rate) create(samples,stride*4);
        create(counts,s.total()*pairSize);
        create(timer,s.total()*16);
        D3D12_QUERY_HEAP_DESC h={D3D12_QUERY_HEAP_TYPE_TIMESTAMP,s.total()*2};
        probe::check(SUCCEEDED(device->CreateQueryHeap(&h,IID_PPV_ARGS(&heap))),132);
        if(target) probe::check(SUCCEEDED(s.stamps->Map(0,nullptr,(void**)&stamps)),133);
    }
    void choose(UINT rate,UINT64 current){
        auto& s=probe::session();
        selected=rate==1?0:rate;
        if(target){
            if(current!=generation){
                generation=current; budget={}; last=s.frame;
            }
            UINT64 done=s.fence->GetCompletedValue();
            probe::check(done<=s.frame,134);
            if(done>last && done>=s.warm+2){
                auto t=stamps+(done-1)*s.Marks;
                LARGE_INTEGER hz; QueryPerformanceFrequency(&hz);
                probe::check(t[5]>t[0],135);
                budget.select(target,(t[5]-t[0])*1000./s.freq,
                    (s.rows[done-1].returned-s.rows[done-2].returned)*1000./hz.QuadPart,s.sync!=0,
                    (t[3]-t[0])*1000./s.freq,
                    (s.width==1280 || s.width==1600) ? 2u : 1u);
                last=done;
            }
            selected=budget.state==0?0:budget.state==1?6:5;
            sampled[s.frame]=last;
        }
        if(enabled) choices[s.frame]=selected;
    }
    void stamp(ID3D12GraphicsCommandList* list,UINT index){
        if(!enabled) return;
        UINT base=probe::session().frame*2;
        list->EndQuery(heap.Get(),D3D12_QUERY_TYPE_TIMESTAMP,base+index);
        if(index) list->ResolveQueryData(heap.Get(),D3D12_QUERY_TYPE_TIMESTAMP,base,2,timer.Get(),8ull*base);
    }
    void segment(GraphicsContext& ctx,ID3D12QueryHeap* ps,UINT i){
        ctx.EndQuery(ps,D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0);
        ctx.ResolveQueryData(ps,D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0,1,counts.Get(),
                            UINT64(probe::session().frame)*pairSize+i*(pairSize/2));
        ctx.BeginQuery(ps,D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0);
    }
    void capture(GraphicsContext& ctx,ColorBuffer& image){
        auto& s=probe::session();
        UINT k=s.frame-s.warm-s.measured;
        if(k==20) k=3;
        else if(k>2) return;
        ctx.TransitionResource(image,D3D12_RESOURCE_STATE_COPY_SOURCE,true);
        D3D12_TEXTURE_COPY_LOCATION dst={},src={};
        dst.pResource=samples.Get();
        dst.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        dst.PlacedFootprint={UINT64(k)*stride,{DXGI_FORMAT_R8_UINT,cols,rows,1,256}};
        src.pResource=image.GetResource();
        ctx.GetCommandList()->CopyTextureRegion(&dst,0,0,0,&src,nullptr);
        mask|=1u<<k;
    }
    void finish(){
        if(!enabled) return;
        auto& s=probe::session();
        if(stamps) s.stamps->Unmap(0,nullptr);
        D3D12_QUERY_DATA_PIPELINE_STATISTICS* ps=nullptr;
        UINT64* t=nullptr;
        probe::check(SUCCEEDED(counts->Map(0,nullptr,(void**)&ps)) &&
                     SUCCEEDED(timer->Map(0,nullptr,(void**)&t)),136);
        std::ofstream out(s.dir+"adaptive.txt");
        out<<cols<<" "<<rows<<" "<<target<<"\n";
        for(UINT i=0;i<s.total();i++){
            const auto pre=ps[2*i].PSInvocations, opaque=ps[2*i+1].PSInvocations;
            out<<pre<<" "<<opaque<<" "<<s.rows[i].invocations<<" "<<t[2*i]<<" "<<t[2*i+1]
               <<" "<<choices[i]<<" "<<sampled[i]<<"\n";
            s.rows[i].invocations+=pre+opaque;
        }
        out.close(); probe::check(out.good(),137);
        counts->Unmap(0,nullptr); timer->Unmap(0,nullptr);
        if(samples){
            char* p=nullptr;
            probe::check(mask==15 && SUCCEEDED(samples->Map(0,nullptr,(void**)&p)),138);
            std::ofstream f(s.dir+"rates.bin",std::ios::binary);
            for(UINT i=0;i<4;i++)
                for(UINT j=0;j<rows;j++) f.write(p+i*stride+j*256,cols);
            f.close(); probe::check(f.good(),139);
            samples->Unmap(0,nullptr);
        }
        samples.Reset(); timer.Reset(); counts.Reset(); heap.Reset();
    }
};
