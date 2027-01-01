#include "../phase58/contention.cpp"
#include <mutex>
#include <filesystem>
#include <cstdio>
#include "presentation.hpp"
static std::atomic<int> pause78{0};
API int reason78(){ return pause78.load(); }
bool safety63();
D3D11_BOX crop63(HWND,int,int,int,int);
HWND open63(HWND,int,int,bool,bool);
void close63();

#ifdef NB_QUEUE73
// Read only after start63 joins its worker. One session at a time.
static int client77[6];
// Monitor-only capture of successful and rejected preview attempts, joined after shutdown.
static double log79[2048][11];
static int count79;
static double stages79[512][12];
API void stages79b(double* dst){ memcpy(dst,stages79,sizeof stages79); }
API int read79(double* dst){
    memcpy(dst,log79,sizeof log79);
    return count79;
}
API void geometry77(int* dst){ memcpy(dst,client77,sizeof client77); }
static double flips77[512][6];
API void read77(double* dst){ memcpy(dst,flips77,sizeof flips77); }
static double waits75[512];
API void read75(double* dst){ memcpy(dst,waits75,sizeof waits75); }
static double metrics74[512][10];
API void read74(double* dst){ memcpy(dst,metrics74,sizeof metrics74); }
#endif
namespace {
using Frame=cap::Direct3D11CaptureFrame;
enum Level { Play, Monitor, Async, Blocking };
struct Config { int w,h,ow,oh,level,policy,depth,neural,hybrid; };
struct Arrival { Frame frame{nullptr}; double time=0; };
struct Inbox63 {
    winrt::handle wake{CreateEventW(nullptr,FALSE,FALSE,nullptr)};
    std::mutex lock;
    Arrival pending[4];
    int head=0,size=0;
    bool failed=false,closed=false;
    template<Level L> void receive(cap::Direct3D11CaptureFramePool const& pool) noexcept {
        double t=0;
        if constexpr(L>=Monitor) t=now();
        std::lock_guard<std::mutex> hold(lock);
        if(closed) return;
        try {
            if(auto f=pool.TryGetNextFrame()){
                if(size==4) failed=true;
                else pending[(head+size++)%4]={std::move(f),t};
            }
        } catch(...){failed=true;}
        SetEvent(wake.get());
    }
};
struct Lane63 {
    Resource image;
    WindowsHandle handle;
    ComPtr<ID3D11Texture2D> writer;
    D3D12_GPU_DESCRIPTOR_HANDLE srv{};
    std::unique_ptr<Fraction> net;
    double* row=nullptr;
};
struct MarkerRing {
    struct Element {
        ComPtr<ID3D11Texture2D> texture;
        UINT64 serial=0;
        double* row=nullptr;
    } pool[8];
    int lost=0;
    void init(ID3D11Device* dev){
        D3D11_TEXTURE2D_DESC d{};
        d.Width=384; d.Height=d.ArraySize=d.MipLevels=d.SampleDesc.Count=1;
        d.Format=DXGI_FORMAT_B8G8R8A8_UNORM;
        d.Usage=D3D11_USAGE_STAGING; d.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
        for(auto& e:pool) HR(dev->CreateTexture2D(&d,nullptr,&e.texture));
    }
    void retire(ID3D11DeviceContext* ctx,UINT64 done){
        for(auto& e:pool) if(e.row&&done>=e.serial){
            D3D11_MAPPED_SUBRESOURCE data{};
            auto hr=ctx->Map(e.texture.Get(),0,D3D11_MAP_READ,D3D11_MAP_FLAG_DO_NOT_WAIT,&data);
            if(hr==DXGI_ERROR_WAS_STILL_DRAWING) continue;
            HR(hr);
            auto p=static_cast<unsigned char*>(data.pData);
            UINT bits=0;
            for(int i=0;i<32;i++) bits|=UINT(p[(5+12*i)*4]>128)<<i;
            ctx->Unmap(e.texture.Get(),0);
            if(((bits>>16)^(bits&65535))!=65535) throw std::runtime_error("Marker corruption");
            e.row[2]=bits&65535;
            e.row=nullptr;
        }
    }
    void issue(ID3D11DeviceContext* ctx,ID3D11Texture2D* src,UINT64 serial,double* row){
        for(auto& e:pool) if(!e.row){
            D3D11_BOX box{8,56,0,392,57,1};
            ctx->CopySubresourceRegion(e.texture.Get(),0,0,0,0,src,0,&box);
            e.row=row; e.serial=serial;
            return;
        }
        ++lost;
    }
};

// Resource retirement only. No timestamps, query resolves or maps.
void execute(Gpu& g){
    HR(g.list->Close());
    ID3D12CommandList* commands[]={g.list.Get()};
    g.queue->ExecuteCommandLists(1,commands);
    HR(g.queue->Signal(g.fence.Get(),++g.serial));
    HR(g.fence->SetEventOnCompletion(g.serial,g.event.value));
    if(WaitForSingleObject(g.event.value,3000)!=WAIT_OBJECT_0)
        throw std::runtime_error("D3D12 device timeout");
    HR(g.d->GetDeviceRemovedReason());
}
std::atomic<bool> quit63{false},started63{false};
std::atomic<unsigned long long> received63{0},submitted63{0};
template<Level L>
void loop63(HWND hwnd,DWORD pid,Config cfg,const char* model,double* trace,double* summary,bool interactive,bool fixture){
    constexpr bool detail=L>=Async;
    // Only the Residual opt-in carries bit 9. Normalize before interpreting
    // the unchanged preview ABI (unrelated research policies include rates).
    const bool split79=cfg.neural && (cfg.policy==768||cfg.policy==772);
    if(split79) cfg.policy-=512;
    const PreviewProfile profile{cfg.policy};
#ifdef NB_QUEUE73
    const bool gaming=cfg.policy==88||cfg.policy==89||profile.play();
#else
    constexpr bool gaming=false;
#endif
    if constexpr(!detail) {
        if(trace||(cfg.policy!=2&&!gaming)) throw std::runtime_error("Unexpected gameplay instrumentation");
    }
    const int depth=cfg.depth;
    if(cfg.ow<=0||cfg.oh<=0||depth<1||depth>2||cfg.w<1||cfg.h<1||cfg.ow>1920||cfg.oh>1080||
       ((detail||cfg.neural)&&(cfg.w!=1280||cfg.h!=720||cfg.ow!=1920||cfg.oh!=1080)))
        throw std::runtime_error("Unsupported configuration");
    if(!interactive && !safety63()) throw std::runtime_error("ACPI emergency or invalid safety reading");
    DWORD owner=0;
    if(!GetWindowThreadProcessId(hwnd,&owner)||owner!=pid||!IsWindowVisible(hwnd))
        throw std::runtime_error("Invalid source HWND");
    auto& g=mainGpu();
    auto factory=winrt::get_activation_factory<cap::GraphicsCaptureItem,IGraphicsCaptureItemInterop>();
    cap::GraphicsCaptureItem item{nullptr};
    HR(factory->CreateForWindow(hwnd,winrt::guid_of<cap::IGraphicsCaptureItem>(),winrt::put_abi(item)));
    auto sz=item.Size();
    auto region=crop63(hwnd,cfg.w,cfg.h,sz.Width,sz.Height);
#ifdef NB_QUEUE73
    if(gaming || L==Monitor){
        int size[]={sz.Width,sz.Height,int(region.left),int(region.top),cfg.w,cfg.h};
        memcpy(client77,size,sizeof size);
    }
#endif
    ComPtr<IDXGIFactory4> dxgi;
    HR(CreateDXGIFactory1(IID_PPV_ARGS(&dxgi)));
    ComPtr<IDXGIAdapter> adapter;
    HR(dxgi->EnumAdapterByLuid(g.d->GetAdapterLuid(),IID_PPV_ARGS(&adapter)));
    ComPtr<ID3D11Device> dev;
    ComPtr<ID3D11DeviceContext> ctx;
    HR(D3D11CreateDevice(adapter.Get(),D3D_DRIVER_TYPE_UNKNOWN,nullptr,D3D11_CREATE_DEVICE_BGRA_SUPPORT,
        nullptr,0,D3D11_SDK_VERSION,&dev,nullptr,&ctx));
    ComPtr<ID3D11Device5> bridge;
    ComPtr<ID3D11DeviceContext4> writer;
    HR(ctx.As(&writer));
    ComPtr<IDXGIDevice> dx;
    HR(dev.As(&bridge));
    HR(dev.As(&dx));
    winrt::com_ptr<::IInspectable> inspect;
    HR(CreateDirect3D11DeviceFromDXGIDevice(dx.Get(),inspect.put()));
    auto projected=inspect.as<dx58::Direct3D11::IDirect3DDevice>();
    auto fmt=DXGI_FORMAT_B8G8R8A8_UNORM;
    auto desc=g.tex[Color]->GetDesc();
    desc.Width=cfg.w; desc.Height=cfg.h;
    desc.Format=fmt;
    desc.Flags=D3D12_RESOURCE_FLAG_ALLOW_SIMULTANEOUS_ACCESS|D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
    D3D12_HEAP_PROPERTIES props{};
    props.Type=D3D12_HEAP_TYPE_DEFAULT;
    props.CreationNodeMask=props.VisibleNodeMask=1;

    auto box=std::make_shared<Inbox63>();
    Lane63 lanes[2];
    for(int k=0;k<depth;k++) {
        auto& l=lanes[k];
        HR(g.d->CreateCommittedResource(&props,D3D12_HEAP_FLAG_SHARED,&desc,D3D12_RESOURCE_STATE_COMMON,nullptr,IID_PPV_ARGS(&l.image)));
        HR(g.d->CreateSharedHandle(l.image.Get(),nullptr,GENERIC_ALL,nullptr,&l.handle.value));
        HR(bridge->OpenSharedResource1(l.handle.value,IID_PPV_ARGS(&l.writer)));
        auto offset=(k?Second:Enhanced)*2*g.stride;
        auto cpu=g.heap->GetCPUDescriptorHandleForHeapStart();
        cpu.ptr+=offset;
        l.srv.ptr=g.heap->GetGPUDescriptorHandleForHeapStart().ptr+offset;
        g.d->CreateShaderResourceView(l.image.Get(),nullptr,cpu);
    }

    ComPtr<ID3D11Fence> fence;
#ifdef NB_QUEUE73
    count79=0;
    const bool modern=cfg.neural && profile.play() && profile.scaler()==0;
    const bool external76=cfg.policy>=10000&&cfg.policy<=120000;
    const bool waitable=cfg.policy>=80&&cfg.policy<=84;
    const bool paced=waitable&&cfg.policy!=82;
    const UINT latency=cfg.policy==81||cfg.policy==84?2:1;
    const bool syncPreview=profile.smooth();
    const bool hiddenPreview=cfg.policy==91, heldPreview=cfg.policy==92;
    const bool probe=cfg.policy>=74, ring=gaming||profile.unredirected()||syncPreview||hiddenPreview||heldPreview||
        cfg.policy==78||waitable||cfg.policy==85||cfg.policy==86||cfg.policy==87||external76;
    const bool passthrough=profile.scaler()==1||cfg.policy==77||cfg.policy==87;
    const bool copyOnly=cfg.policy==74, offscreen=cfg.policy==75;
    if(probe && (gaming==detail || (cfg.neural&&!modern) || depth!=(ring?2:1) || (cfg.policy>94&&!profile.play()&&!external76)))
        throw std::runtime_error("Invalid isolation mode");
    ComPtr<ID3D12Fence> dependency;
    if(ring){
        WindowsHandle handle;
        HR(bridge->CreateFence(0,D3D11_FENCE_FLAG_SHARED,IID_PPV_ARGS(&fence)));
        HR(fence->CreateSharedHandle(nullptr,GENERIC_ALL,nullptr,&handle.value));
        HR(g.d->OpenSharedHandle(handle.value,IID_PPV_ARGS(&dependency)));
    } else
#endif
    HR(bridge->CreateFence(0,D3D11_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));
    winrt::handle ready(CreateEventW(nullptr,FALSE,FALSE,nullptr));
    MarkerRing marker;
    if constexpr(detail) marker.init(dev.Get());
#ifdef NB_QUEUE73
    const bool captureOnly=cfg.policy==73||cfg.policy==79;
    const bool noWindow=captureOnly||copyOnly||offscreen;
#else
    constexpr bool captureOnly=false,noWindow=false,hiddenPreview=false;
#endif
    auto monitor=MonitorFromWindow(hwnd,MONITOR_DEFAULTTONEAREST);
    auto dpi=GetDpiForWindow(hwnd);
    MONITORINFO original{sizeof(MONITORINFO)};
    if(gaming&&!GetMonitorInfoW(monitor,&original))
        throw std::runtime_error("Source monitor is unavailable");
    HWND output=noWindow?hwnd:open63(hwnd,cfg.w,cfg.h,!gaming&&!hiddenPreview,profile.unredirected());
    if(gaming){
        RECT area{};
        if(!GetClientRect(output,&area)||area.right!=cfg.ow||area.bottom!=cfg.oh)
            throw std::runtime_error("Display changed. Refresh the source and resolution.");
    }
    DXGI_SWAP_CHAIN_DESC1 sc{};
    sc.Width=cfg.ow; sc.Height=cfg.oh; sc.Format=DXGI_FORMAT_R8G8B8A8_UNORM;
    sc.SampleDesc.Count=1; sc.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;
    sc.BufferCount=3; sc.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD;
    PreviewSurface preview;
    auto& swap=preview.swap;
    Resource back[3];
#ifdef NB_QUEUE73
    winrt::handle capacity;
    winrt::handle timer76;
    double next76=0;
    if(external76||modern){
        timer76.attach(CreateWaitableTimerExW(nullptr,nullptr,CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,
                                              TIMER_MODIFY_STATE|SYNCHRONIZE));
        if(!timer76) throw std::runtime_error("Preview timer unavailable");
    }
    bool credit=false;
    double waiting=0;
    memset(flips77,0,sizeof flips77);
    memset(waits75,0,sizeof waits75);
    if(waitable) sc.Flags|=DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT;
    if(passthrough){ sc.Width=cfg.w; sc.Height=cfg.h; sc.Format=fmt; }
#endif
    if(!noWindow){
        preview.open(profile,dxgi.Get(),dx.Get(),g.queue.Get(),output,sc);
#ifdef NB_QUEUE73
        if(waitable){
            UINT actual=0;
            HR(swap->SetMaximumFrameLatency(latency));
            HR(swap->GetMaximumFrameLatency(&actual));
            capacity.attach(swap->GetFrameLatencyWaitableObject());
            if(!capacity||actual!=latency) throw std::runtime_error("Unsupported preview latency");
        }
#endif
        for(int i=0;i<3;i++) HR(swap->GetBuffer(i,IID_PPV_ARGS(&back[i])));
    }
    for(int i=0;cfg.neural&&i<depth;i++){
        auto& lane=lanes[i];
        lane.net=std::make_unique<Fraction>();
        lane.net->init(*pipe56,model,cfg.hybrid?360:90,cfg.hybrid?640:160,cfg.hybrid?9:4);
        auto& devices=lane.net->model.devices;
        if(devices.size()!=1||devices.front().find("NPU")!=0) throw std::runtime_error("Unexpected inference device");
        auto* s=&lane.net->slot;
        s->req.set_callback([s,box](std::exception_ptr ex){
            s->completed.store(ex?-1.:now());
            SetEvent(box->wake.get());
        });
    }
#ifdef NB_QUEUE73
    if(modern){
        // Pay cold plugin costs before opening WGC. A known zero input avoids
        // reading an uninitialized shared heap. No timings count these requests.
        const auto bytes=UINT(lanes[0].net->slot.input.get_byte_size());
        auto zero=g.resource(bytes,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
        void* ptr=nullptr;
        HR(zero->Map(0,nullptr,&ptr));
        memset(ptr,0,bytes);
        zero->Unmap(0,nullptr);
        g.begin(0,0);
        for(auto& lane:lanes){
            auto input=lane.net->slot.in.buffer.Get();
            g.barrier(input,UAV,Dst);
            g.list->CopyBufferRegion(input,0,zero.Get(),0,bytes);
            g.barrier(input,Dst,UAV);
        }
        execute(g);
        for(auto& lane:lanes){
            if(quit63) return;
            auto& s=lane.net->slot;
            s.completed=0;
            s.req.start_async();
            s.active=true;
            s.drain();
            s.completed=0;
        }
    }
#endif
    int poolDepth=4;
#ifdef NB_QUEUE73
    if(cfg.policy>=83&&cfg.policy<=85) poolDepth=2;
#endif
    auto pool=cap::Direct3D11CaptureFramePool::CreateFreeThreaded(projected,dx58::DirectXPixelFormat::B8G8R8A8UIntNormalized,poolDepth,sz);
    auto session=pool.CreateCaptureSession(item);
    if(auto interval=session.try_as<cap::IGraphicsCaptureSession5>())
        interval.MinUpdateInterval(std::chrono::milliseconds(4));
    session.IsCursorCaptureEnabled(false);
    auto token=pool.FrameArrived(winrt::auto_revoke,[box](auto&& sender,auto&&){box->receive<L>(sender);});
    auto unsubscribe=[&]{
        token.revoke();
        // A previously dispatched callback can still enter after revocation.
        {
            std::lock_guard<std::mutex> hold(box->lock);
            box->closed=true;
        }
        for(auto& item:box->pending) item.frame=nullptr;
    };
    auto run=[&](Lane63& lane,Pso& shader,int w,int h){
        auto base=g.heap->GetGPUDescriptorHandleForHeapStart().ptr;
        UINT params[]={UINT(cfg.w),UINT(cfg.h),UINT(cfg.ow),UINT(cfg.oh)};
        g.list->SetComputeRoot32BitConstants(0,4,params,0);
        g.list->SetComputeRootDescriptorTable(1,lane.srv);
        const bool rcas=profile.scaler()==3;
        auto dest=rcas?Native:Final;
        g.list->SetComputeRootDescriptorTable(2,{base+(2*dest+1)*g.stride});
        g.list->SetPipelineState(shader.Get());
        g.list->Dispatch((w+15)/16,(h+15)/16,1);
        if(rcas){
            // Same direct queue. Reuse the existing full-size scratch texture.
            g.barrier(g.tex[Native].Get(),UAV,Read);
            g.list->SetComputeRootDescriptorTable(1,{base+2*Native*g.stride});
            g.list->SetComputeRootDescriptorTable(2,{base+(2*Final+1)*g.stride});
            g.list->SetPipelineState(effects.combine.Get());
            g.list->Dispatch((w+15)/16,(h+15)/16,1);
            g.barrier(g.tex[Native].Get(),Read,UAV);
        }
    };
    int active=0,first=0,count=0;
    double period=16.667,cost=6,prev=0;
    UINT64 serial=0;
    auto reconstruct=[&](Lane63& lane,bool neural){
        if(neural){
            auto buf=lane.net->slot.out.buffer.Get();
            g.barrier(buf,UAV,UAV);
            g.list->SetComputeRootUnorderedAccessView(4,buf->GetGPUVirtualAddress());
        }
        run(lane,neural?effects.combine:effects.sharp,cfg.ow,cfg.oh);
    };
    double legacyArrival=0;
    auto present=[&](Lane63& lane){
        g.begin(0,0);
        reconstruct(lane,cfg.neural);
        auto b=back[swap->GetCurrentBackBufferIndex()].Get();
        auto final=g.tex[Final].Get();
        g.barrier(final,UAV,Src);
        g.barrier(b,D3D12_RESOURCE_STATE_PRESENT,Dst);
        D3D12_BOX area{0,0,0,UINT(cfg.ow),UINT(cfg.oh),1};
        D3D12_TEXTURE_COPY_LOCATION dst{},src{};
        dst.pResource=b; src.pResource=final;
        g.list->CopyTextureRegion(&dst,0,0,0,&src,&area);
        g.barrier(b,Dst,D3D12_RESOURCE_STATE_PRESENT);
        g.barrier(final,Src,UAV);
        execute(g);
        if constexpr(L>=Async) lane.row[6]=now();
        double entered=L==Monitor?now():0;
        auto status=swap->Present(0,DXGI_PRESENT_DO_NOT_WAIT);
        if(status!=DXGI_ERROR_WAS_STILL_DRAWING&&status!=S_OK)
            throw std::runtime_error("Presentation failed or occluded");
#ifdef NB_QUEUE73
        if(L==Monitor && !interactive && cfg.neural && count79<2048){
            auto& s=lane.net->slot;
            auto r=log79[count79++];
            r[0]=double(serial); r[1]=legacyArrival; r[2]=0; r[3]=s.submit;
            r[4]=s.completed.load(); r[5]=0; r[6]=entered; r[7]=now();
            r[8]=status==S_OK; r[9]=1; r[10]=s.submit-legacyArrival;
        }
#endif
        if constexpr(L!=Play) if(status==S_OK) ++submitted63;
        if constexpr(L>=Async){
            lane.row[7]=now(); lane.row[8]=status==S_OK?1:2;
            cost=.85*cost+.15*(lane.row[7]-lane.row[1]);
        }
    };
#ifdef NB_QUEUE73
#include "../phase74/ring.inl"
#endif
    bool focused=false;
    if(!RegisterHotKey(nullptr,63,MOD_CONTROL|MOD_ALT|MOD_NOREPEAT,VK_F10))
        throw std::runtime_error("Ctrl+Alt+F10 already registered");
    // Gaming already obtained foreground consent. Never take focus back on Alt+Tab.
    if(gaming && !fixture && GetForegroundWindow()!=hwnd){
        pause78=1;
        return;
    }
    if constexpr(!detail) if(!gaming&&!fixture) SetForegroundWindow(hwnd);
    session.StartCapture();
    started63=true;
    auto safetyDue=GetTickCount64()+1000;
    ULONGLONG submittedAt[2]{};
#ifdef NB_QUEUE73
    try {
#endif
    while(!quit63){
        guard();
        MSG msg{};
        while(PeekMessage(&msg,nullptr,0,0,PM_REMOVE)){
            if(msg.message==WM_HOTKEY||msg.message==WM_QUIT) quit63=true;
            DispatchMessage(&msg);
        }
        RECT rc{};
        if(quit63||!IsWindow(output)||!GetWindowThreadProcessId(hwnd,&owner)||owner!=pid) break;
        if(IsIconic(hwnd)||!IsWindowVisible(hwnd)){
            if(gaming) pause78=2;
            break;
        }
        if(!GetClientRect(hwnd,&rc)||rc.right!=cfg.w||rc.bottom!=cfg.h){
            if(gaming) pause78=3;
            break;
        }
        auto tick=GetTickCount64();
        if(tick>=safetyDue){
            if(!interactive && !safety63()) throw std::runtime_error("ACPI emergency or invalid safety reading");
            MONITORINFO current{sizeof(MONITORINFO)};
            if(gaming && (MonitorFromWindow(hwnd,MONITOR_DEFAULTTONEAREST)!=monitor ||
               GetDpiForWindow(hwnd)!=dpi || !GetMonitorInfoW(monitor,&current) ||
               !EqualRect(&current.rcMonitor,&original.rcMonitor))){
                pause78=4;
                break;
            }
            safetyDue=tick+1000;
        }
        if(gaming){
            if(!fixture && GetForegroundWindow()!=hwnd){
                pause78=1;
                break;
            }else if(!focused){
                focused=true;
                ShowWindow(output,SW_SHOWNOACTIVATE);
            }
        }
        if(active){
            auto& lane=lanes[first];
            auto& s=lane.net->slot;
            if(s.completed.load()){
                s.drain();
                if constexpr(detail) lane.row[5]=now();
                present(lane);
                first=(first+1)%depth;
                --active;
                continue;
            }
            if(tick-submittedAt[first]>3000) throw std::runtime_error("Request timeout");
        }
#ifdef NB_QUEUE73
        if(modern && service79()) continue;
        if(ring) retire74(serial%2);
        // Reserve one preview opportunity before taking a WGC lease. Keep it
        // across empty inboxes, window messages and obsolete frame discards.
        if(external76&&next76>0){
            double before=now(),left=next76-before;
            if(left>0){
                LARGE_INTEGER delay{};
                delay.QuadPart=-std::max(1LL,std::llround(left*10000));
                auto h=timer76.get();
                if(!SetWaitableTimer(h,&delay,0,nullptr,nullptr,FALSE)||
                   MsgWaitForMultipleObjectsEx(1,&h,100,QS_ALLINPUT,MWMO_INPUTAVAILABLE)==WAIT_FAILED)
                    throw std::runtime_error("Preview timer wait failed");
                waiting+=now()-before;
                continue;
            }
        }
        if(paced&&!credit){
            auto h=capacity.get();
            double before=now();
            auto status=MsgWaitForMultipleObjectsEx(1,&h,100,QS_ALLINPUT,MWMO_INPUTAVAILABLE);
            waiting+=now()-before;
            if(status==WAIT_FAILED||waiting>3000) throw std::runtime_error("Preview capacity timeout");
            if(status!=WAIT_OBJECT_0) continue;
            credit=true;
        }
#endif
        Arrival a,obsolete[3];
        int queued=0,discarded=0;
        {
            std::lock_guard<std::mutex> hold(box->lock);
            if(box->failed) throw std::runtime_error("WGC arrival failure");
            if(active<depth&&box->size){
                // Take a single newest lease after retirement, never close under the callback lock.
                while(gaming && box->size>1){
                    obsolete[discarded++]=std::move(box->pending[box->head]);
                    box->head=(box->head+1)%4;
                    --box->size;
                }
                queued=box->size--;
                a=std::move(box->pending[box->head]);
                box->head=(box->head+1)%4;
            }
        }
        for(int i=0;i<discarded;++i) obsolete[i].frame.Close();
        if(!a.frame){
            HANDLE wake=box->wake.get();
            if(MsgWaitForMultipleObjectsEx(1,&wake,100,QS_ALLINPUT,MWMO_INPUTAVAILABLE)==WAIT_FAILED)
                throw std::runtime_error("Capture wait failed");
            continue;
        }
        if constexpr(L!=Play) received63+=1+discarded;
        bool skip=queued>1;
        double* r=nullptr;
        if constexpr(detail){
            if(count>=512) throw std::runtime_error("Trace capacity");
            r=trace+10*count++;
            r[0]=a.time;r[1]=now();r[9]=queued;
            if(prev&&a.time>prev) period=.8*period+.2*std::clamp(a.time-prev,4.,100.);
            prev=a.time;
            double limit=cfg.policy==0?1000./60:cfg.policy==1?std::clamp(.8*period,8.,32.):
                         cfg.policy==3?std::clamp(33.33-cost,4.,30.):0;
            if(limit&&r[1]-a.time>limit) skip=true;
#ifdef NB_QUEUE73
            if(probe) metrics74[count-1][0]=now();
#endif
            marker.retire(ctx.Get(),fence->GetCompletedValue());
#ifdef NB_QUEUE73
            if(probe) metrics74[count-1][0]=now()-metrics74[count-1][0];
#endif
            if(skip) r[8]=queued>1?3:4;
        }
        if(skip&&L!=Blocking) continue;
        auto& f=a.frame;
        if(f.ContentSize().Width!=sz.Width||f.ContentSize().Height!=sz.Height){
            if(gaming) pause78=3;
            break;
        }
        auto access=f.Surface().as<::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess>();
        ComPtr<ID3D11Texture2D> surface;
        HR(access->GetInterface(IID_PPV_ARGS(&surface)));
        D3D11_TEXTURE2D_DESC d{};
        surface->GetDesc(&d);
        if(d.Width<region.right||d.Height<region.bottom||d.Format!=fmt) throw std::runtime_error("Surface mismatch");
        ++serial;
#ifdef NB_QUEUE73
        if(probe){
            if(paced){
                if(!credit) throw std::runtime_error("Missing preview credit");
                waits75[count-1]=waiting;
                waiting=0;
                credit=false;
            }
            if(external76){
                const double period=1e6/cfg.policy;
                const double admitted=now();
                if(!next76) next76=admitted;
                next76+=period*(1+std::floor((admitted-next76)/period));
                waits75[count-1]=waiting;
                waiting=0;
            }
            submit74(f,surface.Get(),r,gaming?0:count-1,a.time);
            continue;
        }
#endif
        if constexpr(detail) marker.issue(ctx.Get(),surface.Get(),serial,r);
        int k=(first+active)%depth;
        auto& lane=lanes[k];
        if(!skip&&!captureOnly) ctx->CopySubresourceRegion(lane.writer.Get(),0,0,0,0,surface.Get(),0,&region);
        HR(writer->Signal(fence.Get(),serial));
        ctx->Flush();
        HR(fence->SetEventOnCompletion(serial,ready.get()));
        if(WaitForSingleObject(ready.get(),3000)!=WAIT_OBJECT_0) throw std::runtime_error("Capture copy timeout");
        HR(dev->GetDeviceRemovedReason());
        f.Close();
        if constexpr(detail) r[3]=now();
        if(captureOnly){ r[8]=5; continue; }
        if(skip) continue;
        lane.row=r;
        if(!cfg.neural){present(lane);continue;}
        auto& s=lane.net->slot;
        if(s.active) throw std::runtime_error("Slot still owned");
        g.begin(0,0);
        auto input=s.in.buffer.Get();
        g.list->SetComputeRootUnorderedAccessView(3,input->GetGPUVirtualAddress());
        run(lane,effects.pack,320,360);
        g.barrier(input,UAV,UAV);
        execute(g);
        s.completed=0;
        submittedAt[k]=GetTickCount64();
        if constexpr(detail) r[4]=now();
        if constexpr(L==Monitor){ legacyArrival=a.time; s.submit=now(); }
        s.req.start_async();
        s.active=true;
        ++active;
    }
#ifdef NB_QUEUE73
    } catch(...){
        unsubscribe();
        if(ring){retire74(0);retire74(1);}
        throw;
    }
#endif
    if(gaming) ShowWindow(output,SW_HIDE);
    unsubscribe();
#ifdef NB_QUEUE73
    if(gaming){
        retire74(0);retire74(1);
        finish79();
        if(cfg.hybrid==78) replay74();
        if(modern && L==Monitor && !interactive && last79>=0){
            for(int k=0;k<2;++k){
                auto& s=lanes[k].net->slot;
                s.drain();
                if(auto r=slots74[k].requestLog) r[4]=s.completed.load();
            }
            replay74();
        }
    }
    else if(probe) finish74();
#endif
    session.Close();
    pool.Close();
    for(auto& l:lanes) if(l.net) l.net->slot.drain();
    if constexpr(detail){
        marker.retire(ctx.Get(),fence->GetCompletedValue());
        for(auto& e:marker.pool) if(e.row) ++marker.lost;
        summary[0]=count;summary[1]=marker.lost;
    }
}
}

API void stop63(){quit63=true;}
API int state63(double* v){
    v[0]=double(received63.load());v[1]=double(submitted63.load());
    return started63?1:0;
}
static const char* startSession(HWND hwnd,DWORD pid,Config* cfg,const wchar_t* shader,const char* model,
                        double* trace,double* summary,bool interactive,bool fixture=false) try {
    if(fixture && (interactive || cfg->level!=Monitor))
        throw std::runtime_error("Fixture requires guarded monitoring");
    if(interactive && (cfg->level>Monitor || cfg->level<Play || trace || cfg->hybrid==78))
        throw std::runtime_error("Diagnostics require the guarded session");
    pause78=0;quit63=false;started63=false;received63=0;submitted63=0;
    std::string failed;
    std::thread worker([&]{
        bool initialized=false;
        try {
            SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
            winrt::init_apartment(); initialized=true;
            if(!interactive && !safety63()) throw std::runtime_error("ACPI emergency or unavailable");
            pipe56=std::make_unique<Pipeline>();
            auto& p=*pipe56;
            create_matching_device(p.core,p.core.get_default_context("GPU"),p.match);
            p.gpu.init(p.match.device.Get());
            if(cfg->neural){
                if(PreviewProfile{cfg->policy}.play() || cfg->policy==768 || cfg->policy==772){
                    auto sharp=std::filesystem::path(shader).parent_path().parent_path()/L"phase63"/L"sharp.hlsl";
                    effects.sharp=effects.load(p.gpu,sharp.c_str(),"sharp");
                }
                effects.pack=effects.load(p.gpu,shader,cfg->hybrid?"packY":"prepare");
                effects.combine=effects.load(p.gpu,shader,cfg->hybrid?"hybrid":"guided");
            }else{
                int scaler=PreviewProfile{cfg->policy}.scaler();
                if(scaler!=1) effects.sharp=effects.load(p.gpu,shader,scaler>=2?"easu":"sharp");
                if(scaler==3) effects.combine=effects.load(p.gpu,shader,"rcas");
            }
            auto fn=cfg->level==Play?loop63<Play>:cfg->level==Monitor?loop63<Monitor>:
                    cfg->level==Async?loop63<Async>:loop63<Blocking>;
            fn(hwnd,pid,*cfg,model,trace,summary,interactive,fixture);
        }catch(const winrt::hresult_error& e){ failed=winrt::to_string(e.message()); }
         catch(const std::exception& e){ failed=e.what(); }
        UnregisterHotKey(nullptr,63);
        close63();
        effects=Extras{};
        pipe56.reset();
        if(initialized){winrt::clear_factory_cache();winrt::uninit_apartment();}
    });
    worker.join();
    started63=false;
    if(!failed.empty()) throw std::runtime_error(failed);
    return nullptr;
} FAIL

API const char* start63(HWND hwnd,DWORD pid,Config* cfg,const wchar_t* shader,const char* model,
                        double* trace,double* summary){
    return startSession(hwnd,pid,cfg,shader,model,trace,summary,false);
}
#ifdef NB_QUEUE73
// Isolated renderer comparisons use the same nonactivating preview even
// when Windows denies foreground. This entry never handles user play.
API const char* fixture79(HWND hwnd,DWORD pid,Config* cfg,const wchar_t* shader,const char* model,
                          double* trace,double* summary){
    return startSession(hwnd,pid,cfg,shader,model,trace,summary,false,true);
}
#endif
API const char* interactive63(HWND hwnd,DWORD pid,Config* cfg,const wchar_t* shader,const char* model,
                              double* trace,double* summary){
    return startSession(hwnd,pid,cfg,shader,model,trace,summary,true);
}
