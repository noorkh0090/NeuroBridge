#include "../phase57/workloads.cpp"
#include <d3d11_4.h>
#include <windows.graphics.capture.interop.h>
#include <windows.graphics.directx.direct3d11.interop.h>
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>

namespace {
Pso hybrid, blur;
std::unique_ptr<Fraction> other, game;
Gpu& mainGpu(){ return pipe56->gpu; }

struct Load {
    Gpu gpu;
    std::atomic<bool> quit{false};
    std::thread worker;
    std::string failure;
    std::vector<std::array<double,3>> rows;
    void join() {
        quit=true;
        if(worker.joinable()) worker.join();
    }
    ~Load(){ join(); }
    void run(int kind,int percent) try {
        WindowsHandle timer;
        timer.value=CreateWaitableTimerExW(nullptr,nullptr,CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,
                                          TIMER_MODIFY_STATE|SYNCHRONIZE);
        if(!timer.value) throw std::runtime_error("High resolution timer unavailable");
        double start=now();
        for(int f=0;!quit && !stopped && f<16384 && now()-start<10000;f++) {
            double a=now(), cost;
            gpu.begin(0,f,true);
            if(kind==1) dispatch(gpu,Geometry,effects.reference,Color,Native);
            else {
                gpu.dispatch(Geometry,Color,Depth,Width,Height);
                dispatch(gpu,Linear,blur,Depth,Native);
                gpu.list->SetComputeRoot32BitConstant(0,1,2);
                dispatch(gpu,Linear,blur,Native,Final);
            }
            gpu.finish(&cost,1);
            double b=now();
            rows.push_back({a,b,cost});
            double slack=cost*100/percent-(b-a);
            if(slack>0) {
                LARGE_INTEGER t{};
                t.QuadPart=-std::max<LONGLONG>(1,LONGLONG(slack*10000));
                if(!SetWaitableTimer(timer.value,&t,0,nullptr,nullptr,FALSE) ||
                   WaitForSingleObject(timer.value,1000)!=WAIT_OBJECT_0)
                    throw std::runtime_error("Load timer failure");
            }
        }
        if(!quit && !stopped) throw std::runtime_error("Renderer limit");
    } catch(const std::exception& e){ failure=e.what(); stopped=true; }
};
std::unique_ptr<Load> load58;
}

API const char* setup58(const wchar_t* file,const wchar_t* fx,const char* original,const char* fitted) try {
    other=std::make_unique<Fraction>();
    other->init(*pipe56,original);
    game=std::make_unique<Fraction>();
    game->init(*pipe56,fitted);
    for(auto f:{fraction.get(),other.get(),game.get()})
        if(f->model.devices!=fraction->model.devices) throw std::runtime_error("Device mismatch");
    hybrid=effects.load(mainGpu(),file,"hybrid");
    load58=std::make_unique<Load>();
    auto& g=load58->gpu;
    g.init(mainGpu().d.Get());
    effects.reference=effects.load(g,fx,"reference");
    blur=effects.load(g,file,"blur");
    load58->rows.reserve(16384);
    return nullptr;
} FAIL

API const char* launch58(int kind,int percent) try {
    guard();
    auto& l=*load58;
    if(l.worker.joinable()) throw std::runtime_error("Renderer already running");
    l.quit=false;
    l.rows.clear();
    l.worker=std::thread(&Load::run,&l,kind,percent);
    return nullptr;
} FAIL

API const char* stop58(double* data,int* n) try {
    auto& l=*load58;
    l.join();
    *n=int(l.rows.size());
    if(*n) memcpy(data,l.rows.data(),*n*3*sizeof(double));
    if(!l.failure.empty()) throw std::runtime_error(l.failure);
    return nullptr;
} FAIL

API void close58(){
    load58.reset();
    other.reset();
    game.reset();
    hybrid.Reset();
    blur.Reset();
    end57();
}

namespace {
Slot& request(int mode,int index){
    return mode==7?game->slot:(index?other->slot:fraction->slot);
}
void pack(Gpu& g,Slot& s,Texture src){
    if(s.active || s.owner!=-1) throw std::runtime_error("Occupied slot");
    auto buf=s.in.buffer.Get();
    g.list->SetComputeRootUnorderedAccessView(3,buf->GetGPUVirtualAddress());
    dispatch(g,Extract,effects.pack,src,Depth,320,360);
    g.barrier(buf,UAV,UAV);
}
void submit(Slot& s,int id,double* r){
    guard();
    s.completed=0;
    s.owner=id;
    r[4]=s.submit=now();
    s.req.start_async();
    s.active=true;
}
void compose58(Gpu& g,Slot& s,Texture src,bool tuned){
    auto buf=s.out.buffer.Get();
    g.barrier(buf,UAV,UAV);
    g.list->SetComputeRootUnorderedAccessView(4,buf->GetGPUVirtualAddress());
    dispatch(g,Linear,tuned?hybrid:effects.combine,src,Final);
}
}

// A-E finish here. F-H retain the specific color texture and request until retire58.
API const char* start58(int mode,int id,int scene,int pos,int index,double* r) try {
    auto& g=mainGpu();
    auto src=index?Second:Color;
    bool big=mode==0;
    r[0]=now();
    g.begin(scene,pos,big);
    auto w=big?1920:1280, h=big?1080:720;
    auto dest=big?Native:src;
    g.dispatch(Geometry,Color,Depth,w,h);
    g.dispatch(Occlusion,Depth,dest,w,h);
    g.dispatch(Label,Depth,dest,420,72);
    g.stamp(1);
    if(mode==2) g.dispatch(Linear,src,Final,Width,Height);
    if(mode==3) dispatch(g,Linear,effects.sharp,src,Final);
    if(mode==4) dispatch(g,Linear,effects.direct,src,Final,640,360);
    if(mode>=5) pack(g,request(mode,index),src);
    g.finish(r+1,2);
    r[3]=g.waitMs;
    if(mode>=5) submit(request(mode,index),id,r);
    else r[7]=now();
    return nullptr;
} FAIL

API const char* retire58(int mode,int id,int index,double* r) try {
    auto& g=mainGpu();
    auto& s=request(mode,index);
    if(!s.active || s.owner!=id) throw std::runtime_error("Wrong frame");
    s.drain();
    r[5]=s.completed.load();
    g.begin(0,id);
    compose58(g,s,index?Second:Color,mode==7);
    g.finish(r+6,1);
    r[7]=now();
    r[3]+=g.waitMs;
    s.owner=-1;
    return nullptr;
} FAIL
API const char* snap58(int mode,void* data) try {
    if(mode==1) mainGpu().snapshot(Color,1280,720,data);
    else mainGpu().snapshot(mode==0?Native:Final,Width,Height,data);
    return nullptr;
} FAIL

#include "external.hpp"
