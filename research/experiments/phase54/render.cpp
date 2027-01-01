#include <windows.h>
#include <d3d11_4.h>
#include <d3d12.h>
#include <d3dcompiler.h>
#include <dxgi1_4.h>
#include <wrl/client.h>
#include <psapi.h>
#include <chrono>
#include <vector>
#include <memory>
#include <cmath>
#include <string>
#include <stdexcept>
#include <sstream>

using Microsoft::WRL::ComPtr;
using Clock = std::chrono::steady_clock;
using Texture = ComPtr<ID3D11Texture2D>;
using Blob = ComPtr<ID3DBlob>;
constexpr UINT W=1920, H=1080, X=120, Y=68;
static std::string message;
#define API extern "C" __declspec(dllexport)
#define CHECK(call) do { HRESULT hr=(call); if(FAILED(hr)) { \
    std::ostringstream s; s << #call << " HRESULT 0x" << std::hex << hr; \
    throw std::runtime_error(s.str()); } } while(0)
#define FAIL catch(const std::exception& e) { message=e.what(); return message.c_str(); }

struct Surface {
    Texture tex;
    ComPtr<ID3D11ShaderResourceView> srv;
    ComPtr<ID3D11UnorderedAccessView> uav;
    void init(ID3D11Device* d, UINT w, UINT h, DXGI_FORMAT fmt, bool stage=false) {
        D3D11_TEXTURE2D_DESC desc{w,h,1,1,fmt,{1,0}};
        if(stage) {
            desc.Usage=D3D11_USAGE_STAGING;
            desc.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
        } else desc.BindFlags=D3D11_BIND_SHADER_RESOURCE|D3D11_BIND_UNORDERED_ACCESS;
        CHECK(d->CreateTexture2D(&desc,nullptr,&tex));
        if(!stage) {
            CHECK(d->CreateShaderResourceView(tex.Get(),nullptr,&srv));
            CHECK(d->CreateUnorderedAccessView(tex.Get(),nullptr,&uav));
        }
    }
};

enum Pass { Geometry, Classify, Full, Low, Adaptive, Scale, Count };
Blob code[Count];
API const char* compile54(const wchar_t* file) try {
    const char* entries[]={"geometry","classify","occlusion","occlusion","occlusion","reconstruct"};
    for(int i=0;i<Count;i++) {
        D3D_SHADER_MACRO macros[]={{"TAPS",i==Full?"16":i==Low?"4":"0"},{nullptr,nullptr}};
        Blob err;
        HRESULT status=D3DCompileFromFile(file,macros,nullptr,entries[i],"cs_5_0",
            D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code[i],&err);
        if(FAILED(status) && err) throw std::runtime_error((char*)err->GetBufferPointer());
        CHECK(status);
    }
    return nullptr;
} FAIL

ComPtr<IDXGIAdapter1> adapter;
API const char* probe54(int* info) try {
    ComPtr<IDXGIFactory1> factory;
    CHECK(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
    DXGI_ADAPTER_DESC1 desc{};
    for(UINT i=0;;i++) {
        CHECK(factory->EnumAdapters1(i,&adapter));
        CHECK(adapter->GetDesc1(&desc));
        if(desc.VendorId==0x8086 && !(desc.Flags&DXGI_ADAPTER_FLAG_SOFTWARE)) break;
    }
    info[0]=desc.DeviceId;
    ComPtr<ID3D12Device> d;
    CHECK(D3D12CreateDevice(adapter.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&d)));
    D3D12_FEATURE_DATA_D3D12_OPTIONS6 vrs{};
    info[1]=d->CheckFeatureSupport(D3D12_FEATURE_D3D12_OPTIONS6,&vrs,sizeof(vrs));
    if(!info[1]) {
        info[2]=vrs.VariableShadingRateTier;
        info[3]=vrs.ShadingRateImageTileSize;
        info[4]=vrs.AdditionalShadingRatesSupported;
    }
    ComPtr<ID3D12Fence> fence;
    info[5]=d->CreateFence(0,D3D12_FENCE_FLAG_SHARED,IID_PPV_ARGS(&fence));
    D3D12_HEAP_DESC hd{};
    hd.SizeInBytes=65536;
    hd.Properties.Type=D3D12_HEAP_TYPE_DEFAULT;
    hd.Properties.CreationNodeMask=hd.Properties.VisibleNodeMask=1;
    hd.Flags=D3D12_HEAP_FLAG_SHARED|D3D12_HEAP_FLAG_SHARED_CROSS_ADAPTER|D3D12_HEAP_FLAG_ALLOW_ONLY_BUFFERS;
    ComPtr<ID3D12Heap> heap;
    info[6]=d->CreateHeap(&hd,IID_PPV_ARGS(&heap));
    if(!info[6]) {
        HANDLE handle=nullptr;
        info[7]=d->CreateSharedHandle(heap.Get(),nullptr,GENERIC_ALL,nullptr,&handle);
        if(handle) CloseHandle(handle);
    }
    return nullptr;
} FAIL

struct Renderer {
    ComPtr<ID3D11Device5> device;
    ComPtr<ID3D11DeviceContext4> ctx;
    ComPtr<ID3D11ComputeShader> kernels[Count];
    ComPtr<ID3D11Buffer> params;
    ComPtr<ID3D11SamplerState> sampler;
    ComPtr<ID3D11Query> stamps[5],disjoint;
    ComPtr<ID3D11Fence> fence;
    HANDLE done=nullptr;
    UINT64 serial=0;
    Surface scene[2], shaded[2], mask, stage, maskStage;
    std::vector<unsigned> terrain=std::vector<unsigned>(W*H);
    ~Renderer(){ if(done) CloseHandle(done); }

    void init() {
        ComPtr<ID3D11Device> base;
        ComPtr<ID3D11DeviceContext> context;
        CHECK(D3D11CreateDevice(adapter.Get(),D3D_DRIVER_TYPE_UNKNOWN,nullptr,0,nullptr,0,
              D3D11_SDK_VERSION,&base,nullptr,&context));
        CHECK(base.As(&device));
        CHECK(context.As(&ctx));
        CHECK(device->CreateFence(0,D3D11_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));
        done=CreateEvent(nullptr,FALSE,FALSE,nullptr);
        if(!done) throw std::runtime_error("CreateEvent failed");
        for(int i=0;i<Count;i++)
            CHECK(device->CreateComputeShader(code[i]->GetBufferPointer(),code[i]->GetBufferSize(),nullptr,&kernels[i]));
        D3D11_BUFFER_DESC b{16,D3D11_USAGE_DEFAULT,D3D11_BIND_CONSTANT_BUFFER};
        CHECK(device->CreateBuffer(&b,nullptr,&params));
        ctx->CSSetConstantBuffers(0,1,params.GetAddressOf());
        D3D11_SAMPLER_DESC s{};
        s.Filter=D3D11_FILTER_MIN_MAG_MIP_LINEAR;
        s.AddressU=s.AddressV=s.AddressW=D3D11_TEXTURE_ADDRESS_CLAMP;
        s.ComparisonFunc=D3D11_COMPARISON_NEVER;
        s.MaxLOD=D3D11_FLOAT32_MAX;
        CHECK(device->CreateSamplerState(&s,&sampler));
        ctx->CSSetSamplers(0,1,sampler.GetAddressOf());
        D3D11_QUERY_DESC q{D3D11_QUERY_TIMESTAMP,0};
        for(auto& stamp:stamps) CHECK(device->CreateQuery(&q,&stamp));
        q.Query=D3D11_QUERY_TIMESTAMP_DISJOINT;
        CHECK(device->CreateQuery(&q,&disjoint));
        for(int i=0;i<2;i++) {
            scene[i].init(base.Get(),i?1280:W,i?720:H,DXGI_FORMAT_R8G8B8A8_UNORM);
            shaded[i].init(base.Get(),i?1280:W,i?720:H,DXGI_FORMAT_R8G8B8A8_UNORM);
        }
        mask.init(base.Get(),X,Y,DXGI_FORMAT_R32_UINT);
        maskStage.init(base.Get(),X,Y,DXGI_FORMAT_R32_UINT,true);
        stage.init(base.Get(),W,H,DXGI_FORMAT_R8G8B8A8_UNORM,true);
    }

    void dispatch(Pass p, Surface* src, Surface& out, UINT w, UINT h) {
        ID3D11ShaderResourceView* inputs[]={src?src->srv.Get():nullptr,p==Adaptive?mask.srv.Get():nullptr};
        ctx->CSSetShaderResources(0,2,inputs);
        UINT slot=p==Classify?1:0;
        ctx->CSSetUnorderedAccessViews(slot,1,out.uav.GetAddressOf(),nullptr);
        ctx->CSSetShader(kernels[p].Get(),nullptr,0);
        ctx->Dispatch((w+15)/16,(h+15)/16,1);
        ID3D11UnorderedAccessView* empty=nullptr;
        ctx->CSSetUnorderedAccessViews(slot,1,&empty,nullptr);
        ID3D11ShaderResourceView* clear[2]{};
        ctx->CSSetShaderResources(0,2,clear);
    }

    // Negative control: software height field, with CPU shading and depth upload.
    void landscape(UINT w, UINT h, UINT f) {
        for(UINT y=0;y<h;y++) for(UINT x=0;x<w;x++) {
            float u=(float(x)/w+f*.003f)*12, v=float(y)/h*8;
            float z=.5f+.2f*sinf(u)*cosf(v)+.08f*sinf(4*u+v);
            unsigned shade=unsigned(255*z);
            terrain[y*w+x]=(shade<<24)|(45<<16)|(shade<<8)|70;
        }
    }
    void read(Surface& src, Surface& staging, unsigned* buffer, UINT w, UINT h) {
        ctx->CopyResource(staging.tex.Get(),src.tex.Get());
        D3D11_MAPPED_SUBRESOURCE m{};
        CHECK(ctx->Map(staging.tex.Get(),0,D3D11_MAP_READ,0,&m));
        for(UINT y=0;y<h;y++) memcpy(buffer+y*w,(char*)m.pData+y*m.RowPitch,w*4);
        ctx->Unmap(staging.tex.Get(),0);
    }

    template<class T> T result(ID3D11Query* query) {
        T value{};
        HRESULT status=ctx->GetData(query,&value,sizeof(value),0);
        CHECK(status);
        if(status!=S_OK) throw std::runtime_error("Timestamp not ready after fence");
        return value;
    }
    void draw(int mode, UINT id, UINT frame, unsigned* rates, unsigned* pixels, double* times) {
        const auto start=Clock::now();
        int low=mode==1;
        UINT w=low?1280:W, h=low?720:H;
        if(id==5) landscape(w,h,frame);
        auto& input=scene[low];
        auto& output=shaded[low];
        UINT constants[]={w,h,id,frame};
        ctx->Begin(disjoint.Get());
        ctx->End(stamps[0].Get());
        ctx->UpdateSubresource(params.Get(),0,nullptr,constants,0,0);
        if(id==5) ctx->UpdateSubresource(input.tex.Get(),0,nullptr,terrain.data(),w*4,0);
        else dispatch(Geometry,nullptr,input,w,h);
        ctx->End(stamps[1].Get());
        if(mode==3) dispatch(Classify,&input,mask,w,h);
        if(mode==4) ctx->UpdateSubresource(mask.tex.Get(),0,nullptr,rates,X*4,0);
        ctx->End(stamps[2].Get());
        if(mode!=5) dispatch(mode<=1?Full:mode==2?Low:Adaptive,&input,output,w,h);
        ctx->End(stamps[3].Get());
        if(low) dispatch(Scale,&output,shaded[0],W,H);
        ctx->End(stamps[4].Get());
        ctx->End(disjoint.Get());
        CHECK(ctx->Signal(fence.Get(),++serial));
        CHECK(fence->SetEventOnCompletion(serial,done));
        ctx->Flush();
        const auto submitted=Clock::now();
        if(WaitForSingleObject(done,3000)!=WAIT_OBJECT_0) throw std::runtime_error("GPU timeout");
        const auto end=Clock::now();
        auto clock=result<D3D11_QUERY_DATA_TIMESTAMP_DISJOINT>(disjoint.Get());
        if(clock.Disjoint || !clock.Frequency) throw std::runtime_error("Invalid GPU clock");
        auto first=result<UINT64>(stamps[0].Get()), previous=first;
        for(int i=1;i<=4;i++) {
            auto tick=result<UINT64>(stamps[i].Get());
            if(tick<previous) throw std::runtime_error("Reversed GPU timing");
            times[i]=1000.*(tick-previous)/clock.Frequency;
            previous=tick;
        }
        times[0]=1000.*(previous-first)/clock.Frequency;
        times[5]=std::chrono::duration<double,std::milli>(submitted-start).count();
        times[6]=std::chrono::duration<double,std::milli>(end-start).count();
        times[7]=std::chrono::duration<double,std::milli>(end.time_since_epoch()).count();
        if(pixels) {
            read(mode==5?input:shaded[0],stage,pixels,W,H);
            if(mode==3) read(mask,maskStage,rates,X,Y);
        }
    }
};
static std::unique_ptr<Renderer> renderer;
API const char* start54() try {
    renderer=std::make_unique<Renderer>();
    renderer->init();
    return nullptr;
} FAIL
API const char* draw54(int mode,unsigned scene,unsigned frame,unsigned* mask,unsigned* rgb,double* timings) try {
    renderer->draw(mode,scene,frame,mask,rgb,timings);
    return nullptr;
} FAIL
API void stop54(){ renderer.reset(); adapter.Reset(); }
API size_t memory54(){
    PROCESS_MEMORY_COUNTERS c{};
    return GetProcessMemoryInfo(GetCurrentProcess(),&c,sizeof(c))?c.WorkingSetSize:0;
}
