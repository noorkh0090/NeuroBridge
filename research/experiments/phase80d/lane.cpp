// Keep OpenVINO and private runtime types out of the host's precompiled headers.
#include "interop_common.hpp"
#include "early.hpp"
#include "model.hpp"
#include <atomic>
#include <thread>
#include <fstream>

namespace early {
namespace {
constexpr size_t bytes=4*90*160*2;
UINT64 tick(){ LARGE_INTEGER t; QueryPerformanceCounter(&t); return t.QuadPart; }
void require(bool ok,const char* what) {
    if(!ok) throw std::runtime_error(what);
}
[[noreturn]] void abortRun(const std::exception& e){
    std::cerr<<"early80: "<<e.what()<<std::endl;
    // The private benchmark process is the fault boundary. Never unwind
    // device storage while its terminal state is unknown.
    TerminateProcess(GetCurrentProcess(),121);
    std::terminate();
}
struct Slot {
    D3DResource input,output;
    WindowsHandle wake;
    std::atomic<Record*> job{nullptr};
    std::atomic<UINT64> done{0};
    std::atomic<bool> stop{false};
    std::atomic<UINT64> expired{0},callback{0};
    ov::RemoteTensor in,out;
    ov::InferRequest request;
    std::thread worker;
    UINT64 last=0;
};
struct Lane {
    UINT arm=0;
    ComPtr<ID3D12Fence> fence;
    ComPtr<ID3D12CommandQueue> queue;
    std::unique_ptr<Network> network;
    Slot slots[2];

    void loop(Slot& s) try {
        for(;;){
            require(WaitForSingleObject(s.wake.value,INFINITE)==WAIT_OBJECT_0,"Worker wait");
            auto r=s.job.load(std::memory_order_acquire);
            if(r && r->id!=s.done.load()){
                r->wake=tick();
                auto value=fence->GetCompletedValue();
                require(value>=r->id && value!=UINT64_MAX,"Invalid producer fence");
                if(network && s.expired.load()<r->id){
                    s.callback.store(0);
                    r->submit=tick();
                    s.request.start_async();
                    r->returned=tick();
                    // Only this slot's worker waits. Publish after callback AND terminal wait.
                    require(s.request.wait_for(std::chrono::seconds(3)),"NPU watchdog");
                    r->callback=s.callback.load();
                    require(r->callback && r->callback!=UINT64_MAX,"NPU callback");
                }
                r->terminal=tick();
                s.done.store(r->id,std::memory_order_release);
            }
            // The host can publish one last job between done.store and this test.
            if(s.stop.load() && s.job.load()==r) return;
        }
    } catch(const std::exception& e){ abortRun(e); }
    void init(ID3D12Device* d,ID3D12CommandQueue* q,UINT a){
        arm=a;
        queue=q;
        require(a<=Half,"Invalid arm");
        if(usesNpu(a)) network=std::make_unique<Network>();
        bool threaded=a==Signal || usesNpu(a);
        if(threaded) require_success(d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)),"Producer fence");
        if(needsPack(a)) for(auto& s:slots){
            s.input.device=d;
            if(a==GpuMap){
                auto desc=placed_desc(bytes/4);
                desc.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
                D3D12_HEAP_PROPERTIES heap={D3D12_HEAP_TYPE_DEFAULT};
                require_success(d->CreateCommittedResource(&heap,D3D12_HEAP_FLAG_NONE,&desc,
                    D3D12_RESOURCE_STATE_UNORDERED_ACCESS,nullptr,IID_PPV_ARGS(&s.input.buffer)),"GPU map");
            }else allocate_heap(s.input,bytes);
            if(network){
                s.output.device=d;
                allocate_heap(s.output,bytes/4);
                s.in=network->bind(s.input,true);
                s.out=network->bind(s.output,false);
                s.request=network->net.model.create_infer_request();
                s.request.set_input_tensor(s.in);
                s.request.set_output_tensor(s.out);
                s.request.set_callback([&s](std::exception_ptr e){s.callback.store(e?UINT64_MAX:tick());});
            }
            if(threaded){
                s.wake.value=CreateEvent(nullptr,FALSE,FALSE,nullptr);
                require(s.wake.value!=nullptr,"Worker event");
                s.worker=std::thread(&Lane::loop,this,std::ref(s));
            }
        }
    }
};
Lane* lane=nullptr;
}
void init80(ID3D12Device* d,ID3D12CommandQueue* q,UINT arm) try {
    require(!lane,"Double init");
    lane=new Lane;
    lane->init(d,q,arm);
} catch(const std::exception& e){ abortRun(e); }

ID3D12Resource* reserve80(Record* r,UINT64 retired) try {
    require(retired<r->id,"Invalid graphics retirement");
    r->retired=retired;
    for(UINT i=0;i<2;i++){
        auto& s=lane->slots[(i+r->id)%2];
        if(s.last>retired || s.done.load(std::memory_order_acquire)!=s.last) continue;
        s.last=r->id;
        r->slot=1+(i+r->id)%2;
        return s.input.buffer.Get();
    }
    return nullptr;
} catch(const std::exception& e){ abortRun(e); }

void submit80(Record* r) try {
    auto& s=lane->slots[r->slot-1];
    require(s.last==r->id,"Signal identity");
    if(lane->arm==Pack || lane->arm==GpuMap){
        s.done.store(r->id);
        return;
    }
    s.job.store(r,std::memory_order_release);
    require_success(lane->queue->Signal(lane->fence.Get(),r->id),"Signal");
    require_success(lane->fence->SetEventOnCompletion(r->id,s.wake.value),"Arm worker");
    r->published=tick();
} catch(const std::exception& e){ abortRun(e); }

ID3D12Resource* take80(Record* r,UINT64 generation) try {
    ID3D12Resource* selected=nullptr;
    if(r->slot && lane->arm>=Signal){
        auto& s=lane->slots[r->slot-1];
        require(s.last==r->id,"Selection identity");
        if(s.done.load(std::memory_order_acquire)==r->id && r->generation==generation &&
           (!lane->network || r->callback)){
            r->hit=r->id;
            if(lane->arm==Hybrid) selected=s.output.buffer.Get();
            if(lane->arm==GpuMap) selected=s.input.buffer.Get();
        }else s.expired.store(r->id);
    }
    r->decision=tick();
    if(selected) r->consumed=r->id;
    return selected;
} catch(const std::exception& e){ abortRun(e); }

// Host already idled its own queue. No admission or selection after this point.
void close80(const char* folder) try {
    for(auto& s:lane->slots) if(s.worker.joinable()){
        s.stop.store(true);
        require(SetEvent(s.wake.value)!=0,"Drain wake");
        s.worker.join();
        require(s.done.load()==s.last,"Incomplete retirement");
    }
    if(lane->network){
        auto& net=*lane->network;
        std::ofstream meta(std::string(folder)+"device.txt");
        meta<<net.name<<"\n"<<net.net.devices.at(0)<<"\n"<<net.net.compilation_ms<<"\n";
        meta.close();
        require(meta.good(),"NPU metadata");
    }
    delete lane;
    lane=nullptr;
} catch(const std::exception& e){ abortRun(e); }
}
