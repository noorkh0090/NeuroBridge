// Owned fixture only. Same-adapter shared BGRA surface, one writer then one reader.
namespace {
namespace cap=winrt::Windows::Graphics::Capture;
namespace dx58=winrt::Windows::Graphics::DirectX;
struct Preview {
    HWND window=CreateWindowExW(WS_EX_NOACTIVATE,L"STATIC",L"NeuroBridge 58",
        WS_POPUP|WS_VISIBLE,0,0,1920,1080,nullptr,nullptr,GetModuleHandle(nullptr),nullptr);
    ~Preview(){ if(window) DestroyWindow(window); }
};

void external(HWND hwnd,DWORD pid,int count,double* rows,void* verify){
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
    Resource bgra;
    HR(g.d->CreateCommittedResource(&props,D3D12_HEAP_FLAG_SHARED,&desc,D3D12_RESOURCE_STATE_COMMON,nullptr,IID_PPV_ARGS(&bgra)));
    WindowsHandle handle,ready;
    HR(g.d->CreateSharedHandle(bgra.Get(),nullptr,GENERIC_ALL,nullptr,&handle.value));
    ComPtr<ID3D11Texture2D> wrapped;
    HR(bridge->OpenSharedResource1(handle.value,IID_PPV_ARGS(&wrapped)));
    ComPtr<ID3D11Fence> fence;
    HR(bridge->CreateFence(0,D3D11_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));
    ready.value=CreateEventW(nullptr,FALSE,FALSE,nullptr);
    if(!ready.value) throw std::runtime_error("Copy completion event failed");
    std::cerr<<"Shared texture opened\n";
    auto cpu=g.heap->GetCPUDescriptorHandleForHeapStart();
    cpu.ptr+=2*Enhanced*g.stride;
    g.d->CreateShaderResourceView(bgra.Get(),nullptr,cpu);
    auto run=[&](Pso& ps,Texture dst,int w,int h){
        auto base=g.heap->GetGPUDescriptorHandleForHeapStart().ptr;
        g.list->SetComputeRootDescriptorTable(1,{base+2*Enhanced*g.stride});
        g.list->SetComputeRootDescriptorTable(2,{base+(2*dst+1)*g.stride});
        g.list->SetPipelineState(ps.Get());
        g.list->Dispatch((w+15)/16,(h+15)/16,1);
    };
    Preview preview;
    if(!preview.window) throw std::runtime_error("Preview failed");
    DXGI_SWAP_CHAIN_DESC1 sc{};
    sc.Width=Width; sc.Height=Height; sc.Format=DXGI_FORMAT_R8G8B8A8_UNORM;
    sc.SampleDesc.Count=1; sc.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;
    sc.BufferCount=2; sc.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD;
    ComPtr<IDXGISwapChain1> chain;
    HR(dxgi->CreateSwapChainForHwnd(g.queue.Get(),preview.window,&sc,nullptr,nullptr,&chain));
    ComPtr<IDXGISwapChain3> swap;
    HR(chain.As(&swap));
    Resource back[2];
    for(UINT i=0;i<2;i++) HR(swap->GetBuffer(i,IID_PPV_ARGS(&back[i])));
    auto pool=cap::Direct3D11CaptureFramePool::CreateFreeThreaded(projected,
        dx58::DirectXPixelFormat::B8G8R8A8UIntNormalized,2,item.Size());
    auto session=pool.CreateCaptureSession(item);
    auto event=std::make_shared<winrt::handle>(CreateEventW(nullptr,FALSE,FALSE,nullptr));
    auto token=pool.FrameArrived(winrt::auto_revoke,[event](auto&&,auto&&){ SetEvent(event->get()); });
    session.IsCursorCaptureEnabled(false);
    session.StartCapture();
    std::cerr<<"WGC started\n";
    auto& s=game->slot;
    double until=now()+4000;
    for(int i=0;i<count;) {
        guard();
        MSG msg{};
        while(PeekMessage(&msg,nullptr,0,0,PM_REMOVE)) DispatchMessage(&msg);
        if(!IsWindow(hwnd)||!IsWindow(preview.window)||now()>until)
            throw std::runtime_error("Capture closed or timed out");
        if(WaitForSingleObject(event->get(),100)!=WAIT_OBJECT_0) continue;
        auto frame=pool.TryGetNextFrame();
        if(!frame) continue;
        auto newer=pool.TryGetNextFrame();
        if(newer) {frame.Close();frame=newer;}
        auto r=rows+10*i;
        r[0]=now();
        if(frame.ContentSize().Width!=1280||frame.ContentSize().Height!=720)
            throw std::runtime_error("Fixture resized");
        auto a=frame.Surface().as<::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess>();
        ComPtr<ID3D11Texture2D> surface;
        HR(a->GetInterface(IID_PPV_ARGS(&surface)));
        D3D11_TEXTURE2D_DESC d{};
        surface->GetDesc(&d);
        if(d.Width!=1280||d.Height!=720||d.Format!=fmt) throw std::runtime_error("WGC format");
        ctx->CopyResource(wrapped.Get(),surface.Get());
        HR(writer->Signal(fence.Get(),i+1));
        ctx->Flush();
        r[1]=now();
        HR(fence->SetEventOnCompletion(i+1,ready.value));
        if(WaitForSingleObject(ready.value,1500)!=WAIT_OBJECT_0)
            throw std::runtime_error("D3D11 copy timeout");
        r[3]=now();
        // Simultaneous-access texture promotes from COMMON for each SRV read
        // and decays after each fence-confirmed ExecuteCommandLists.
        g.begin(0,i);
        auto buf=s.in.buffer.Get();
        g.list->SetComputeRootUnorderedAccessView(3,buf->GetGPUVirtualAddress());
        run(effects.pack,Depth,320,360);
        g.barrier(buf,UAV,UAV);
        g.finish(r+2,1);
        frame.Close();
        submit(s,i,r);
        s.drain();
        r[5]=s.completed.load();
        g.begin(0,i);
        auto out=s.out.buffer.Get();
        g.barrier(out,UAV,UAV);
        g.list->SetComputeRootUnorderedAccessView(4,out->GetGPUVirtualAddress());
        run(hybrid,Final,Width,Height);
        g.stamp(1);
        auto b=back[swap->GetCurrentBackBufferIndex()].Get();
        auto final=g.tex[Final].Get();
        g.barrier(final,UAV,Src);
        g.barrier(b,D3D12_RESOURCE_STATE_PRESENT,Dst);
        g.list->CopyResource(b,final);
        g.barrier(b,Dst,D3D12_RESOURCE_STATE_PRESENT);
        g.barrier(final,Src,UAV);
        g.finish(r+6,2);
        s.owner=-1;
        r[8]=now();
        auto status=swap->Present(0,0);
        HR(status);
        if(status!=S_OK) throw std::runtime_error("Preview occluded");
        r[9]=now();
        if(!i || i==count-1)
            g.snapshot(Final,Width,Height,static_cast<unsigned char*>(verify)+(i?Width*Height*4:0));
        ++i;
    }
    token.revoke();
    session.Close();
    pool.Close();
    std::cerr<<"Capture complete\n";
    g.d->CreateShaderResourceView(g.tex[Enhanced].Get(),nullptr,cpu);
}
}
API const char* window58(HWND hwnd,DWORD pid,int count,double* rows,void* verify) try {
    std::string failure;
    std::thread worker([&]{
        try {
            winrt::init_apartment();
            external(hwnd,pid,count,rows,verify);
        } catch(const winrt::hresult_error& e){ failure=winrt::to_string(e.message())+" "+std::to_string(e.code().value); }
          catch(const std::exception& e){ failure=e.what(); }
        winrt::uninit_apartment();
    });
    worker.join();
    if(!failure.empty()) throw std::runtime_error(failure);
    return nullptr;
} FAIL
