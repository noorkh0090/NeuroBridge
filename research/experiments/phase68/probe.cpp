// Private research DLL. Reuse Phase 56's timestamp queue, allocator and heap helpers.
#include "../phase56/pipeline.cpp"
#include <fstream>

namespace {
constexpr UINT W=480,H=270,bytes68=W*H*2;
const ov::Shape dims{1,1,H,W};

std::shared_ptr<ov::Model> filter68(){
    using namespace ov::opset13;
    auto x=std::make_shared<Parameter>(fp16,dims);
    std::vector<float> taps(8*9,0.f);
    for(int i=0;i<8;i++) taps[9*i+i+(i>=4)]=1.f;
    auto bank=Constant::create(fp16,{8,1,3,3},taps);
    ov::Strides step{1,1};
    ov::CoordinateDiff pad{1,1},zero{0,0};
    auto first=std::make_shared<Convolution>(x,bank,step,pad,pad,step);
    auto avg=Constant::create(fp16,{1,8,1,1},std::vector<float>(8,.125f));
    auto y=std::make_shared<Convolution>(std::make_shared<Relu>(first),avg,step,zero,zero,step);
    return std::make_shared<ov::Model>(ov::OutputVector{y},ov::ParameterVector{x},"neighbor_average");
}

void compileShaders(){
    const char* kernels[]={"features","pack68","compose68"};
    for(int i=0;i<3;i++){
        ComPtr<ID3DBlob> err;
        auto hr=D3DCompileFromFile(L"probe.hlsl",nullptr,nullptr,kernels[i],"cs_5_1",
            D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code[i],&err);
        if(FAILED(hr) && err) throw std::runtime_error((char*)err->GetBufferPointer());
        HR(hr);
    }
    for(int i=3;i<KernelCount;i++) code[i]=code[0];
}

struct Probe {
    ov::Core core;
    npu_api::level_zero::ZeroContext npu{core};
    Compiled model;
    Gpu gpu;
    D3DResource input,output;
    ov::Tensor x{fp16,dims},y{fp16,dims},remoteX,remoteY;
    std::ofstream log{"probe68.txt",std::ios::app};
    ov::InferRequest* active=nullptr;
    double submitted=0;
    int pending=-1;
    std::atomic<double> callback{0};
    WindowsHandle delivered;
    ov::InferRequest local,shared;
    unsigned serial=0;
    Probe(ID3D12Device* d,ID3D12CommandQueue* q){
        compileShaders();
        gpu.init(d);
        gpu.queue=q;
        HR(q->GetTimestampFrequency(&gpu.freq));
        model=compile(core,filter68(),npu,"NPU");
        input.device=output.device=d;
        allocate_heap(input,bytes68);
        allocate_heap(output,bytes68);
        remoteX=npu.create_tensor(fp16,dims,input.handle.value,npu_api::MemType::SHARED_BUF,npu_api::TensorType::INPUT);
        remoteY=npu.create_tensor(fp16,dims,output.handle.value,npu_api::MemType::SHARED_BUF,npu_api::TensorType::OUTPUT);
        for(auto t:{remoteX,remoteY})
            if(t.get_shape()!=dims || t.get_strides()!=ov::Strides{bytes68,bytes68,W*2,2} || t.get_byte_size()!=bytes68)
                throw std::runtime_error("Unexpected remote layout");
        local=model.model.create_infer_request();
        shared=model.model.create_infer_request();
        local.set_input_tensor(x); local.set_output_tensor(y);
        shared.set_input_tensor(remoteX); shared.set_output_tensor(remoteY);
        std::fill_n(x.data<ov::float16>(),W*H,ov::float16(.25f));
        delivered.value=CreateEvent(nullptr,FALSE,FALSE,nullptr);
        if(!delivered.value) throw std::runtime_error("Callback event");
        for(auto* req:{&local,&shared})
            req->set_callback([this](std::exception_ptr e){
                callback.store(e?-1.:now());
                SetEvent(delivered.value);
            });
        log<<model.devices.at(0)<<" "<<model.compilation_ms<<std::endl;
    }
    void start(ov::InferRequest& r,int id){
        if(active) throw std::logic_error("Concurrent slot reuse");
        pending=id;
        callback.store(0);
        submitted=now();
        r.start_async();
        active=&r;
    }
    double drain(ov::InferRequest& r,int id){
        if(active!=&r || id!=pending) throw std::logic_error("Unmatched request");
        if(!r.wait_for(std::chrono::seconds(3))){
            throw std::runtime_error("NPU timeout");
        }
        if(WaitForSingleObject(delivered.value,3000)!=WAIT_OBJECT_0)
            throw std::runtime_error("NPU callback timeout");
        active=nullptr;
        if(callback.load()<submitted) throw std::runtime_error("Invalid completion");
        return callback.load()-submitted;
    }
    void dispatch(int k,int w,int h){
        auto base=gpu.heap->GetGPUDescriptorHandleForHeapStart().ptr;
        gpu.list->SetComputeRootDescriptorTable(1,{base});
        gpu.list->SetComputeRootDescriptorTable(2,{base+(2*Final+1)*gpu.stride});
        gpu.list->SetPipelineState(gpu.pso[k].Get());
        gpu.list->Dispatch((w+15)/16,(h+15)/16,1);
    }
    void validate(unsigned tag){
        void* data;
        HR(gpu.pixels->Map(0,nullptr,&data));
        auto a=static_cast<const ov::float16*>(data);
        auto b=a+W*H;
        bool valid=float(a[0])==float(tag%127+1)/128.f;
        for(int j=1;j<int(H)-1 && valid;j++) for(int i=1;i<int(W)-1;i++){
            int p=j*W+i;
            float total=0;
            for(int dy=-1;dy<=1;dy++) for(int dx=-1;dx<=1;dx++)
                if(dx||dy) total+=float(a[p+dy*int(W)+dx]);
            if(!(std::abs(total*.125f-float(b[p]))<=.001f)){valid=false;break;}
        }
        gpu.pixels->Unmap(0,nullptr);
        if(!valid) throw std::runtime_error("Depth signal or convolution mismatch");
    }
    void tick(ID3D12Resource* depth,int mode,int id){
        if(mode==7){
            x.data<ov::float16>()[0]=ov::float16(float(++serial%127+1)/128.f);
            start(local,id);
            return;
        }
        if(mode==-1){
            double begin=now(),lat=drain(local,id);
            log<<id<<" 7 "<<lat<<" "<<now()-begin<<"\n";
            return;
        }
        auto desc=depth->GetDesc();
        if(desc.Width!=1920 || desc.Height!=1080 || desc.Format!=DXGI_FORMAT_R32_TYPELESS ||
           desc.SampleDesc.Count!=1) throw std::runtime_error("Expected 1080p typeless depth");
        bool staged=mode==10;
        auto in=staged?gpu.localOut.Get():input.buffer.Get();
        auto out=staged?gpu.localIn.Get():output.buffer.Get();
        double begin=now(),pre[3],post[2];
        D3D12_SHADER_RESOURCE_VIEW_DESC srv{};
        srv.Format=DXGI_FORMAT_R32_FLOAT;
        srv.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2D;
        srv.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
        srv.Texture2D.MipLevels=1;
        gpu.d->CreateShaderResourceView(depth,&srv,gpu.heap->GetCPUDescriptorHandleForHeapStart());
        gpu.begin(++serial,0);
        gpu.list->SetComputeRootUnorderedAccessView(3,gpu.localIn->GetGPUVirtualAddress());
        gpu.list->SetComputeRootUnorderedAccessView(4,in->GetGPUVirtualAddress());
        dispatch(0,W/4,H);
        gpu.barrier(gpu.localIn.Get(),UAV,UAV);
        gpu.stamp(1);
        dispatch(1,W/2,H);
        gpu.barrier(in,UAV,UAV);
        gpu.stamp(2);
        if(staged){
            gpu.barrier(in,UAV,Src);
            gpu.list->CopyBufferRegion(gpu.readback.Get(),0,in,0,bytes68);
            gpu.barrier(in,Src,UAV);
        }
        gpu.finish(pre,3);
        double wait1=gpu.waitMs,ready=now();
        if(mode==8){
            log<<id<<" 8 "<<pre[0]<<" "<<pre[1]<<" "<<wait1<<" "<<ready-begin<<"\n";
            return;
        }
        void* ptr;
        if(staged){
            HR(gpu.readback->Map(0,nullptr,&ptr));
            memcpy(x.data(),ptr,bytes68);
            gpu.readback->Unmap(0,nullptr);
        }
        auto& req=staged?local:shared;
        start(req,id);
        double submit=now()-submitted;
        double latency=drain(req,id);
        gpu.begin(0,0);
        if(staged){
            HR(gpu.upload->Map(0,nullptr,&ptr));
            memcpy(ptr,y.data(),bytes68);
            gpu.upload->Unmap(0,nullptr);
            gpu.barrier(out,UAV,Dst);
            gpu.list->CopyBufferRegion(out,0,gpu.upload.Get(),0,bytes68);
            gpu.barrier(out,Dst,UAV);
        }
        gpu.barrier(out,UAV,UAV);
        gpu.stamp(1);
        gpu.list->SetComputeRootUnorderedAccessView(4,out->GetGPUVirtualAddress());
        dispatch(2,Width,Height);
        gpu.barrier(gpu.tex[Final].Get(),UAV,UAV);
        if(id>=60000){
            for(auto r:{in,out}){
                gpu.barrier(r,UAV,Src);
                gpu.list->CopyBufferRegion(gpu.pixels.Get(),r==in?0:bytes68,r,0,bytes68);
                gpu.barrier(r,Src,UAV);
            }
        }
        double queued=now();
        gpu.finish(post,2);
        double span=now()-begin;
        if(id>=60000) validate(serial);
        log<<id<<" "<<mode<<" "<<pre[0]<<" "<<pre[1]<<" "<<pre[2]<<" "<<wait1<<" "
           <<submitted-ready<<" "<<submit<<" "<<latency<<" "<<queued-callback.load()<<" "
           <<post[0]<<" "<<post[1]<<" "<<gpu.waitMs<<" "<<span<<"\n";
    }
};
// Only the renderer calls tick68. Never run plugin destruction under loader lock.
enum class Lifecycle { initialized, running, stopping, stopped };
Lifecycle state=Lifecycle::initialized;
Probe* probe=nullptr;
}

API int tick68(ID3D12Device* d,ID3D12CommandQueue* q,ID3D12Resource* depth,int mode,int id) try {
    if(state==Lifecycle::stopped || state==Lifecycle::stopping) return 0;
    if(mode==-2){
        state=Lifecycle::stopping;
        if(probe){
            if(probe->active) probe->drain(*probe->active,probe->pending);
            probe->log.flush();
            delete probe;
            probe=nullptr;
        }
        state=Lifecycle::stopped;
        std::ofstream("closed68.txt")<<"stopped\n";
        return 0;
    }
    if(state==Lifecycle::initialized){
        probe=new Probe(d,q);
        state=Lifecycle::running;
    }
    probe->tick(depth,mode,id);
    if(id>=0 && id%100==0) probe->log.flush();
    return 0;
} catch(const std::exception& e){
    state=Lifecycle::stopping;
    std::ofstream("failure68.txt")<<e.what();
    return 1;
}

API const char* offline68() try {
    compileShaders();
    if(filter68()->output().get_shape()!=dims) throw std::runtime_error("Shape");
    return nullptr;
} FAIL
