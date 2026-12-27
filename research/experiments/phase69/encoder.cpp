// Lab-only DLL. Phase 56 supplies the private descriptor heap, allocator and query helpers.
#include "../phase56/pipeline.cpp"
#include <fstream>

namespace {
constexpr int plane69=240*135, bytes69=4*plane69;
const ov::Shape shape69{1,2,135,240};

auto graph69(){
    auto x=std::make_shared<ov::op::v0::Parameter>(fp16,shape69);
    auto y=std::make_shared<ov::op::v1::MaxPool>(x,ov::Strides{1,1},ov::Shape{1,1},
                                                ov::Shape{1,1},ov::Shape{3,3});
    return std::make_shared<ov::Model>(ov::OutputVector{y},ov::ParameterVector{x});
}

void shaders69(){
    for(int k=0;k<2;k++){
        D3D_SHADER_MACRO defs[]={{"FUSED",k?"1":"0"},{nullptr,nullptr}};
        ComPtr<ID3DBlob> errors;
        auto hr=D3DCompileFromFile(L"encoder.hlsl",defs,nullptr,"encode","cs_5_1",
                                  D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code[k],&errors);
        if(FAILED(hr) && errors) throw std::runtime_error((char*)errors->GetBufferPointer());
        HR(hr);
    }
    for(int i=2;i<KernelCount;i++) code[i]=code[0];
}

// One writer per stage. Only the render thread may recycle a completed lane.
struct Lane69 {
    Gpu gpu;
    Resource depth;
    D3DResource input;
    ov::Tensor remote,host{fp16,shape69};
    ov::InferRequest request;
    WindowsHandle wake,done;
    std::thread worker;
    std::atomic<bool> quit{false},ready{false};
    std::atomic<bool> expired{false};
    bool dropLate=false,skipped=false;
    bool occupied=false,fused=false,diagnostic=false;
    int tag=-1,decision=0;
    unsigned long long sequence=0;
    double begin=0,queued=0,producer=0,copy=0,fence=0,submit=0,infer=0,completed=0,flush=0;
    unsigned counts[2]{};
    std::exception_ptr failure;

    void init(ID3D12Device* d,ID3D12CommandQueue* q,npu_api::level_zero::ZeroContext& ctx,Compiled& model){
        gpu.init(d);
        gpu.queue=q;
        HR(q->GetTimestampFrequency(&gpu.freq));
        input.device=d;
        allocate_heap(input,bytes69);
        remote=ctx.create_tensor(fp16,shape69,input.handle.value,npu_api::MemType::SHARED_BUF,npu_api::TensorType::INPUT);
        if(remote.get_shape()!=shape69 || remote.get_strides()!=ov::Strides{bytes69,2*plane69,480,2}
           || remote.get_byte_size()!=bytes69) throw std::runtime_error("Remote layout");
        request=model.model.create_infer_request();
        request.set_input_tensor(remote);
        request.set_output_tensor(host);
        wake.value=CreateEvent(nullptr,FALSE,FALSE,nullptr);
        done.value=CreateEvent(nullptr,TRUE,FALSE,nullptr);
        if(!wake.value || !done.value) throw std::runtime_error("Worker event");
    }
    void start(){
        worker=std::thread([this]{
            for(;;){
                if(WaitForSingleObject(wake.value,INFINITE)!=WAIT_OBJECT_0) std::terminate();
                if(quit.load()) return;
                try { finish(); }
                catch(...){ failure=std::current_exception(); }
                if(!SetEvent(done.value)) std::terminate();
                ready.store(true,std::memory_order_release);
            }
        });
    }
    ~Lane69(){
        if(worker.joinable()){ quit.store(true); SetEvent(wake.value); worker.join(); }
    }

    void enqueue(ID3D12Resource* z,int id,bool gpuOnly,const float* lens,unsigned long long seq){
        if(occupied) throw std::logic_error("Busy lane");
        begin=now();
        occupied=true;
        ready.store(false);
        expired.store(false);
        skipped=false;
        if(!ResetEvent(done.value)) throw std::runtime_error("Reset completion");
        tag=id; sequence=seq; diagnostic=id>=60000; fused=gpuOnly;
        submit=infer=0;
        auto desc=z->GetDesc();
        if(desc.Width!=1920 || desc.Height!=1080 || desc.Format!=DXGI_FORMAT_R32_TYPELESS ||
           desc.SampleDesc.Count!=1) throw std::runtime_error("Depth contract");
        if(depth.Get()!=z){
            depth=z;
            D3D12_SHADER_RESOURCE_VIEW_DESC view{};
            view.Format=DXGI_FORMAT_R32_FLOAT;
            view.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
            view.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2D;
            view.Texture2D.MipLevels=1;
            gpu.d->CreateShaderResourceView(z,&view,gpu.heap->GetCPUDescriptorHandleForHeapStart());
        }
        gpu.begin(0,0);
        auto list=gpu.list.Get();
        list->SetComputeRoot32BitConstants(0,3,lens,0);
        list->SetComputeRoot32BitConstant(0,diagnostic,3);
        auto base=gpu.heap->GetGPUDescriptorHandleForHeapStart().ptr;
        list->SetComputeRootDescriptorTable(1,{base});
        list->SetComputeRootDescriptorTable(2,{base+(2*Final+1)*gpu.stride});
        auto raw=fused?gpu.localIn.Get():input.buffer.Get();
        list->SetComputeRootUnorderedAccessView(3,raw->GetGPUVirtualAddress());
        list->SetComputeRootUnorderedAccessView(4,gpu.localOut->GetGPUVirtualAddress());
        list->SetPipelineState(gpu.pso[fused].Get());
        list->Dispatch(30,17,1);
        gpu.barrier(fused?gpu.localOut.Get():raw,UAV,UAV);
        gpu.stamp(1);
        auto read=[&](ID3D12Resource* r,int offset){
            gpu.barrier(r,UAV,Src);
            list->CopyBufferRegion(gpu.readback.Get(),offset,r,0,bytes69);
            gpu.barrier(r,Src,UAV);
        };
        if(fused) read(gpu.localOut.Get(),0);
        if(diagnostic) read(raw,bytes69);
        gpu.stamp(2);
        list->ResolveQueryData(gpu.queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0,3,gpu.times.Get(),0);
        HR(list->Close());
        ID3D12CommandList* commands[]={list};
        gpu.queue->ExecuteCommandLists(1,commands);
        HR(gpu.queue->Signal(gpu.fence.Get(),++gpu.serial));
        HR(gpu.fence->SetEventOnCompletion(gpu.serial,gpu.event.value));
        queued=now();
        if(!SetEvent(wake.value)) throw std::runtime_error("Wake failed");
    }

    void finish(){
        if(WaitForSingleObject(gpu.event.value,3000)!=WAIT_OBJECT_0) throw std::runtime_error("Producer timeout");
        HR(gpu.d->GetDeviceRemovedReason());
        fence=now()-queued;
        // The graphics fence still owns the input until here. Never cancel an active request.
        if(dropLate && expired.load(std::memory_order_acquire)){
            skipped=true;
            completed=now();
            return;
        }
        if(!fused){
            double t=now();
            request.start_async();
            submit=now()-t;
            if(!request.wait_for(std::chrono::seconds(3))) throw std::runtime_error("NPU timeout");
            infer=now()-t;
        }
        void* ptr=nullptr;
        HR(gpu.times->Map(0,nullptr,&ptr));
        auto ts=static_cast<UINT64*>(ptr);
        producer=(double(ts[1])-double(ts[0]))*1000/gpu.freq;
        copy=(double(ts[2])-double(ts[1]))*1000/gpu.freq;
        gpu.times->Unmap(0,nullptr);
        if(fused || diagnostic) HR(gpu.readback->Map(0,nullptr,&ptr));
        auto data=static_cast<ov::float16*>(ptr);
        auto out=fused?data:host.data<ov::float16>();
        bool valid=true;
        for(int c=0;c<2;c++){
            counts[c]=0;
            for(int i=0;i<plane69;i++){
                int p=c*plane69+i;
                float value=float(out[p]);
                valid &= value==0 || value==1;
                counts[c]+=value==1;
                if(diagnostic){
                    float expected=0;
                    for(int y=-1;y<=1;y++) for(int x=-1;x<=1;x++)
                        if(unsigned(i%240+x)<240 && unsigned(i/240+y)<135)
                            expected=std::max(expected,float(data[2*plane69+p+y*240+x]));
                    valid &= value==expected;
                }
            }
        }
        if(fused || diagnostic) gpu.readback->Unmap(0,nullptr);
        if(!valid) throw std::runtime_error("Invalid depth support map");
        // Conservative screening hypotheses, never bypass either effect.
        decision=(counts[0]*4<plane69?1:0)|(counts[1]*2<plane69?2:0);
        completed=now();
    }
};

struct Encoder69 {
    ov::Core core;
    npu_api::level_zero::ZeroContext context{core};
    Compiled model;
    Lane69 lanes[2];
    std::ofstream trace{"encoder69.txt",std::ios::app};
    Lane69* current=nullptr;
    unsigned long long sequence=0;
    int frame=-1;
    Encoder69(ID3D12Device* d,ID3D12CommandQueue* q){
        shaders69();
        model=compile(core,graph69(),context,"NPU");
        for(auto& lane:lanes) lane.init(d,q,context,model);
        for(auto& lane:lanes) lane.start();
        trace<<model.devices.at(0)<<" "<<model.compilation_ms<<std::endl;
    }
    void retire(Lane69& s){
        if(s.failure) std::rethrow_exception(s.failure);
        if(s.skipped)
            trace<<"x "<<s.tag<<" "<<s.sequence<<" "<<s.queued-s.begin<<" "<<s.fence<<"\n";
        else if(s.tag>=0)
            trace<<"r "<<s.tag<<" "<<s.sequence<<" "<<s.queued-s.begin<<" "<<s.producer<<" "
                 <<s.copy<<" "<<s.fence<<" "<<s.submit<<" "<<s.infer<<" "<<s.completed-s.begin<<" "<<s.flush
                 <<" "<<s.counts[0]<<" "<<s.counts[1]<<"\n";
        s.occupied=false;
    }
    bool reserve(int id){
        current=nullptr;
        frame=id;
        ++sequence;
        for(auto& lane:lanes){
            if(lane.occupied && lane.ready.load()) retire(lane);
            if(!lane.occupied && !current) current=&lane;
        }
        if(id>=0 && id%100==0) trace.flush();
        return current!=nullptr;
    }
    void produce(ID3D12Resource* z,int id,int op,const float* lens,double flush){
        if(!current || frame!=id) throw std::logic_error("No matching reservation");
        current->flush=flush;
        current->dropLate=op==4 && id>=0 && id<60000;
        current->enqueue(z,id,op==1,lens,sequence);
    }
    int poll(int id,int head){
        if(id!=frame || (current && (current->sequence!=sequence || current->tag!=id)))
            throw std::runtime_error("Frame mismatch");
        bool ok=current && current->ready.load(std::memory_order_acquire);
        if(current && current->dropLate && !ok && head==2)
            current->expired.store(true,std::memory_order_release);
        if(ok && current->failure) std::rethrow_exception(current->failure);
        int choice=ok?(current->decision&head):0;
        if(id>=0) trace<<"d "<<id<<" "<<sequence<<" "<<head<<" "<<(current!=nullptr)<<" "
                      <<ok<<" "<<choice<<" "<<(current?now()-current->begin:0)<<"\n";
        return choice;
    }
    void drain(){
        for(auto& lane:lanes) if(lane.occupied){
            if(WaitForSingleObject(lane.done.value,7000)!=WAIT_OBJECT_0)
                throw std::runtime_error("Drain timeout");
            retire(lane);
        }
        trace.flush();
    }
};
// Release explicitly on a normal drain. On timeout retain all owners until process exit.
Encoder69* encoder=nullptr;
bool terminal69=false;
}

API int tick69(ID3D12Device* d,ID3D12CommandQueue* q,ID3D12Resource* z,int id,int op,const float* lens,double flush) try {
    if(terminal69) return 0;
    if(op==-1){
        terminal69=true;
        if(encoder){encoder->drain();delete encoder;encoder=nullptr;}
        std::ofstream("closed68.txt")<<"stopped\n";
    } else if(op==3){
        if(!encoder) encoder=new Encoder69(d,q);
        return encoder->reserve(id);
    } else if(z && encoder){
        encoder->produce(z,id,op,lens,flush);
    } else {
        if(!encoder) throw std::runtime_error("No frame");
        return encoder->poll(id,op);
    }
    return 0;
} catch(const std::exception& e){
    terminal69=true;
    std::ofstream("failure68.txt")<<e.what();
    return -1;
}
