#ifndef NB_ISOLATE60
#include "../phase58/contention.cpp"
#endif
#include <mutex>

namespace {
using Frame=cap::Direct3D11CaptureFrame;
struct Arrival {
    Frame frame{nullptr};
    double time=0;
};
struct Inbox {
    winrt::handle wake{CreateEventW(nullptr,FALSE,FALSE,nullptr)};
    std::mutex lock;
    Arrival pending[4];
    int head=0,size=0;
    bool closed=false,failed=false;
    void receive(cap::Direct3D11CaptureFramePool const& sender) noexcept {
        auto t=now();
        std::lock_guard<std::mutex> hold(lock);
        if(closed) return;
        try {
            if(auto f=sender.TryGetNextFrame()){
                if(size==4) failed=true;
                else pending[(head+size++)%4]={std::move(f),t};
            }
        } catch(...){failed=true;}
        SetEvent(wake.get());
    }
};
struct Lane {
    Resource image;
    WindowsHandle handle;
    ComPtr<ID3D11Texture2D> writer;
    D3D12_GPU_DESCRIPTOR_HANDLE srv{};
};
constexpr int Columns=18;
void delivery(HWND hwnd,DWORD pid,int mode,double* rows,double* bounds) {
    const bool triple=mode>=20;
    if(triple) mode-=20;
    const bool faster=mode>=10;
    if(faster) mode-=10;
    DWORD owner=0;
    if(!GetWindowThreadProcessId(hwnd,&owner)||owner!=pid||!IsWindowVisible(hwnd))
        throw std::runtime_error("Invalid fixture HWND");
    auto& g=mainGpu();
    auto factory=winrt::get_activation_factory<cap::GraphicsCaptureItem,IGraphicsCaptureItemInterop>();
    cap::GraphicsCaptureItem item{nullptr};
    HR(factory->CreateForWindow(hwnd,winrt::guid_of<cap::IGraphicsCaptureItem>(),winrt::put_abi(item)));
    if(item.Size().Width!=1280||item.Size().Height!=720) throw std::runtime_error("Fixture size");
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
    desc.Format=fmt;
    desc.Flags=D3D12_RESOURCE_FLAG_ALLOW_SIMULTANEOUS_ACCESS|D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
    D3D12_HEAP_PROPERTIES props{};
    props.Type=D3D12_HEAP_TYPE_DEFAULT;
    props.CreationNodeMask=props.VisibleNodeMask=1;

    auto box=std::make_shared<Inbox>();
    Lane lanes[2];
    const int depth=mode==7?2:1;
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
    ComPtr<ID3D12Fence> queueFence;
#ifdef NB_ISOLATE60
    if(queueWait60){
        WindowsHandle handle;
        HR(bridge->CreateFence(0,D3D11_FENCE_FLAG_SHARED,IID_PPV_ARGS(&fence)));
        HR(fence->CreateSharedHandle(nullptr,GENERIC_ALL,nullptr,&handle.value));
        HR(g.d->OpenSharedHandle(handle.value,IID_PPV_ARGS(&queueFence)));
    } else
#endif
    { HR(bridge->CreateFence(0,D3D11_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence))); }
    winrt::handle ready(CreateEventW(nullptr,FALSE,FALSE,nullptr));
    D3D11_TEXTURE2D_DESC strip{};
    strip.Width=384; strip.Height=256; strip.ArraySize=strip.MipLevels=strip.SampleDesc.Count=1;
    strip.Format=fmt; strip.Usage=D3D11_USAGE_STAGING; strip.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
    ComPtr<ID3D11Texture2D> markers;
    HR(dev->CreateTexture2D(&strip,nullptr,&markers));
    std::unique_ptr<Preview> preview;
    ComPtr<IDXGISwapChain3> swap;
    Resource back[3];
    bool display=mode>=3;
#ifdef NB_ISOLATE60
    display=display && !probe60;
#endif
    if(display){
        preview=std::make_unique<Preview>();
        DXGI_SWAP_CHAIN_DESC1 sc{};
        sc.Width=Width; sc.Height=Height; sc.Format=DXGI_FORMAT_R8G8B8A8_UNORM;
        sc.SampleDesc.Count=1; sc.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;
        sc.BufferCount=triple?3:2; sc.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD;
#ifdef NB_GUIDE61
        if(tight61) sc.Flags=DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT;
#endif
        ComPtr<IDXGISwapChain1> chain;
        HR(dxgi->CreateSwapChainForHwnd(g.queue.Get(),preview->window,&sc,nullptr,nullptr,&chain));
        HR(chain.As(&swap));
#ifdef NB_GUIDE61
        if(tight61) HR(swap->SetMaximumFrameLatency(1));
#endif
        for(UINT i=0;i<sc.BufferCount;i++) HR(swap->GetBuffer(i,IID_PPV_ARGS(&back[i])));
    }
    int poolDepth=4, interval=4;
#ifdef NB_GUIDE61
    poolDepth=pool61;
    interval=interval61;
#endif
    auto pool=cap::Direct3D11CaptureFramePool::CreateFreeThreaded(projected,dx58::DirectXPixelFormat::B8G8R8A8UIntNormalized,poolDepth,item.Size());
    auto session=pool.CreateCaptureSession(item);
    bounds[3]=bounds[4]=-1;
    if(auto control=session.try_as<cap::IGraphicsCaptureSession5>()){
        bounds[3]=control.MinUpdateInterval().count()/10000.;
        if(faster) control.MinUpdateInterval(std::chrono::milliseconds(interval));
        bounds[4]=control.MinUpdateInterval().count()/10000.;
    } else if(faster) throw std::runtime_error("MinUpdateInterval unavailable");
    auto token=pool.FrameArrived(winrt::auto_revoke,[box](auto&& sender,auto&&){box->receive(sender);});
    session.IsCursorCaptureEnabled(false);
    auto slot=[&](int k)->Slot& {return request(mode==8?7:6,k);};
#ifdef NB_ISOLATE60
    auto selected=[&](int k)->Slot& {return probe60=='H'?minimal60->slot:slot(k);};
#else
    auto& selected=slot;
#endif
    if(mode>=6) for(int k=0;k<depth;k++){
        auto* s=&selected(k);
        s->req.set_callback([s,box](std::exception_ptr ex){
            s->completed.store(ex?-1.:now());
            SetEvent(box->wake.get());
        });
    }
    auto run=[&](int k,Pso& ps,Texture dst,int w,int h){
        auto base=g.heap->GetGPUDescriptorHandleForHeapStart().ptr;
        g.list->SetComputeRootDescriptorTable(1,lanes[k].srv);
        g.list->SetComputeRootDescriptorTable(2,{base+(2*dst+1)*g.stride});
        g.list->SetPipelineState(ps.Get());
        g.list->Dispatch((w+15)/16,(h+15)/16,1);
    };

    auto present=[&](double* r){
        if(!display){
            g.finish(r+12,1);
            r[14]=now();
            return;
        }
        g.stamp(1);
        auto b=back[swap->GetCurrentBackBufferIndex()].Get();
        auto final=g.tex[Final].Get();
        g.barrier(final,UAV,Src);
        g.barrier(b,D3D12_RESOURCE_STATE_PRESENT,Dst);
        g.list->CopyResource(b,final);
        g.barrier(b,Dst,D3D12_RESOURCE_STATE_PRESENT);
        g.barrier(final,Src,UAV);
        g.finish(r+12,2);
        r[14]=now();
        auto status=swap->Present(0,DXGI_PRESENT_DO_NOT_WAIT);
        r[15]=now();
        if(status==DXGI_ERROR_WAS_STILL_DRAWING) r[16]=2;
        else if(status!=S_OK) throw std::runtime_error("Unexpected presentation status");
        else r[16]=1;
    };
    session.StartCapture();
    bounds[0]=now()+250;
    bounds[1]=bounds[0]+1500;
#ifdef NB_ISOLATE60
    bounds[1]=bounds[0]+2400;
#endif
#ifdef NB_GUIDE61
    bounds[1]=bounds[0]+windowMs61;
#endif
    int count=0,accepted=0,first=0,active=0;
    for(;;){
        guard();
        MSG msg{};
        while(PeekMessage(&msg,nullptr,0,0,PM_REMOVE)) DispatchMessage(&msg);
        if(!IsWindow(hwnd) || (preview&&!IsWindow(preview->window))) throw std::runtime_error("Window closed");
        if(active && selected(first).completed.load()!=0){
            auto& s=selected(first);
            auto r=rows+Columns*s.owner;
            s.drain();
            r[10]=s.completed.load();
            r[11]=now();
            g.begin(0,s.owner);
            auto out=s.out.buffer.Get();
            g.barrier(out,UAV,UAV);
            g.list->SetComputeRootUnorderedAccessView(4,out->GetGPUVirtualAddress());
            run(first,mode==8?hybrid:effects.combine,Final,Width,Height);
            present(r);
            s.owner=-1;
            first=(first+1)%depth;
            --active;
            continue;
        }
        bool ending=now()>=bounds[1]+100;
        Arrival a;
        int queued=0;
        {
            std::lock_guard<std::mutex> hold(box->lock);
            if(box->failed) throw std::runtime_error("WGC inbox failure");
            if(ending) box->closed=true;
            if(box->size && active<depth){
                queued=box->size;
                a=std::move(box->pending[box->head]);
                box->head=(box->head+1)%4;
                --box->size;
            }
        }
        if(!a.frame){
            if(ending&&!active) break;
            if((active&&now()-selected(first).submit>3000)||now()>bounds[1]+4000)
                throw std::runtime_error("Request watchdog");
            HR(WaitForSingleObject(box->wake.get(),40)==WAIT_FAILED?E_FAIL:S_OK);
            continue;
        }
        if(count>=256) throw std::runtime_error("Trace capacity");
        const int i=count++;
        auto r=rows+Columns*i;
        r[0]=a.time; r[1]=now(); r[17]=queued;
        auto& f=a.frame;
        if(f.ContentSize().Width!=1280||f.ContentSize().Height!=720)
            throw std::runtime_error("Fixture resize");
        auto access=f.Surface().as<::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess>();
        ComPtr<ID3D11Texture2D> surface;
        HR(access->GetInterface(IID_PPV_ARGS(&surface)));
        D3D11_TEXTURE2D_DESC d{};
        surface->GetDesc(&d);
        if(d.Width!=1280||d.Height!=720||d.Format!=fmt) throw std::runtime_error("WGC format");
        r[2]=now();
        // Trace only. Defer mapping all 1,536-byte marker strips to after the run.
        D3D11_BOX region{8,56,0,392,57,1};
        ctx->CopySubresourceRegion(markers.Get(),0,0,i,0,surface.Get(),0,&region);
        bool skip=mode>=3 && (queued>1 || now()-a.time>1000./60);
        int k=accepted%depth;
        if(mode>=2&&!skip) ctx->CopyResource(lanes[k].writer.Get(),surface.Get());
        HR(writer->Signal(fence.Get(),count));
        ctx->Flush();
        r[3]=now();
        if(queueFence&&!skip){
            HR(g.queue->Wait(queueFence.Get(),count));
        } else {
            HR(fence->SetEventOnCompletion(count,ready.get()));
            if(WaitForSingleObject(ready.get(),1500)!=WAIT_OBJECT_0) throw std::runtime_error("Copy timeout");
            r[4]=now();
            f.Close();
        }
        if(skip){r[16]=queued>1?3:4;continue;}
        if(mode<=2) continue;
        ++accepted;
        g.begin(0,i);
        r[5]=now();
        if(mode<6){
#ifdef NB_GUIDE61
            if(direct61) run(k,effects.sharp,Final,160*16,90*16);
            else
#endif
            run(k,mode==3?g.pso[Linear]:mode==4?effects.sharp:effects.direct,
                Final,mode==5?640:1920,mode==5?360:1080);
            present(r);
        } else {
            auto& s=selected(k);
            if(s.owner!=-1 || s.active) throw std::runtime_error("Slot collision");
            auto b=s.in.buffer.Get();
            g.list->SetComputeRootUnorderedAccessView(3,b->GetGPUVirtualAddress());
            run(k,effects.pack,Depth,320,360);
            g.barrier(b,UAV,UAV);
            g.finish(r+6,1);
#ifdef NB_ISOLATE60
            if(queueFence){
                if(fence->GetCompletedValue()<UINT64(count)) throw std::runtime_error("Copy not complete");
                f.Close();
            }
            if(probe60=='E'){
                r[14]=now();
                continue;
            }
#endif
            double tmp[5]{};
            submit(s,i,tmp);
            r[8]=tmp[4];
            r[9]=now();
            ++active;
        }
    }
    token.revoke();
    session.Close();
    pool.Close();
#ifdef NB_ISOLATE60
    if(queueFence && accepted){
        // Replay the last retained BGRA through the original blocking boundary.
        // Compare outside the timed cohort. No source-process resource access.
        std::vector<unsigned char> snapshot(Width*Height*4),control(snapshot.size());
        g.snapshot(Final,Width,Height,snapshot.data());
        auto& s=selected(0);
        auto in=s.in.buffer.Get(),out=s.out.buffer.Get();
        g.begin(0,count);
        g.list->SetComputeRootUnorderedAccessView(3,in->GetGPUVirtualAddress());
        run(0,effects.pack,Depth,320,360);
        g.barrier(in,UAV,UAV);
        double scratch[5]{};
        g.finish(scratch,1);
        submit(s,count,scratch);
        s.drain();
        g.begin(0,count);
        g.barrier(out,UAV,UAV);
        g.list->SetComputeRootUnorderedAccessView(4,out->GetGPUVirtualAddress());
        run(0,mode==8?hybrid:effects.combine,Final,Width,Height);
        g.finish(scratch,1);
        s.owner=-1;
        g.snapshot(Final,Width,Height,control.data());
        if(snapshot!=control) throw std::runtime_error("Retained surface replay mismatch");
        bounds[5]=1;
    }
#endif
    D3D11_MAPPED_SUBRESOURCE map{};
    HR(ctx->Map(markers.Get(),0,D3D11_MAP_READ,0,&map));
    for(int i=0;i<count;i++){
        auto p=static_cast<unsigned char*>(map.pData)+map.RowPitch*i;
        unsigned bits=0;
        static_assert(5+12*31<384);
        for(int j=0;j<32;j++) bits|=unsigned(p[(5+12*j)*4]>128)<<j;
        rows[Columns*i+7]=((bits>>16)^(bits&65535))==65535?int(bits&65535):-1;
    }
    ctx->Unmap(markers.Get(),0);
    bounds[2]=count;
    for(int k=0;k<depth;k++){
        auto t=k?Second:Enhanced;
        auto cpu=g.heap->GetCPUDescriptorHandleForHeapStart();
        cpu.ptr+=t*2*g.stride;
        g.d->CreateShaderResourceView(g.tex[t].Get(),nullptr,cpu);
    }
}
}
API const char* window59(HWND hwnd,DWORD pid,int mode,double* rows,double* bounds) try {
    std::string failure;
    std::thread worker([&]{
        bool initialized=false;
        try {
            winrt::init_apartment();
            initialized=true;
            delivery(hwnd,pid,mode,rows,bounds);
        } catch(const winrt::hresult_error& e){failure=winrt::to_string(e.message());}
          catch(const std::exception& e){failure=e.what();}
        if(initialized){
            // A block may own the last apartment. Release cached WGC factories first.
            winrt::clear_factory_cache();
            winrt::uninit_apartment();
        }
    });
    worker.join();
    if(!failure.empty()) throw std::runtime_error(failure);
    return nullptr;
} FAIL
