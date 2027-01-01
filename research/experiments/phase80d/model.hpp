#pragma once
#include "weights80.h"

namespace early {
namespace {
const ov::Shape features80{1,4,90,160}, result80{1,1,90,160};

std::shared_ptr<ov::Model> guidance(){
    using namespace ov::opset13;
    auto input=std::make_shared<Parameter>(fp16,features80);
    auto constant=[](ov::Shape shape,const float* coefficients){
        std::vector<ov::float16> v;
        for(size_t i=0;i<ov::shape_size(shape);++i) v.emplace_back(coefficients[i]);
        return std::make_shared<Constant>(fp16,shape,v.data());
    };
    auto conv=[&](ov::Output<ov::Node> in,ov::Shape shape,const float* w){
        return std::make_shared<Convolution>(in,constant(shape,w),ov::Strides{1,1},
                                             ov::CoordinateDiff{0,0},ov::CoordinateDiff{0,0},
                                             ov::Strides{1,1});
    };
    auto hidden=std::make_shared<Relu>(std::make_shared<Add>(
        conv(input,{12,4,1,1},stem80),constant({1,12,1,1},bias80)));
    return std::make_shared<ov::Model>(ov::OutputVector{conv(hidden,{1,12,1,1},head80)},
                                       ov::ParameterVector{input},"depth_gain");
}

struct Network {
    ov::Core core;
    npu_api::level_zero::ZeroContext context{core};
    Compiled net=compile(core,guidance(),context,"NPU");
    std::string name=core.get_property("NPU",ov::device::full_name);
    ov::RemoteTensor bind(D3DResource& mem,bool input){
        const auto& shape=input?features80:result80;
        auto t=context.create_tensor(fp16,shape,mem.handle.value,npu_api::MemType::SHARED_BUF,
            input?npu_api::TensorType::INPUT:npu_api::TensorType::OUTPUT);
        size_t size=ov::shape_size(shape)*2;
        if(t.get_shape()!=shape || t.get_element_type()!=fp16 ||
           t.get_byte_size()!=size || t.get_strides()!=ov::Strides{size,28800,320,2})
            throw std::runtime_error("Remote NCHW stride/shape mismatch");
        return t;
    }
};
}
}
