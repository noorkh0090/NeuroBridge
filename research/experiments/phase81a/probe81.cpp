// Synthetic controls and optional Phase 81B trained replay. GPU produces and consumes shared tensors.
// Synchronous drains are for measuring dependencies outside the renderer.
#include "interop_common.hpp"
#include <atomic>
#include <fstream>
#include <psapi.h>

namespace {
using Half = ov::float16;
struct Edge {
    D3DResource mem;
    ov::RemoteTensor gpu,npu;
    Edge(ID3D12Device* device, ov::RemoteContext& g, npu_api::level_zero::ZeroContext& n,
         const ov::Shape& shape, bool input) {
        mem.device=device;
        const size_t bytes=2*ov::shape_size(shape);
        allocate_heap(mem,bytes);
        gpu=g.create_tensor(fp16,shape,{{gpu_api::shared_mem_type.name(),gpu_api::SharedMemType::BUFFER_FROM_HANDLE},
                                        {gpu_api::os_handle.name(),mem.handle.value}});
        npu=n.create_tensor(fp16,shape,mem.handle.value,npu_api::MemType::SHARED_BUF,
                            input?npu_api::TensorType::INPUT:npu_api::TensorType::OUTPUT);
        for(auto t:{&gpu,&npu})
            if(t->get_shape()!=shape || t->get_element_type()!=fp16 || t->get_byte_size()!=bytes ||
               t->get_strides()!=ov::Strides{bytes,shape[2]*shape[3]*2,shape[3]*2,2})
                throw std::runtime_error("Remote FP16 NCHW contract mismatch");
    }
};

std::shared_ptr<ov::Model> graph(const ov::Shape& shape,bool detail) {
    using namespace ov::opset13;
    auto input=std::make_shared<Parameter>(fp16,shape);
    auto conv=[](ov::Output<ov::Node> x,size_t c,size_t in,size_t k){
        ov::Shape s{c,in,k,k};
        std::vector<Half> w(ov::shape_size(s));
        // Positive deterministic filters, distinct coefficients. Constant interior remains constant.
        for(size_t i=0;i<w.size();++i)
            w[i]=Half((i%2?1.5f:0.5f)/float(in*k*k));
        auto kernel=std::make_shared<Constant>(fp16,s,w.data());
        ov::CoordinateDiff pad{ptrdiff_t(k/2),ptrdiff_t(k/2)};
        return std::make_shared<Convolution>(x,kernel,ov::Strides{1,1},pad,pad,ov::Strides{1,1});
    };
    auto stem=std::make_shared<Relu>(conv(input,16,8,1));
    if(detail)
        return std::make_shared<ov::Model>(ov::OutputVector{conv(stem,9,16,1)},ov::ParameterVector{input});
    auto mix=std::make_shared<Relu>(conv(stem,16,16,3));
    return std::make_shared<ov::Model>(ov::OutputVector{conv(mix,1,16,1)},ov::ParameterVector{input});
}

void terminal(ov::InferRequest& r) {
    if(!r.wait_for(std::chrono::milliseconds(3000))){
        r.wait(); // parent watchdog owns the process if a plugin cannot drain
        throw std::runtime_error("Deadline exceeded");
    }
}
double duration(Clock::time_point start){
    return std::chrono::duration<double,std::milli>(Clock::now()-start).count();
}
void screen(size_t w,bool detail,bool trained) {
    ov::Core core;
    auto gpu=core.get_default_context("GPU");
    npu_api::level_zero::ZeroContext npu{core};
    D3DResource adapter;
    create_matching_device(core,gpu,adapter);
    const ov::Shape in{1,8,w*9/16,w},out{1,trained?3u:detail?9u:1u,w*9/16,w};
    auto model=trained?core.read_model("trained.xml"):graph(in,detail);
    if(model->input().get_shape()!=in || model->output().get_shape()!=out)
        throw std::runtime_error("Wrong graph shape");
    std::ifstream inputs;
    std::ofstream outputs[3];
    if(trained) {
        inputs.open("input.fp16",std::ios::binary);
        outputs[0].open("gpu.fp16",std::ios::binary);
        outputs[1].open("npu.fp16",std::ios::binary);
        outputs[2].open("mixed.fp16",std::ios::binary);
        if(!inputs || !outputs[0] || !outputs[1] || !outputs[2]) throw std::runtime_error("Replay files");
    }
    auto neural=compile(core,model,npu,"NPU");
    auto spatial=compile(core,model,gpu,"GPU");
    auto write=compile(core,add_one(in),gpu,"GPU");
    auto read=compile(core,add_one(out),gpu,"GPU");
    auto bind=Clock::now();
    Edge source(adapter.device.Get(),gpu,npu,in,true), result(adapter.device.Get(),gpu,npu,out,false);
    ov::Tensor pattern(fp16,in), check(fp16,out);
    auto gpuOut=gpu.create_tensor(fp16,out);
    using Stamp=Clock::time_point;
    std::atomic<Stamp> nDone{},gDone{};
    auto producer=write.model.create_infer_request(), consumer=read.model.create_infer_request();
    auto n=neural.model.create_infer_request(),g=spatial.model.create_infer_request();
    producer.set_input_tensor(pattern);
    producer.set_output_tensor(source.gpu);
    n.set_input_tensor(source.npu);
    n.set_output_tensor(result.npu);
    g.set_input_tensor(source.gpu);
    g.set_output_tensor(gpuOut);
    n.set_callback([&](std::exception_ptr error){nDone.store(error?Stamp{}:Clock::now());});
    g.set_callback([&](std::exception_ptr error){gDone.store(error?Stamp{}:Clock::now());});
    consumer.set_output_tensor(check);
    auto bindMs=duration(bind);
    std::cout<<core.get_property("NPU",ov::device::full_name)<<"\n"
             <<core.get_property("GPU",ov::device::full_name)<<"\n"
             <<neural.devices.at(0)<<" "<<spatial.devices.at(0)<<" "<<neural.compilation_ms
             <<" "<<spatial.compilation_ms<<" "<<bindMs<<" "
             <<source.mem.heap->GetDesc().SizeInBytes+result.mem.heap->GetDesc().SizeInBytes<<"\n";
    // Round-robin, then reverse order. Overlap only immutable input reads.
    for(int i=0;i<68;++i){
      if(trained){
        const auto bytes=pattern.get_byte_size();
        inputs.seekg(std::streamoff(std::max(0,i-4))*bytes);
        if(!inputs.read(reinterpret_cast<char*>(pattern.data<Half>()),bytes))
            throw std::runtime_error("Truncated replay");
      }
      for(int j=0;j<3;++j){
        int arm=i%2?2-j:j; // 0 GPU, 1 NPU, 2 independent GPU and NPU
        consumer.set_input_tensor(arm?result.gpu:gpuOut);
        float v=float((i*3+j)%13)*0.0625f;
        double prep=trained?0:time_ms([&]{std::fill_n(pattern.data<Half>(),pattern.get_size(),Half(v));});
        auto start=Clock::now();
        double produce=time_ms([&]{producer.start_async(); terminal(producer);});
        double submit=0,npuMs=0,gpuMs=0;
        auto begin=Clock::now(),gpuStart=begin;
        try {
            if(arm) submit=time_ms([&]{n.start_async();});
            gpuStart=Clock::now();
            if(arm!=1) g.start_async();
            if(arm){terminal(n); npuMs=duration(begin);}
            if(arm!=1){terminal(g); gpuMs=duration(gpuStart);}
        } catch(const std::exception& e){
            // A sibling request could still own the shared input. Never unwind its heap.
            std::cerr<<e.what()<<std::endl;
            TerminateProcess(GetCurrentProcess(),121);
            std::terminate();
        }
        double consume=time_ms([&]{consumer.start_async(); terminal(consumer);});
        double end=duration(start);
        double nc=arm?std::chrono::duration<double,std::milli>(nDone.load()-begin).count():0;
        double gc=arm!=1?std::chrono::duration<double,std::milli>(gDone.load()-gpuStart).count():0;
        if((arm && nc<=0) || (arm!=1 && gc<=0)) throw std::runtime_error("Missing callback");
        auto data=check.data<Half>();
        double err=0;
        for(size_t p=0;p<check.get_size();++p){
            size_t x=p%w,y=p/w;
            float scale=detail?1.f:(x==0 || x+1==w ? 2.f/3 : 1.f)*(y==0 || y+1==out[2] ? 2.f/3 : 1.f);
            float actual=float(data[p]);
            if(!std::isfinite(actual)) throw std::runtime_error("Nonfinite result");
            if(!trained) err=std::max(err,double(std::abs(actual-(1+(1+v)*scale))));
        }
        // The external reducer checks every trained scalar after removing the GPU +1.
        if(trained && i>=4 &&
           !outputs[arm].write(reinterpret_cast<char*>(data),check.get_byte_size()))
            throw std::runtime_error("Writing replay results");
        if(err>.012) throw std::runtime_error("Changing shared tensor mismatch");
        PROCESS_MEMORY_COUNTERS mem{};
        if(!GetProcessMemoryInfo(GetCurrentProcess(),&mem,sizeof(mem))) throw std::runtime_error("Working set");
        std::cout<<i<<" "<<arm<<" "<<prep<<" "<<produce<<" "<<submit<<" "<<npuMs
                 <<" "<<gpuMs<<" "<<consume<<" "<<end<<" "<<err<<" "<<mem.WorkingSetSize
                 <<" "<<nc<<" "<<gc<<"\n";
      }
    }
}
}
int main(int argc,char** argv) try{
    if(argc!=2) return 2;
    bool detail=std::string(argv[1])=="detail";
    bool trained=std::string(argv[1])=="trained";
    int w=(detail||trained)?640:std::stoi(argv[1]);
    if(w!=160 && w!=320 && w!=640) return 2;
    screen(w,detail,trained);
    return 0;
}catch(const std::exception& e){
    std::cerr<<e.what()<<std::endl;
    return 1;
}
