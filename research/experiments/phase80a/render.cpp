// Owned compute renderer. The guarded parent owns cancellation, telemetry and ETW.
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_5.h>
#include <d3dcompiler.h>
#include <d3d11shader.h>
#include <psapi.h>
#include <wrl/client.h>
#include <array>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <vector>
#include <string>
#include <stdexcept>

using Microsoft::WRL::ComPtr;
namespace fs = std::filesystem;
using Shader = ComPtr<ID3D11ComputeShader>;
constexpr UINT W=1920,H=1080, warm=12, frames=120;

void require(bool ok,const char* msg) { if(!ok) throw std::runtime_error(msg); }
void check(HRESULT hr) {
    if(FAILED(hr)) throw std::runtime_error("D3D failure "+std::to_string(hr));
}
double now() {
    static const double scale=[] { LARGE_INTEGER f; QueryPerformanceFrequency(&f); return 1000./f.QuadPart; }();
    LARGE_INTEGER t; QueryPerformanceCounter(&t); return t.QuadPart*scale;
}
double processCpuMs() {
    FILETIME creation,exit,kernel,user;
    require(GetProcessTimes(GetCurrentProcess(),&creation,&exit,&kernel,&user),"Process CPU time");
    auto ticks=[](FILETIME t){ return (UINT64(t.dwHighDateTime)<<32)|t.dwLowDateTime; };
    return (ticks(kernel)+ticks(user))/10000.;
}
struct Target {
    ComPtr<ID3D11Texture2D> image;
    ComPtr<ID3D11ShaderResourceView> srv;
    ComPtr<ID3D11UnorderedAccessView> uav;
};
struct Timing {
    double begin,submit,end;
    std::array<ComPtr<ID3D11Query>,5> stamp;
    ComPtr<ID3D11Query> disjoint;
};

ComPtr<ID3DBlob> compile(const fs::path& shaders,bool light,int index){
    const char* files[]={light?"phase60/source.hlsl":"phase62/distributed.hlsl",
                        "phase60/source.hlsl","phase60/source.hlsl","phase78a/easu.hlsl"};
    const char* entries[]={"geometry","occlusion","label","easu"};
    ComPtr<ID3DBlob> blob,error;
    auto hr=D3DCompileFromFile((shaders/files[index]).c_str(),nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,
        entries[index],"cs_5_0",D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&blob,&error);
    if(error) std::cerr<<(char*)error->GetBufferPointer();
    check(hr);
    ComPtr<ID3D11ShaderReflection> reflection;
    check(D3DReflect(blob->GetBufferPointer(),blob->GetBufferSize(),IID_PPV_ARGS(&reflection)));
    UINT x,y,z;
    reflection->GetThreadGroupSize(&x,&y,&z);
    require(x==(index==3?64:16)&&y==(index==3?1:16)&&z==1,"Dispatch contract changed");
    D3D11_SHADER_BUFFER_DESC constants{};
    check(reflection->GetConstantBufferByName("Params")->GetDesc(&constants));
    require(constants.Size==16,"Expected 16-byte constants");
    return blob;
}

int wmain(int argc,wchar_t** argv) try {
    if(argc==3&&std::wstring(argv[1])==L"--check"){
        for(int k=0;k<4;k++) compile(argv[2],false,k);
        compile(argv[2],true,0);
        std::cout<<"Five CS 5.0 entry points compiled and reflected\n";
        return 0;
    }
    bool tearing=argc==7&&std::wstring(argv[6])==L"--diagnose-tearing";
    require(argc==6||tearing,"Use the guarded run.py entry point");
    UINT w=std::stoul(argv[2]),h=w*9/16,light=std::stoul(argv[3]),sync=std::stoul(argv[4]);
    require((w==1280||w==1536||w==1600||w==W)&&light<=1&&sync<=1,"Unsupported preset");
    fs::path shaders=argv[1],out=argv[5];
    require(GetFileType(GetStdHandle(STD_INPUT_HANDLE))==FILE_TYPE_PIPE && std::cin.get()=='G',"Guard missing");
    SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    ComPtr<ID3D11Device> dev;
    ComPtr<ID3D11DeviceContext> ctx;
    check(D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_HARDWARE,nullptr,0,nullptr,0,
                            D3D11_SDK_VERSION,&dev,nullptr,&ctx));
    ComPtr<IDXGIDevice> dx;
    ComPtr<IDXGIAdapter> adapter;
    ComPtr<IDXGIFactory2> factory;
    check(dev.As(&dx));
    check(dx->GetAdapter(&adapter));
    check(adapter->GetParent(IID_PPV_ARGS(&factory)));
    DXGI_ADAPTER_DESC info{};
    check(adapter->GetDesc(&info));
    require(info.VendorId==0x8086,"Intel GPU required");
    Shader kernels[4];
    for(int i=0;i<4;++i){
        auto blob=compile(shaders,light,i);
        check(dev->CreateComputeShader(blob->GetBufferPointer(),blob->GetBufferSize(),nullptr,&kernels[i]));
    }
    auto& [geometry,ao,hud,easu]=kernels;

    HWND window=CreateWindowExW(0,L"STATIC",L"NeuroBridge owned renderer",WS_POPUP|WS_VISIBLE,
        0,0,W,H,nullptr,nullptr,GetModuleHandle(nullptr),nullptr);
    RECT bounds{};
    require(window&&GetClientRect(window,&bounds)&&bounds.right==W&&bounds.bottom==H,"Client size");
    DXGI_SWAP_CHAIN_DESC1 sc{};
    sc.Width=W; sc.Height=H; sc.Format=DXGI_FORMAT_R8G8B8A8_UNORM;
    sc.SampleDesc.Count=1; sc.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;
    sc.BufferCount=3; sc.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD;
    if(tearing){
        ComPtr<IDXGIFactory5> caps;
        check(factory.As(&caps));
        BOOL available=FALSE;
        check(caps->CheckFeatureSupport(DXGI_FEATURE_PRESENT_ALLOW_TEARING,&available,sizeof available));
        require(available&&!sync,"Tearing diagnostic unsupported");
        sc.Flags=DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING;
    }
    ComPtr<IDXGISwapChain1> chain;
    check(factory->CreateSwapChainForHwnd(dev.Get(),window,&sc,nullptr,nullptr,&chain));
    ComPtr<ID3D11Texture2D> back;
    check(chain->GetBuffer(0,IID_PPV_ARGS(&back)));
    D3D11_TEXTURE2D_DESC desc{};
    back->GetDesc(&desc);
    require(desc.Width==W&&desc.Height==H&&desc.Format==sc.Format,"Swap chain size");
    auto target=[&](UINT width,UINT height){
        Target t;
        auto d=desc;
        d.Width=width; d.Height=height; d.MiscFlags=0;
        d.BindFlags=D3D11_BIND_SHADER_RESOURCE|D3D11_BIND_UNORDERED_ACCESS;
        check(dev->CreateTexture2D(&d,nullptr,&t.image));
        t.image->GetDesc(&d);
        require(d.Width==width&&d.Height==height,"Internal texture mismatch");
        check(dev->CreateShaderResourceView(t.image.Get(),nullptr,&t.srv));
        check(dev->CreateUnorderedAccessView(t.image.Get(),nullptr,&t.uav));
        return t;
    };
    auto layers=target(w,h),scene=target(w,h),scaled=w==W?Target{}:target(W,H);
    auto& finalImage=w==W?scene:scaled;
    D3D11_BUFFER_DESC bd{};
    bd.ByteWidth=16; bd.BindFlags=D3D11_BIND_CONSTANT_BUFFER;
    ComPtr<ID3D11Buffer> cb;
    check(dev->CreateBuffer(&bd,nullptr,&cb));
    ctx->CSSetConstantBuffers(0,1,cb.GetAddressOf());
    D3D11_SAMPLER_DESC sd{};
    sd.Filter=D3D11_FILTER_MIN_MAG_MIP_LINEAR;
    sd.AddressU=sd.AddressV=sd.AddressW=D3D11_TEXTURE_ADDRESS_CLAMP;
    sd.ComparisonFunc=D3D11_COMPARISON_NEVER; sd.MaxLOD=D3D11_FLOAT32_MAX;
    ComPtr<ID3D11SamplerState> sampler;
    check(dev->CreateSamplerState(&sd,&sampler));
    ctx->CSSetSamplers(0,1,sampler.GetAddressOf());
    auto dispatch=[&](Shader& kernel,Target* input,Target& output,UINT x,UINT y){
        ID3D11ShaderResourceView* src=input?input->srv.Get():nullptr;
        ID3D11UnorderedAccessView* dst=output.uav.Get();
        ctx->CSSetShader(kernel.Get(),nullptr,0);
        ctx->CSSetShaderResources(0,1,&src);
        ctx->CSSetUnorderedAccessViews(0,1,&dst,nullptr);
        ctx->Dispatch((x+15)/16,(y+15)/16,1);
        src=nullptr; dst=nullptr;
        ctx->CSSetShaderResources(0,1,&src);
        ctx->CSSetUnorderedAccessViews(0,1,&dst,nullptr);
    };
    std::vector<Timing> rows(warm+frames);
    auto query=[&](D3D11_QUERY type){
        D3D11_QUERY_DESC q{type,0};
        ComPtr<ID3D11Query> result;
        check(dev->CreateQuery(&q,&result));
        return result;
    };
    for(auto& r:rows){
        r.disjoint=query(D3D11_QUERY_TIMESTAMP_DISJOINT);
        for(auto& q:r.stamp) q=query(D3D11_QUERY_TIMESTAMP);
    }
    auto work=query(D3D11_QUERY_PIPELINE_STATISTICS);
    // Borrowed SRV valid until the next draw. An asynchronous consumer
    // must retain a separate input and return only a ready, same-ID result.
    auto resolve=[&](Target& source){
        if(w==W) return;
        UINT scale[]={w,h,W,H};
        ctx->UpdateSubresource(cb.Get(),0,nullptr,scale,0,0);
        dispatch(easu,&source,scaled,W,H);
    };
    auto draw=[&](UINT i,Timing* r){
        auto mark=[&](int k){ if(r) ctx->End(r->stamp[k].Get()); };
        // Compute extent and bounds constants determine coverage, not raster state.
        D3D11_VIEWPORT vp{0,0,float(w),float(h),0,1};
        ctx->RSSetViewports(1,&vp);
        if(!r){
            UINT n=1;
            ctx->RSGetViewports(&n,&vp);
            require(n==1&&vp.Width==w&&vp.Height==h,"Scene viewport");
        }
        UINT p[]={w,h,2u+(i/15)%3,i%15};
        ctx->UpdateSubresource(cb.Get(),0,nullptr,p,0,0);
        dispatch(geometry,nullptr,layers,w,h);
        dispatch(ao,&layers,scene,w,h);
        mark(1);
        vp.Width=W; vp.Height=H;
        ctx->RSSetViewports(1,&vp);
        if(!r){
            UINT n=1;
            ctx->RSGetViewports(&n,&vp);
            require(n==1&&vp.Width==W&&vp.Height==H,"Output viewport");
        }
        resolve(scene);
        mark(2);
        UINT overlay[]={W,H,0,0};
        ctx->UpdateSubresource(cb.Get(),0,nullptr,overlay,0,0);
        dispatch(hud,nullptr,finalImage,420,72);
        mark(3);
    };
    auto read=[&](ID3D11Query* query,auto& value){
        double until=now()+3000;
        while(true){
            auto hr=ctx->GetData(query,&value,sizeof value,0);
            check(hr);
            if(hr==S_OK) return;
            require(now()<until,"Query timeout");
            Sleep(1);
        }
    };
    auto alive=[&]{
        DWORD bytes=0;
        require(PeekNamedPipe(GetStdHandle(STD_INPUT_HANDLE),nullptr,0,nullptr,&bytes,nullptr),
                "Guard disconnected");
        MSG msg{};
        while(PeekMessage(&msg,nullptr,0,0,PM_REMOVE)) DispatchMessage(&msg);
        RECT area{};
        require(GetClientRect(window,&area)&&area.right==W&&area.bottom==H&&
                !IsIconic(window)&&!(GetAsyncKeyState(VK_ESCAPE)&0x8000),"Window changed or cancelled");
    };
    std::cout<<"ready"<<std::endl;
    require(std::cin.get()=='R',"Observer handshake failed");
    double cpuStart=0;
    for(UINT i=0;i<rows.size();++i){
        if(i==warm) cpuStart=processCpuMs();
        auto& r=rows[i];
        r.begin=now();
        alive();
        ctx->Begin(r.disjoint.Get());
        ctx->End(r.stamp[0].Get());
        draw(i,&r);
        ctx->CopyResource(back.Get(),finalImage.image.Get());
        ctx->End(r.stamp[4].Get());
        ctx->End(r.disjoint.Get());
        r.submit=now();
        require(chain->Present(sync,tearing?DXGI_PRESENT_ALLOW_TEARING:0)==S_OK,"Present failed");
        r.end=now();
    }
    double cpuMs=processCpuMs()-cpuStart;
    // Drain outside the measurement window. One CPU readback per quality sample only.
    ctx->Flush();
    std::ofstream log(out/"timing.txt");
    log.exceptions(std::ios::failbit|std::ios::badbit);
    log<<std::fixed<<std::setprecision(6);
    for(auto& r:rows){
        D3D11_QUERY_DATA_TIMESTAMP_DISJOINT clock{};
        read(r.disjoint.Get(),clock);
        require(!clock.Disjoint&&clock.Frequency,"Clock disjoint");
        log<<r.begin<<" "<<r.submit<<" "<<r.end;
        UINT64 prev=0;
        for(auto& q:r.stamp){
            UINT64 t;
            read(q.Get(),t);
            if(prev){
                require(t>=prev,"Clock reversal");
                log<<" "<<1000.*(t-prev)/clock.Frequency;
            }
            prev=t;
        }
        log<<"\n";
    }
    PROCESS_MEMORY_COUNTERS mem{};
    require(GetProcessMemoryInfo(GetCurrentProcess(),&mem,sizeof mem),"Working set");
    log.close();
    std::cout<<mem.WorkingSetSize<<" "<<cpuMs<<std::endl;
    require(std::cin.get()=='Q',"Quality handshake failed");
    auto rd=desc;
    rd.MiscFlags=0; rd.BindFlags=0; rd.Usage=D3D11_USAGE_STAGING;
    rd.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
    ComPtr<ID3D11Texture2D> stage;
    check(dev->CreateTexture2D(&rd,nullptr,&stage));
    for(UINT id:{3,4,5,32}){
        alive();
        ctx->Begin(work.Get());
        draw(id,nullptr);
        ctx->End(work.Get());
        ctx->CopyResource(stage.Get(),finalImage.image.Get());
        D3D11_QUERY_DATA_PIPELINE_STATISTICS stats{};
        read(work.Get(),stats);
        UINT64 expected=2ull*((w+15)/16)*((h+15)/16)*256+27*5*256+(w==W?0:120*68*64);
        require(stats.CSInvocations==expected,"Unexpected compute workload");
        D3D11_MAPPED_SUBRESOURCE map{};
        check(ctx->Map(stage.Get(),0,D3D11_MAP_READ,0,&map));
        std::ofstream image(out/(std::to_string(id)+".rgba"),std::ios::binary);
        for(UINT y=0;y<H;y++) image.write((char*)map.pData+y*map.RowPitch,4*W);
        ctx->Unmap(stage.Get(),0);
        image.close();
        require(bool(image),"Snapshot failed");
        std::cout<<stats.CSInvocations<<std::endl;
    }
    DestroyWindow(window);
    return 0;
} catch(const std::exception& ex){ std::cerr<<ex.what()<<"\n"; return 1; }
