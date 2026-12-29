// Reuse only the fixture's watchdog, QPC and cancellation support.
#define wmain unused_capture_main
#include "window_capture.cpp"
#undef wmain
#include <d3dcompiler.h>
#ifdef NB_QUEUE73
#include <d3d11_4.h>
#endif
#include <wrl/client.h>
using Microsoft::WRL::ComPtr;
#define CHECK60(op) winrt::check_hresult(op)

struct SourceTiming {
    double due,start,submit,returned,gpu=-1;
#ifdef NB_QUEUE73
    double scheduled=0, sampled=0;
    UINT load77=0, cap77=0;
    UINT64 completed=0;
#endif
    UINT present=0;
    DXGI_FRAME_STATISTICS stats{};
    HRESULT status=E_FAIL;
};

int wmain(int argc,wchar_t** argv) try {
#ifdef NB_QUEUE73
    require(argc>=5&&argc<=8,"source73 shader width rate queue [pace_millihz [transition [fixture]]]");
    const bool probe76=argc>=6;
    const bool probe77=argc>=7;
    const bool lifecycle=argc==8;
    const bool decorated=lifecycle && wcscmp(argv[7],L"decorated")==0;
    require(!lifecycle||decorated||wcscmp(argv[7],L"borderless")==0,"Bad fixture style");
    UINT pace=probe76?std::stoul(argv[5]):0;
    require(!pace||(pace>=10000&&pace<=120000),"Invalid pacing rate");
    UINT latency=std::stoul(argv[4]);
    require(latency==0||latency==1||latency==3,"Bad latency");
#else
    require(argc==4,"source60 shader width rate");
#endif
    UINT w=std::stoul(argv[2]), h=w*9/16, hz=std::stoul(argv[3]);
#ifdef NB_SOURCE62
    const bool freeRun=hz==0;
    if(freeRun) hz=60;
#else
    constexpr bool freeRun=false;
#endif
    bool validWidth=w==1280||w==1920;
#ifdef NB_QUEUE73
    validWidth=validWidth||(lifecycle&&w==1600);
#endif
    require(validWidth&&(hz==30||hz==45||hz==60),"Unsupported source configuration");
    require(SetConsoleCtrlHandler(stop_console,TRUE)!=0,"Console handler");
    SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    CounterQuery pdh;
    require(sample(pdh).safe(),"Source safety gate");
    ComPtr<ID3D11Device> dev;
    ComPtr<ID3D11DeviceContext> ctx;
    CHECK60(D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_HARDWARE,nullptr,0,nullptr,0,
        D3D11_SDK_VERSION,&dev,nullptr,&ctx));
    ComPtr<IDXGIDevice> dx;
    ComPtr<IDXGIAdapter> adapter;
    ComPtr<IDXGIFactory2> factory;
    CHECK60(dev.As(&dx));
    CHECK60(dx->GetAdapter(&adapter));
    CHECK60(adapter->GetParent(IID_PPV_ARGS(&factory)));
    DXGI_ADAPTER_DESC info{};
    CHECK60(adapter->GetDesc(&info));
    require(info.VendorId==0x8086,"Expected Intel GPU");
    ComPtr<ID3D11ComputeShader> kernels[4];
    int index=0;
    for(auto entry:{"geometry","occlusion","label","stampId"}){
        ComPtr<ID3DBlob> code,errors;
        auto hr=D3DCompileFromFile(argv[1],nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,entry,
            "cs_5_0",D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code,&errors);
        if(FAILED(hr)&&errors) std::cerr<<(char*)errors->GetBufferPointer();
        CHECK60(hr);
        CHECK60(dev->CreateComputeShader(code->GetBufferPointer(),code->GetBufferSize(),nullptr,&kernels[index++]));
    }
#ifdef NB_QUEUE73
    const UINT transition=probe77?std::stoul(argv[6]):0;
    ComPtr<ID3D11ComputeShader> light;
    if(transition){
        auto file=std::wstring(argv[1]);
        file=file.substr(0,file.find_last_of(L"/\\")+1)+L"heavy.hlsl";
        ComPtr<ID3DBlob> binary;
        CHECK60(D3DCompileFromFile(file.c_str(),nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,
            "geometry","cs_5_0",D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&binary,nullptr));
        CHECK60(dev->CreateComputeShader(binary->GetBufferPointer(),binary->GetBufferSize(),nullptr,&light));
    }
#endif
    DWORD style=WS_POPUP|WS_VISIBLE;
    RECT bounds{0,0,LONG(w),LONG(h)};
#ifdef NB_QUEUE73
    // Keep real non-client chrome without offering a resizable frame to desktop tilers.
    // The separate borderless cycle still exercises explicit resize and restore.
    if(lifecycle) style=decorated?(WS_CAPTION|WS_SYSMENU|WS_MINIMIZEBOX):WS_POPUP;
#endif
    HWND window=CreateWindowExW(0,L"STATIC",L"NeuroBridge flip source",style,
        0,0,bounds.right-bounds.left,bounds.bottom-bounds.top,nullptr,nullptr,GetModuleHandle(nullptr),nullptr);
    require(window!=nullptr,"Window creation");
#ifdef NB_QUEUE73
    if(decorated){
        // The primary monitor can differ from the system DPI.
        bounds={0,0,LONG(w),LONG(h)};
        require(AdjustWindowRectExForDpi(&bounds,style,FALSE,0,GetDpiForWindow(window)) &&
                SetWindowPos(window,nullptr,50,50,bounds.right-bounds.left,bounds.bottom-bounds.top,
                             SWP_NOZORDER|SWP_NOACTIVATE),"Fixture geometry");
    }
    if(lifecycle){
        // Finish non-client layout before showing the fixture and publishing its HWND.
        ShowWindow(window,SW_SHOWNORMAL);
        SetForegroundWindow(window);
        RECT client{};
        require(GetClientRect(window,&client)&&client.right==LONG(w)&&client.bottom==LONG(h),
                "Unexpected fixture client size");
    }
#endif
    DXGI_SWAP_CHAIN_DESC1 sc{};
    sc.Width=w; sc.Height=h; sc.Format=DXGI_FORMAT_R8G8B8A8_UNORM;
    sc.SampleDesc.Count=1; sc.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;
    sc.BufferCount=3; sc.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD;
#ifdef NB_QUEUE73
    if(latency) sc.Flags=DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT;
#endif
    ComPtr<IDXGISwapChain1> swap;
    CHECK60(factory->CreateSwapChainForHwnd(dev.Get(),window,&sc,nullptr,nullptr,&swap));
#ifdef NB_QUEUE73
    winrt::handle opportunity;
    if(latency){
        ComPtr<IDXGISwapChain2> chain;
        CHECK60(swap.As(&chain));
        CHECK60(chain->SetMaximumFrameLatency(latency));
        UINT actual=0;
        CHECK60(chain->GetMaximumFrameLatency(&actual));
        opportunity.attach(chain->GetFrameLatencyWaitableObject());
        require(actual==latency&&bool(opportunity),"Unverified DXGI latency");
    }
#endif
    ComPtr<ID3D11Texture2D> back,tex[2];
    CHECK60(swap->GetBuffer(0,IID_PPV_ARGS(&back)));
    D3D11_TEXTURE2D_DESC td{};
    back->GetDesc(&td);
    td.BindFlags=D3D11_BIND_SHADER_RESOURCE|D3D11_BIND_UNORDERED_ACCESS;
    td.MiscFlags=0;
    ComPtr<ID3D11UnorderedAccessView> uav[2];
    for(int k=0;k<2;k++){
        CHECK60(dev->CreateTexture2D(&td,nullptr,&tex[k]));
        CHECK60(dev->CreateUnorderedAccessView(tex[k].Get(),nullptr,&uav[k]));
    }
    ComPtr<ID3D11ShaderResourceView> srv;
    CHECK60(dev->CreateShaderResourceView(tex[0].Get(),nullptr,&srv));
    D3D11_BUFFER_DESC bd{};
    bd.ByteWidth=16; bd.BindFlags=D3D11_BIND_CONSTANT_BUFFER;
    ComPtr<ID3D11Buffer> params;
    CHECK60(dev->CreateBuffer(&bd,nullptr,&params));
    ctx->CSSetConstantBuffers(0,1,params.GetAddressOf());
    constexpr int limit=720;
    std::vector<SourceTiming> rows(limit);
    struct Queries {ComPtr<ID3D11Query> q[3];};
    std::vector<Queries> stamps(limit);
    for(auto& item:stamps) for(int k=0;k<3;k++){
        D3D11_QUERY_DESC desc{k?D3D11_QUERY_TIMESTAMP:D3D11_QUERY_TIMESTAMP_DISJOINT,0};
        CHECK60(dev->CreateQuery(&desc,&item.q[k]));
    }
    winrt::handle timer(CreateWaitableTimerExW(nullptr,nullptr,CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,
                                              TIMER_MODIFY_STATE|SYNCHRONIZE));
    require(bool(timer),"Source timer");
    auto tick=[](){ return qpc_seconds()*1000; };
    double origin=tick(), thermal=origin+1000;
    unsigned count=0, step=0;
#ifdef NB_QUEUE73
    bool draining=false;
    double beforeWait=0, epoch=origin, change=0;
    ComPtr<ID3D11Fence> completion;
    ComPtr<ID3D11DeviceContext4> producer;
    if(probe76){
        require(!latency&&freeRun,"Use the original free-running swap chain");
        ComPtr<ID3D11Device5> device;
        CHECK60(dev.As(&device));
        CHECK60(ctx.As(&producer));
        CHECK60(device->CreateFence(0,D3D11_FENCE_FLAG_NONE,IID_PPV_ARGS(&completion)));
    }
#endif
    while(!interrupted&&count<limit&&tick()<origin+11000){
        MSG msg{};
        while(PeekMessage(&msg,nullptr,0,0,PM_REMOVE)){
#ifdef NB_QUEUE73
            if(msg.message==WM_APP+73) draining=true;
            if(msg.message==WM_APP+77&&transition&&!change) change=tick();
            if(lifecycle&&msg.message==WM_APP+78){
                draining=true;
                if(msg.wParam==4){
                    ShowWindow(window,SW_RESTORE);
                    SetForegroundWindow(window);
                    draining=false;
                }else if(msg.wParam==5){
                    require(SetWindowPos(window,nullptr,0,0,1600,900,SWP_NOMOVE|SWP_NOZORDER),"Resize");
                    draining=false;
                }else if(msg.wParam==1)
                    require(SetWindowPos(window,nullptr,0,0,1024,576,SWP_NOMOVE|SWP_NOZORDER),"Resize");
                else if(msg.wParam==2) ShowWindow(window,SW_MINIMIZE);
                else if(msg.wParam==3)
                    require(CreateWindowW(L"STATIC",L"NeuroBridge focus target",WS_POPUP|WS_VISIBLE,
                        0,0,100,80,nullptr,nullptr,GetModuleHandle(nullptr),nullptr)!=nullptr,"Focus target");
            }
#endif
            DispatchMessage(&msg);
        }
        if(!IsWindow(window)) break;
        if(tick()>=thermal){
            require(sample(pdh).safe(),"Source emergency");
            thermal=tick()+1000;
        }
#ifdef NB_QUEUE73
        if(draining){
            MsgWaitForMultipleObjectsEx(0,nullptr,100,QS_ALLINPUT,MWMO_INPUTAVAILABLE);
            continue;
        }
#endif
        auto due=freeRun?tick():origin+step*1000./hz;
#ifdef NB_QUEUE73
        if(probe76){
            if(!beforeWait){
                beforeWait=tick();
                // Sample completed GPU work only. No blocking reads or lookahead.
                if(transition==2&&count>=8&&count%8==0){
                    auto& old=stamps[count-6].q;
                    D3D11_QUERY_DATA_TIMESTAMP_DISJOINT clock{};
                    UINT64 a=0,b=0;
                    auto ready=[&](auto& q,auto& v){
                        auto status=ctx->GetData(q.Get(),&v,sizeof v,D3D11_ASYNC_GETDATA_DONOTFLUSH);
                        CHECK60(status);
                        return status==S_OK;
                    };
                    if(ready(old[0],clock)&&!clock.Disjoint&&clock.Frequency&&
                       ready(old[1],a)&&ready(old[2],b)&&b>a){
                        double ms=1000.*(b-a)/clock.Frequency;
                        UINT limit=UINT(std::clamp(970000./ms,20000.,60000.));
                        bool backlog=count-rows[count-1].completed>=2;
                        if((backlog&&limit+1200<pace)||(limit>pace+3000&&!backlog)){
                            pace=std::min(limit,pace+8000);
                            epoch=rows[count-1].start;
                            step=1;
                        }
                    }
                }
            }
            due=pace?epoch+step*1e6/pace:beforeWait;
        }
#endif
        double left=due-tick();
        if(left>0){
            LARGE_INTEGER t{};
            t.QuadPart=-std::max(1LL,std::llround(left*10000));
            require(SetWaitableTimer(timer.get(),&t,0,nullptr,nullptr,FALSE)!=0,"Timer arm");
            auto handle=timer.get();
            require(MsgWaitForMultipleObjectsEx(1,&handle,100,QS_ALLINPUT,MWMO_INPUTAVAILABLE)!=WAIT_FAILED,"Timer wait");
            continue;
        }
#ifdef NB_QUEUE73
        if(opportunity){
            HANDLE handle=opportunity.get();
            auto status=MsgWaitForMultipleObjectsEx(1,&handle,500,QS_ALLINPUT,MWMO_INPUTAVAILABLE);
            if(status==WAIT_OBJECT_0+1) continue;
            require(status==WAIT_OBJECT_0,"Frame latency wait failed or timed out");
        }
#endif
        auto& row=rows[count];
        row.due=due; row.start=tick();
        step=std::max(step+1,UINT((row.start-origin)*hz/1000)+1);
#ifdef NB_QUEUE73
        if(probe76){
            double elapsed=row.start-change;
            row.load77=!change?0:elapsed<600?1:elapsed<2000?2:elapsed<2600?3:4;
            row.cap77=pace;
            row.scheduled=due;
            row.due=beforeWait;
            beforeWait=0;
            if(pace) step=std::max(UINT(std::llround((due-epoch)*pace/1e6))+1,
                                  UINT((row.start-epoch)*pace/1e6)+1);
        }
#endif
        auto& q=stamps[count].q;
        ctx->Begin(q[0].Get());
        ctx->End(q[1].Get());
        const UINT scenes[]={2,3,4,0};
        UINT data[]={w,h,scenes[(count/15)%4],count%15};
        ctx->UpdateSubresource(params.Get(),0,nullptr,data,0,0);
        for(int k=0;k<4;k++){
            if(k==3){
                data[3]=count+1;
                ctx->UpdateSubresource(params.Get(),0,nullptr,data,0,0);
            }
#ifdef NB_QUEUE73
            if(k==0&&(row.load77==1||row.load77==3)) ctx->CSSetShader(light.Get(),nullptr,0);
            else
#endif
            ctx->CSSetShader(kernels[k].Get(),nullptr,0);
            ctx->CSSetUnorderedAccessViews(0,1,uav[k!=0].GetAddressOf(),nullptr);
            if(k==1) ctx->CSSetShaderResources(0,1,srv.GetAddressOf());
            ctx->Dispatch(k==3?24:k==2?27:(w+15)/16,k==3?1:k==2?5:(h+15)/16,1);
        }
        ID3D11ShaderResourceView* empty=nullptr;
        ID3D11UnorderedAccessView* none=nullptr;
        ctx->CSSetShaderResources(0,1,&empty);
        ctx->CSSetUnorderedAccessViews(0,1,&none,nullptr);
        ctx->CopyResource(back.Get(),tex[1].Get());
        ctx->End(q[2].Get());
        ctx->End(q[0].Get());
#ifdef NB_QUEUE73
        if(probe76) CHECK60(producer->Signal(completion.Get(),count+1));
#endif
        row.submit=tick();
        require(swap->Present(0,0)==S_OK,"Source Present failed");
        row.returned=tick();
#ifdef NB_QUEUE73
        if(probe76){
            row.completed=completion->GetCompletedValue();
            row.sampled=tick();
            require(row.completed<=count+1,"Source fence invalid");
        }
#endif
        CHECK60(swap->GetLastPresentCount(&row.present));
        row.status=swap->GetFrameStatistics(&row.stats);
        if(++count==1) std::cout<<uintptr_t(window)<<std::endl;
    }
    ctx->Flush();
    double until=tick()+2000;
    auto read=[&](ID3D11Query* query,auto& value){
        for(;;){
            auto hr=ctx->GetData(query,&value,sizeof(value),0);
            CHECK60(hr);
            if(hr==S_OK) break;
            require(tick()<until,"Timestamp timeout");
            Sleep(1);
        }
    };
    std::cout<<std::fixed<<std::setprecision(6);
    for(unsigned i=0;i<count;i++){
        auto& q=stamps[i].q;
        D3D11_QUERY_DATA_TIMESTAMP_DISJOINT clock{};
        UINT64 a,b;
        read(q[0].Get(),clock);
        read(q[1].Get(),a); read(q[2].Get(),b);
        auto& r=rows[i];
        if(!clock.Disjoint&&clock.Frequency&&b>=a) r.gpu=(b-a)*1000./clock.Frequency;
        std::cout<<r.due<<" "<<r.start<<" "<<r.submit<<" "<<r.returned<<" "<<r.gpu
                 <<" "<<r.present<<" "<<r.status<<" "<<r.stats.PresentCount<<" "
                 <<r.stats.PresentRefreshCount<<" "<<r.stats.SyncQPCTime.QuadPart;
#ifdef NB_QUEUE73
        if(probe76) std::cout<<" "<<r.scheduled<<" "<<r.completed<<" "<<r.sampled;
#endif
#ifdef NB_QUEUE73
        if(probe77) std::cout<<" "<<r.stats.SyncRefreshCount<<" "<<r.load77<<" "<<r.cap77;
#endif
        std::cout<<"\n";
    }
    return interrupted?130:0;
} catch(const std::exception& ex){std::cerr<<ex.what()<<"\n";return 1;}
  catch(const winrt::hresult_error& ex){std::cerr<<winrt::to_string(ex.message())<<"\n";return 1;}
