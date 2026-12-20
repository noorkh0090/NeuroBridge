// Offscreen only. Shared allocations and requests are private to a lane.
#include "interop_common.hpp"
#include <atomic>
#include <future>
#include <thread>

// Phase 54 renderer uses this adapter. Bind the same DXGI LUID as OpenVINO.
extern Microsoft::WRL::ComPtr<IDXGIAdapter1> adapter;

namespace {
using Half = ov::float16;
std::atomic<bool> stopping{false};
void check() {
    if (stopping.load()) throw std::runtime_error("Admission stopped");
}
thread_local std::string error;
#define API extern "C" __declspec(dllexport)
#define FAILED_CALL catch (const std::exception& e) { error=e.what(); return error.c_str(); }
double ms(Clock::time_point a, Clock::time_point b) {
    return std::chrono::duration<double,std::milli>(b-a).count();
}

struct Devices {
    ov::Core core;
    ov::RemoteContext gpu = core.get_default_context("GPU");
    npu_api::level_zero::ZeroContext npu{core};
    D3DResource match;
    Devices() { create_matching_device(core,gpu,match); }
};

struct Work {
    ov::Shape shape;
    Compiled gpu, npu;
    size_t elements;
    std::array<std::vector<Half>,4> reference;
    Work(Devices& d, int rows, int cols): shape{1,1,size_t(rows),size_t(cols)}, elements(size_t(rows)*cols) {
        auto model=add_one(shape);
        check();
        gpu=compile(d.core,model,d.gpu,"GPU");
        check();
        npu=compile(d.core,model,d.npu,"NPU");
        // Shifting into a repeating integer waveform gives a distinct frame at each offset.
        for (int k=0;k<4;k++) {
            auto& values=reference[k];
            values.resize(elements+1024);
            for(size_t i=0;i<values.size();i++)
                values[i]=Half(float(int((i*37+i/251)%997)-498+k));
        }
    }
};

struct Edge {
    D3DResource memory;
    ov::RemoteTensor from,to;
    ov::Tensor host;
    bool shared;
    Edge(Devices& d, const Work& w, bool forward, bool share): shared(share) {
        const auto role=forward?npu_api::TensorType::INPUT:npu_api::TensorType::OUTPUT;
        auto& g=forward?from:to;
        auto& n=forward?to:from;
        const size_t bytes=w.elements*2;
        if (shared) {
            memory.device=d.match.device;
            allocate_heap(memory,bytes);
            g=d.gpu.create_tensor(fp16,w.shape,{{gpu_api::shared_mem_type.name(),
                gpu_api::SharedMemType::BUFFER_FROM_HANDLE},{gpu_api::os_handle.name(),memory.handle.value}});
            n=d.npu.create_tensor(fp16,w.shape,memory.handle.value,npu_api::MemType::SHARED_BUF,role);
        } else {
            g=d.gpu.create_tensor(fp16,w.shape);
            n=d.npu.create_l0_host_tensor(fp16,w.shape,role);
            host=ov::Tensor(fp16,w.shape);
        }
        for(auto* t:{&g,&n}) {
            if(t->get_shape()!=w.shape || t->get_element_type()!=fp16 || t->get_byte_size()!=bytes ||
               t->get_strides()!=ov::Strides{bytes,bytes,w.shape.back()*2,2})
                throw std::runtime_error("Unexpected remote FP16 layout");
        }
    }
    void transfer() {
        if(!shared) {
            from.copy_to(host);
            to.copy_from(host);
        }
    }
};

// Each worker has one chain. The only cross-worker state is cancellation.
struct Slot {
    Work& work;
    std::string path;
    ov::Tensor input, output;
    std::vector<std::unique_ptr<Edge>> links;
    std::vector<ov::InferRequest> requests;
    Slot(Devices& d, Work& w, std::string route, bool shared):
        work(w), path(route), input(fp16,w.shape), output(fp16,w.shape) {
        for(size_t i=1;i<path.size();i++)
            links.push_back(std::make_unique<Edge>(d,w,path[i-1]=='G',shared));
        for(size_t i=0;i<path.size();i++) {
            auto& model=path[i]=='G'?w.gpu.model:w.npu.model;
            requests.push_back(model.create_infer_request());
            auto& req=requests.back();
            if(i) req.set_input_tensor(links[i-1]->to);
            else req.set_input_tensor(input);
            if(i<links.size()) req.set_output_tensor(links[i]->from);
            else req.set_output_tensor(output);
        }
    }

    bool matches(int offset) {
        return !memcmp(output.data(),work.reference[path.size()].data()+offset,work.elements*2);
    }

    void run(int frame, Clock::time_point released, double* t, bool negative) {
        check();
        const int offset=(frame*17)%1024;
        auto admitted=Clock::now();
        std::memcpy(input.data(),work.reference[0].data()+offset,work.elements*2);
        auto start=Clock::now(), finished=start;
        t[0]=ms(released,admitted);
        t[1]=ms(admitted,start);
        for(size_t i=0;i<requests.size();i++) {
            check();
            auto& req=requests[i];
            auto begin=Clock::now();
            if(i) t[7+i]=ms(finished,begin);
            req.start_async();
            auto submitted=Clock::now();
            if(!req.wait_for(std::chrono::milliseconds(3000))) {
                stopping=true;
                req.wait(); // NPU cancellation is not assumed. Keep all owners alive.
                throw std::runtime_error("Request exceeded 3000 ms and was drained");
            }
            finished=Clock::now();
            t[2+i]=ms(begin,finished);
            t[5+i]=ms(submitted,finished);
            if(i<links.size()) links[i]->transfer();
        }
        t[10]=ms(start,finished);
        t[11]=ms(released,finished);
        if(!matches(offset)) {
            auto actual=output.data<Half>();
            auto expected=work.reference[path.size()].data()+offset;
            size_t i=0;
            while(i<work.elements && !memcmp(actual+i,expected+i,sizeof(Half))) ++i;
            std::ostringstream out;
            out << "Mismatch frame " << frame << " element " << i;
            if(i<work.elements) out << " expected " << float(expected[i]) << " got " << float(actual[i]);
            throw std::runtime_error(out.str());
        }
        if(negative) {
            output.data<Half>()[work.elements-1]=Half(1024.f);
            if(matches(offset)) throw std::runtime_error("Corrupted last element went undetected");
        }
        t[12]=ms(finished,Clock::now());
    }
};
std::unique_ptr<Devices> devices;
std::unique_ptr<Work> work;
std::vector<std::unique_ptr<Slot>> slots;
std::string info;
}

API void cancel55() { stopping=true; }
API double clock55() { return ms(Clock::time_point{},Clock::now()); }
API void clear55() { slots.clear(); work.reset(); }
API void close55() { clear55(); devices.reset(); }

API const char* init55() try {
    devices=std::make_unique<Devices>();
    ComPtr<IDXGIFactory4> factory;
    require_success(CreateDXGIFactory1(IID_PPV_ARGS(&factory)), "CreateDXGIFactory1");
    require_success(factory->EnumAdapterByLuid(devices->match.device->GetAdapterLuid(),
                                              IID_PPV_ARGS(&adapter)), "renderer LUID");
    return nullptr;
} FAILED_CALL

API const char* prepare55(int rows, int cols, double* times) try {
    clear55();
    work=std::make_unique<Work>(*devices,rows,cols);
    times[0]=work->gpu.compilation_ms;
    times[1]=work->npu.compilation_ms;
    info=work->gpu.devices.front()+","+work->npu.devices.front();
    return nullptr;
} FAILED_CALL
API const char* devices55() { return info.c_str(); }

API const char* bind55(const char* route,int shared,int depth) try {
    slots.clear();
    for(int i=0;i<depth;i++) {
        check();
        slots.push_back(std::make_unique<Slot>(*devices,*work,route,shared!=0));
    }
    return nullptr;
} FAILED_CALL

// Release bounded lanes together. Each refills immediately after verification.
API const char* batch55(int frames,int base,double* times,double* elapsed) try {
    const int depth=int(slots.size());
    std::promise<Clock::time_point> go;
    auto start=go.get_future().share();
    std::vector<std::future<void>> jobs;
    try {
        for(int lane=0;lane<depth;lane++) {
            jobs.push_back(std::async(std::launch::async,[&,lane] {
                try {
                    auto released=start.get();
                    for(int i=lane;i<frames;i+=depth)
                        slots[lane]->run(base+i,released,times+13*i,base==0);
                } catch(...) { stopping=true; throw; }
            }));
        }
    } catch(...) {
        go.set_exception(std::current_exception());
        throw;
    }
    const auto released=Clock::now();
    elapsed[1]=ms(Clock::time_point{},released);
    go.set_value(released);
    std::exception_ptr failure;
    for(auto& job:jobs) {
        try { job.get(); }
        catch(const std::exception& e) {
            if(!failure || std::string(e.what())!="Admission stopped") failure=std::current_exception();
        }
    }
    if(failure) std::rethrow_exception(failure);
    *elapsed=ms(released,Clock::now());
    return nullptr;
} FAILED_CALL
