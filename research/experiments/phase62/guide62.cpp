#include "../phase61/guide.cpp"
namespace {
std::unique_ptr<Fraction> secondary;
}
API const char* model62(const char* path,int depth,double* compilation) try {
    secondary.reset();
    for(int i=0;i<depth;i++){
        auto net=std::make_unique<Fraction>();
        net->init(*pipe56,path,90,160,4);
        if(net->model.devices!=fraction->model.devices) throw std::runtime_error("Wrong NPU");
        compilation[i]=net->model.compilation_ms;
        (i?secondary:guidance)=std::move(net);
    }
    return nullptr;
} FAIL
API void release62(){secondary.reset();}

API const char* capture62(HWND hwnd,DWORD pid,int code,double* rows,double* bounds) try {
    if(code!='Q'&&code!='W') return window61(hwnd,pid,code,rows,bounds);
    direct61=false;
    pool61=4; interval61=4; tight61=bounds[2]!=0; windowMs61=int(bounds[3]);
    Variant selector('O');
    queueWait60=code=='W';
    probe60=0;
    if(code=='Q') secondary.swap(other);
    auto failure=window59(hwnd,pid,code=='Q'?37:36,rows,bounds);
    if(code=='Q') secondary.swap(other);
    return failure;
} FAIL
