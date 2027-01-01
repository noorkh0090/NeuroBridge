// Reuse Lab's graphics pipeline, texture utilities and device objects only.
// No Phase 65 VRS setup, external binaries or synchronous per-frame submit.
#include <windows.h>
#include <psapi.h>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <array>
#include <vector>
#include "../phase65/raster.cpp"
#include "resolve.hpp"

namespace fs=std::filesystem;
constexpr auto Present=D3D12_RESOURCE_STATE_PRESENT;
constexpr UINT buffers=3, stamps=5;
static void require(bool b,const char* why){if(!b) throw std::runtime_error(why);}
static UINT64 tick(){LARGE_INTEGER v; QueryPerformanceCounter(&v); return v.QuadPart;}
static double cpu(){
    FILETIME a,b,k,u;
    require(GetProcessTimes(GetCurrentProcess(),&a,&b,&k,&u),"CPU times");
    auto ticks=[](FILETIME v){return (UINT64(v.dwHighDateTime)<<32)|v.dwLowDateTime;};
    return (ticks(k)+ticks(u))/10000.;
}
static void compile(const fs::path& root){
    const char* entry[]={"gardenVS","gardenPS","hudVS","hudPS","easu"};
    for(int i=0;i<5;i++){
        Blob log;
        auto file=root/(i==4?"phase78a/easu.hlsl":"phase80b/garden.hlsl");
        auto status=D3DCompileFromFile(file.c_str(),nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,
            entry[i],i==4?"cs_5_1":i%2?"ps_5_1":"vs_5_1",D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&shaders[i],&log);
        if(log) std::cerr<<(char*)log->GetBufferPointer();
        CHECK(status);
    }
}
struct Row {
    UINT64 start,admit,ready,execute,entered,returned,outstanding;
    UINT presentId;
};
struct Host:Lab {
    ComPtr<IDXGISwapChain3> swap;
    struct Flight { ComPtr<ID3D12CommandAllocator> allocator; Res back; UINT64 done=0; };
    Flight flight[buffers];
    HANDLE capacity=nullptr;
    UINT width,height,step,flags=0;
    HWND window=nullptr;
    Spatial easu;
    Res scaled;
    UINT64 originGpu,originCpu;
    size_t statsOffset;
    ~Host(){
        if(capacity) CloseHandle(capacity);
        if(window) DestroyWindow(window);
    }
    D3D12_CPU_DESCRIPTOR_HANDLE view(UINT n){
        auto h=rtv->GetCPUDescriptorHandleForHeapStart();
        h.ptr+=step*n;
        return h;
    }
    void setup(UINT w,UINT latency,UINT sync,UINT total){
        width=w; height=w*9/16;
        ComPtr<IDXGIFactory5> factory;
        CHECK(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
        for(UINT i=0;!device;i++){
            ComPtr<IDXGIAdapter1> adapter;
            CHECK(factory->EnumAdapters1(i,&adapter));
            DXGI_ADAPTER_DESC1 a{};
            CHECK(adapter->GetDesc1(&a));
            if(a.VendorId==0x8086&&!(a.Flags&DXGI_ADAPTER_FLAG_SOFTWARE))
                CHECK(D3D12CreateDevice(adapter.Get(),D3D_FEATURE_LEVEL_12_0,IID_PPV_ARGS(&device)));
        }
        D3D12_COMMAND_QUEUE_DESC q{};
        CHECK(device->CreateCommandQueue(&q,IID_PPV_ARGS(&queue)));
        CHECK(queue->GetTimestampFrequency(&hz));
        require(hz!=0,"No timestamp clock");
        CHECK(device->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));
        event=CreateEvent(nullptr,FALSE,FALSE,nullptr);
        require(event,"Fence event");
        window=CreateWindowW(L"STATIC",L"NeuroBridge raster garden",WS_POPUP|WS_VISIBLE,
            0,0,W,H,nullptr,nullptr,GetModuleHandle(nullptr),nullptr);
        require(window,"Window creation");
        DXGI_SWAP_CHAIN_DESC1 sc{};
        sc.Width=W; sc.Height=H; sc.Format=RGBA;
        sc.SampleDesc.Count=1; sc.BufferCount=buffers; sc.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;
        sc.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD;
        BOOL tearing=FALSE;
        if(!sync&&SUCCEEDED(factory->CheckFeatureSupport(DXGI_FEATURE_PRESENT_ALLOW_TEARING,&tearing,sizeof tearing))&&tearing){
            sc.Flags=DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING;
            flags=DXGI_PRESENT_ALLOW_TEARING;
        }
        if(latency) sc.Flags|=DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT;
        ComPtr<IDXGISwapChain1> chain;
        CHECK(factory->CreateSwapChainForHwnd(queue.Get(),window,&sc,nullptr,nullptr,&chain));
        CHECK(chain.As(&swap));
        if(latency){
            CHECK(swap->SetMaximumFrameLatency(latency));
            UINT actual;
            CHECK(swap->GetMaximumFrameLatency(&actual));
            capacity=swap->GetFrameLatencyWaitableObject();
            require(capacity&&actual==latency,"Frame latency contract");
        }
        D3D12_DESCRIPTOR_HEAP_DESC heap{D3D12_DESCRIPTOR_HEAP_TYPE_RTV,buffers+1};
        CHECK(device->CreateDescriptorHeap(&heap,IID_PPV_ARGS(&rtv)));
        step=device->GetDescriptorHandleIncrementSize(heap.Type);
        heap={D3D12_DESCRIPTOR_HEAP_TYPE_DSV,1};
        CHECK(device->CreateDescriptorHeap(&heap,IID_PPV_ARGS(&dsv)));
        heap={D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV,3,D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE};
        CHECK(device->CreateDescriptorHeap(&heap,IID_PPV_ARGS(&views)));
        stride=device->GetDescriptorHandleIncrementSize(heap.Type);
        for(UINT i=0;i<buffers;i++){
            auto& f=flight[i];
            CHECK(device->CreateCommandAllocator(q.Type,IID_PPV_ARGS(&f.allocator)));
            CHECK(swap->GetBuffer(i,IID_PPV_ARGS(&f.back)));
            auto b=f.back->GetDesc();
            require(b.Width==W&&b.Height==H&&b.Format==RGBA,"Output mismatch");
            device->CreateRenderTargetView(f.back.Get(),nullptr,view(i));
        }
        alloc=flight[0].allocator;
        CHECK(device->CreateCommandList(0,q.Type,alloc.Get(),nullptr,IID_PPV_ARGS(&cmd)));
        if(w!=W){
            color=resource(w,height,RGBA,D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET,RT);
            scaled=resource(W,H,RGBA,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS,UAV);
            device->CreateRenderTargetView(color.Get(),nullptr,view(buffers));
            easu.init(*this,color.Get(),scaled.Get());
        }
        depth=resource(w,height,DXGI_FORMAT_D32_FLOAT,D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL,
                       D3D12_RESOURCE_STATE_DEPTH_WRITE);
        device->CreateDepthStencilView(depth.Get(),nullptr,dsv->GetCPUDescriptorHandleForHeapStart());
        auto rt=(color?color:flight[0].back)->GetDesc(),z=depth->GetDesc();
        require(rt.Width==w&&rt.Height==height&&z.Width==w&&z.Height==height,"Wrong internal extent");
        pipeline(false);
        tex=resource(256,256,RGBA,D3D12_RESOURCE_FLAG_NONE,Dst);
        device->CreateShaderResourceView(tex.Get(),nullptr,views->GetCPUDescriptorHandleForHeapStart());
        upload=resource(256*256*4,0,DXGI_FORMAT_UNKNOWN,D3D12_RESOURCE_FLAG_NONE,
                        D3D12_RESOURCE_STATE_GENERIC_READ,D3D12_HEAP_TYPE_UPLOAD);
        BYTE* data;
        CHECK(upload->Map(0,nullptr,(void**)&data));
        for(int y=0;y<256;y++) for(int x=0;x<256;x++){
            *data++=BYTE(128+100*sin(x*.392699));
            *data++=BYTE(128+100*cos(y*.392699));
            *data++=(x%32<2||y%32<2)?92:BYTE(185+((x/8+y/8)%2)*44);
            *data++=255;
        }
        upload->Unmap(0,nullptr);
        copy(tex,upload,true);
        transition(tex.Get(),Dst,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
        submit(Clock::now());
        D3D12_QUERY_HEAP_DESC desc{D3D12_QUERY_HEAP_TYPE_TIMESTAMP,total*stamps};
        CHECK(device->CreateQueryHeap(&desc,IID_PPV_ARGS(&timer)));
        desc={D3D12_QUERY_HEAP_TYPE_PIPELINE_STATISTICS,1};
        CHECK(device->CreateQueryHeap(&desc,IID_PPV_ARGS(&stats)));
        statsOffset=total*stamps*8;
        queries=resource(UINT(statsOffset+sizeof(D3D12_QUERY_DATA_PIPELINE_STATISTICS)),0,DXGI_FORMAT_UNKNOWN,
                         D3D12_RESOURCE_FLAG_NONE,Dst,D3D12_HEAP_TYPE_READBACK);
        CHECK(queue->GetClockCalibration(&originGpu,&originCpu));
    }
    void wait(UINT64 value){
        if(fence->GetCompletedValue()<value){
            CHECK(fence->SetEventOnCompletion(value,event));
            require(WaitForSingleObject(event,3000)==WAIT_OBJECT_0,"GPU timeout");
        }
        CHECK(device->GetDeviceRemovedReason());
        require(fence->GetCompletedValue()>=value,"Incomplete GPU frame");
    }
    void extent(UINT w,UINT h){
        D3D12_VIEWPORT vp{0,0,float(w),float(h),0,1};
        D3D12_RECT rect{0,0,LONG(w),LONG(h)};
        cmd->RSSetViewports(1,&vp);
        cmd->RSSetScissorRects(1,&rect);
    }
    void draw(UINT i,UINT frame,UINT light,UINT sync,Row* row){
        if(row){
            row->start=tick();
            MSG msg{};
            while(PeekMessage(&msg,nullptr,0,0,PM_REMOVE)) DispatchMessage(&msg);
            RECT r{}; DWORD bytes;
            require(PeekNamedPipe(GetStdHandle(STD_INPUT_HANDLE),nullptr,0,nullptr,&bytes,nullptr)
                &&GetClientRect(window,&r)&&r.right==W&&r.bottom==H&&!IsIconic(window)
                &&!(GetAsyncKeyState(VK_ESCAPE)&0x8000),"Cancelled or window changed");
            if(capacity) require(WaitForSingleObject(capacity,2000)==WAIT_OBJECT_0,"DXGI timeout");
            row->admit=tick();
        }
        UINT index=swap->GetCurrentBackBufferIndex();
        auto& f=flight[index];
        wait(f.done);
        alloc=f.allocator;
        if(row){
            row->ready=tick();
            row->outstanding=serial-fence->GetCompletedValue();
        }
        begin();
        auto stamp=[&](UINT k){
            if(row) cmd->EndQuery(timer.Get(),D3D12_QUERY_TYPE_TIMESTAMP,i*stamps+k);
        };
        stamp(0);
        ID3D12DescriptorHeap* heaps[]={views.Get()};
        cmd->SetDescriptorHeaps(1,heaps);
        cmd->SetGraphicsRootSignature(graphics.Get());
        cmd->SetGraphicsRootDescriptorTable(1,views->GetGPUDescriptorHandleForHeapStart());
        cmd->IASetPrimitiveTopology(D3D_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        auto dst=f.back.Get();
        auto target=view(width==W?index:buffers);
        auto d=dsv->GetCPUDescriptorHandleForHeapStart();
        if(width==W) transition(dst,Present,RT);
        float sky[]={.24f,.43f,.64f,1};
        cmd->ClearRenderTargetView(target,sky,0,nullptr);
        cmd->ClearDepthStencilView(d,D3D12_CLEAR_FLAG_DEPTH,1,0,0,nullptr);
        cmd->OMSetRenderTargets(1,&target,FALSE,&d);
        extent(width,height);
        cmd->SetPipelineState(pso[0].Get());
        UINT args[]={frame%15,(frame/15)%2,light?1u:6u};
        if(!row) cmd->BeginQuery(stats.Get(),D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0);
        cmd->SetGraphicsRoot32BitConstants(0,3,args,0);
        cmd->DrawInstanced(36,52,0,0);
        args[2]=128;
        cmd->SetGraphicsRoot32BitConstants(0,3,args,0);
        cmd->DrawInstanced(6,1024,0,0);
        if(!row) cmd->EndQuery(stats.Get(),D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0);
        stamp(1);
        if(width!=W){
            cmd->OMSetRenderTargets(0,nullptr,FALSE,nullptr);
            easu.record(*this,{serial+1,width,height,cmd.Get(),color.Get(),scaled.Get(),depth.Get()});
        }
        stamp(2);
        if(width!=W){
            transition(scaled.Get(),UAV,Src);
            transition(dst,Present,Dst);
            cmd->CopyResource(dst,scaled.Get());
            transition(dst,Dst,RT);
            transition(scaled.Get(),Src,UAV);
        }
        stamp(3);
        extent(W,H);
        target=view(index);
        cmd->OMSetRenderTargets(1,&target,FALSE,nullptr);
        cmd->SetPipelineState(pso[1].Get());
        cmd->DrawInstanced(6,1,0,0);
        if(row){
            transition(dst,RT,Present);
            stamp(4);
            cmd->ResolveQueryData(timer.Get(),D3D12_QUERY_TYPE_TIMESTAMP,i*stamps,stamps,queries.Get(),8*i*stamps);
        }else{
            transition(dst,RT,Src);
            copy(f.back,readback,false);
            transition(dst,Src,Present);
            cmd->ResolveQueryData(stats.Get(),D3D12_QUERY_TYPE_PIPELINE_STATISTICS,0,1,queries.Get(),statsOffset);
        }
        CHECK(cmd->Close());
        ID3D12CommandList* list[]={cmd.Get()};
        if(row) row->execute=tick();
        pending=true;
        queue->ExecuteCommandLists(1,list);
        CHECK(queue->Signal(fence.Get(),++serial));
        f.done=serial;
        if(row){
            row->entered=tick();
            auto hr=swap->Present(sync,flags);
            row->returned=tick();
            CHECK(hr);
            require(hr==S_OK,"Occluded or unsuccessful Present");
            CHECK(swap->GetLastPresentCount(&row->presentId));
        }
    }
};

int wmain(int argc,wchar_t** argv) try {
    require(argc>=2,"Use nb.cmd research80b");
    compile(argv[1]);
    if(argc==2){std::cout<<"Compiled raster, HUD and EASU shaders\n";return 0;}
    require(argc==9&&GetFileType(GetStdHandle(STD_INPUT_HANDLE))==FILE_TYPE_PIPE&&std::cin.get()=='G',"Guard required");
    fs::path folder=argv[2];
    UINT w=std::stoul(argv[3]),light=std::stoul(argv[4]),sync=std::stoul(argv[5]);
    UINT latency=std::stoul(argv[6]),frames=std::stoul(argv[7]),tail=std::stoul(argv[8]);
    require((w==1280||w==1536||w==1600||w==W)&&light<=1&&sync<=1&&latency<=1&&
        frames>=60&&frames<=240&&tail<=120,"Bad configuration");
    SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    const UINT warm=36,total=warm+frames+tail;
    std::vector<Row> rows(total);
    auto g=std::make_unique<Host>();
    try{
        g->setup(w,latency,sync,total);
        std::cout<<"ready "<<g->flags<<std::endl;
        require(std::cin.get()=='R',"Observer lost");
        double start=0,cost=0;
        for(UINT i=0;i<total;i++){
            if(i==warm) start=cpu();
            g->draw(i,(i+30-warm%30)%30,light,sync,&rows[i]);
            if(i+1==warm+frames) cost=cpu()-start;
        }
        g->wait(g->serial);
        g->pending=false;
        UINT64 gpu,cpuEnd;
        CHECK(g->queue->GetClockCalibration(&gpu,&cpuEnd));
        PROCESS_MEMORY_COUNTERS mem{};
        require(GetProcessMemoryInfo(GetCurrentProcess(),&mem,sizeof mem),"Memory");
        std::ofstream file(folder/"timing.txt");
        file.exceptions(std::ios::failbit|std::ios::badbit);
        file<<g->hz<<" "<<g->originGpu<<" "<<g->originCpu<<" "<<gpu<<" "<<cpuEnd<<"\n";
        UINT64* q;
        CHECK(g->queries->Map(0,nullptr,(void**)&q));
        for(auto& r:rows){
            file<<r.start<<" "<<r.admit<<" "<<r.ready<<" "<<r.execute<<" "<<r.entered<<" "
                <<r.returned<<" "<<r.outstanding<<" "<<r.presentId;
            for(int j=0;j<stamps;j++) file<<" "<<*q++;
            file<<"\n";
        }
        g->queries->Unmap(0,nullptr);
        file.close();
        std::cout<<mem.WorkingSetSize<<" "<<cost<<std::endl;
        require(std::cin.get()=='Q',"Observer lost");
        g->readback=g->resource(Pixels,0,DXGI_FORMAT_UNKNOWN,D3D12_RESOURCE_FLAG_NONE,Dst,D3D12_HEAP_TYPE_READBACK);
        for(auto id:{3,4,5,18}){
            g->draw(0,id,light,sync,nullptr);
            g->wait(g->serial);
            g->pending=false;
            BYTE* data;
            CHECK(g->queries->Map(0,nullptr,(void**)&data));
            auto stats=*reinterpret_cast<D3D12_QUERY_DATA_PIPELINE_STATISTICS*>(data+g->statsOffset);
            g->queries->Unmap(0,nullptr);
            require(stats.IAPrimitives==52*12+1024*2&&stats.PSInvocations,"Raster work mismatch");
            CHECK(g->readback->Map(0,nullptr,(void**)&data));
            std::ofstream image(folder/(std::to_string(id)+".rgba"),std::ios::binary);
            image.write((char*)data,Pixels);
            image.close();
            g->readback->Unmap(0,nullptr);
            require(bool(image),"Write failed");
            std::cout<<stats.IAPrimitives<<" "<<stats.PSInvocations<<std::endl;
        }
    }catch(...){
        // An unconfirmed flight stays owned until the isolated process exits.
        if(g->pending) g.release();
        throw;
    }
    return 0;
} catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
