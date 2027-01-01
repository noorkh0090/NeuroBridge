#pragma once
#include <dxgi1_5.h>
#include <psapi.h>
#include <fstream>
#include <string>
#include "resolve.hpp"

namespace probe {
using Microsoft::WRL::ComPtr;
inline void check(bool ok,int code){if(!ok) ExitProcess(code);}
inline std::string setting(const char* key){
    char value[1024];
    DWORD n=GetEnvironmentVariableA(key,value,sizeof(value));
    check(n && n<sizeof(value),81);
    return std::string(value,n);
}
inline UINT option(const char* key){
    return UINT(std::stoul(setting(key)));
}
inline void permit(char token){
    char c=0; DWORD n=0;
    HANDLE h=GetStdHandle(STD_INPUT_HANDLE);
    check(GetFileType(h)==FILE_TYPE_PIPE && ReadFile(h,&c,1,&n,nullptr) && n==1 && c==token,82);
}
inline UINT64 now(){ LARGE_INTEGER q; QueryPerformanceCounter(&q); return q.QuadPart; }
inline UINT64 cpu(){
    FILETIME a,b,k,u;
    check(GetProcessTimes(GetCurrentProcess(),&a,&b,&k,&u)!=0,83);
    auto ticks=[](FILETIME v){return (UINT64(v.dwHighDateTime)<<32)|v.dwLowDateTime;};
    return ticks(k)+ticks(u);
}
struct Session {
    static const UINT Max=512, Marks=6;
    UINT frame=0, width=option("NB_WIDTH"), mode=option("NB_MODE"), level=option("NB_LEVEL"),
        latency=option("NB_LIMIT"), sync=option("NB_SYNC"), measured=option("NB_COUNT"),
        lifecycle=option("NB_LIFE"), warm=32, tail=48, syncTail=option("NB_DRAIN");
    std::string dir=setting("NB_REPORT")+"\\";
    struct Row {
        UINT64 start,admitted,engine,sceneDone,compose,entered,returned,depth,invocations;
        UINT present;
    } rows[Max]={};
    UINT64 freq=0,g0=0,q0=0,cost=0;
    ComPtr<ID3D12QueryHeap> heap;
    ComPtr<ID3D12Resource> stamps,images;
    ComPtr<ID3D12Fence> fence;
    HANDLE gate=nullptr;
    nb::Resolve provider;
    UINT flags=0, resized=0, focusLost=0, restored=0;
    UINT total() const{return warm+measured+tail;}
    UINT pose() const{return frame%32;}
    Row& row(){return rows[frame];}
    void init(ID3D12Device* d, ID3D12CommandQueue* queue, IDXGISwapChain1* swap){
        check(total()<=Max && measured>=32 && measured%32==0 && mode<=3 && level<3 && sync<=1 && latency<=1,84);
        check((width==1920 && mode<2) || (mode>=2 && (width==1600||width==1536||width==1280)),85);
        if(latency){
            ComPtr<IDXGISwapChain2> chain;
            UINT limit=0;
            check(SUCCEEDED(swap->QueryInterface(IID_PPV_ARGS(&chain))) &&
                  SUCCEEDED(chain->SetMaximumFrameLatency(1)) &&
                  SUCCEEDED(chain->GetMaximumFrameLatency(&limit)) && limit==1,86);
            gate=chain->GetFrameLatencyWaitableObject();
            check(gate!=nullptr,87);
        }
        D3D12_QUERY_HEAP_DESC h={D3D12_QUERY_HEAP_TYPE_TIMESTAMP,total()*Marks};
        check(SUCCEEDED(d->CreateQueryHeap(&h,IID_PPV_ARGS(&heap))),88);
        D3D12_HEAP_PROPERTIES mem={D3D12_HEAP_TYPE_READBACK};
        D3D12_RESOURCE_DESC b={D3D12_RESOURCE_DIMENSION_BUFFER,0,8ull*total()*Marks,1,1,1,
                               DXGI_FORMAT_UNKNOWN,{1,0},D3D12_TEXTURE_LAYOUT_ROW_MAJOR};
        check(SUCCEEDED(d->CreateCommittedResource(&mem,D3D12_HEAP_FLAG_NONE,&b,
              D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&stamps))),89);
        b.Width=4ull*1920*1080*4;
        check(SUCCEEDED(d->CreateCommittedResource(&mem,D3D12_HEAP_FLAG_NONE,&b,
              D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&images))),90);
        check(SUCCEEDED(d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence))) &&
              SUCCEEDED(queue->GetTimestampFrequency(&freq)) && freq,91);
    }
    void start(ID3D12CommandQueue* queue){
        if(!frame) check(SUCCEEDED(queue->GetClockCalibration(&g0,&q0)),92);
        if(frame==warm) cost=cpu();
        row().start=now();
        if(gate) check(WaitForSingleObject(gate,3000)==WAIT_OBJECT_0,93);
        row().admitted=now();
        UINT64 retired=fence->GetCompletedValue();
        check(retired<=frame,94);
        row().depth=frame-retired;
    }
    void mark(ID3D12GraphicsCommandList* list,UINT k){
        list->EndQuery(heap.Get(),D3D12_QUERY_TYPE_TIMESTAMP,frame*Marks+k);
        if(k==Marks-1) list->ResolveQueryData(heap.Get(),D3D12_QUERY_TYPE_TIMESTAMP,frame*Marks,
                                            Marks,stamps.Get(),8ull*frame*Marks);
    }
    // Only after the entire measured window, use the next uninterrupted replay.
    void snapshot(GraphicsContext& ctx, ColorBuffer& bb){
        int index=int(frame)-int(warm+measured);
        if(index<0 || (index>2 && index!=20)) return;
        if(index==20) index=3;
        ctx.TransitionResource(bb,D3D12_RESOURCE_STATE_COPY_SOURCE,true);
        D3D12_TEXTURE_COPY_LOCATION src={},dst={};
        src.pResource=bb.GetResource();
        src.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
        dst.pResource=images.Get();
        dst.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        dst.PlacedFootprint={UINT64(index)*1920*1080*4,{DXGI_FORMAT_R10G10B10A2_UNORM,1920,1080,1,7680}};
        ctx.GetCommandList()->CopyTextureRegion(&dst,0,0,0,&src,nullptr);
    }
    void finish(ID3D12CommandQueue* queue){
        UINT64 gpu,qpc;
        check(SUCCEEDED(queue->GetClockCalibration(&gpu,&qpc)) && fence->GetCompletedValue()==total(),95);
        PROCESS_MEMORY_COUNTERS mem={};
        check(GetProcessMemoryInfo(GetCurrentProcess(),&mem,sizeof(mem))!=0,96);
        std::ofstream f(dir+"ticks.txt");
        f<<freq<<" "<<g0<<" "<<q0<<" "<<gpu<<" "<<qpc<<" "<<mem.WorkingSetSize<<" "<<cost
         <<" "<<flags<<" "<<resized<<" "<<focusLost<<" "<<restored<<"\n";
        UINT64* data;
        check(SUCCEEDED(stamps->Map(0,nullptr,(void**)&data)),97);
        for(UINT i=0;i<total();++i){
            auto& r=rows[i];
            f<<r.start<<" "<<r.admitted<<" "<<r.engine<<" "<<r.sceneDone<<" "<<r.compose<<" "
             <<r.entered<<" "<<r.returned<<" "<<r.depth<<" "<<r.present<<" "<<r.invocations;
            for(UINT k=0;k<Marks;k++) f<<" "<<*data++;
            f<<"\n";
        }
        stamps->Unmap(0,nullptr);
        f.close();
        std::ofstream img(dir+"frames.bin",std::ios::binary);
        check(SUCCEEDED(images->Map(0,nullptr,(void**)&data)),98);
        img.write((char*)data,4*1920*1080*4);
        images->Unmap(0,nullptr);
        img.close();
        check(f.good()&&img.good(),99);
        if(gate) CloseHandle(gate);
        provider.shutdown();
        fence.Reset(); images.Reset(); stamps.Reset(); heap.Reset();
        std::ofstream(dir+"done")<<total();
        permit('Q');
    }
};
inline Session& session(){static Session s;return s;}
}
