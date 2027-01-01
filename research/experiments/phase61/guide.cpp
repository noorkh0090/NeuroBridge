#define NB_GUIDE61
namespace {
int pool61=4,interval61=4,windowMs61=2400;
bool tight61=false,direct61=false;
}
#include "../phase60/isolation.cpp"

namespace {
std::unique_ptr<Fraction> guidance;
Pso prepare61,apply61,steep61,local61;

// One session at a time. Keep each request, its PSOs and its heap views paired.
struct Variant {
    int code;
    void exchange(){
        if(code=='O'){
            guidance.swap(fraction);
            prepare61.Swap(effects.pack);
            apply61.Swap(effects.combine);
        }
        if(code=='N') local61.Swap(effects.sharp);
        if(code=='P') steep61.Swap(effects.sharp);
    }
    explicit Variant(int v):code(v){exchange();}
    ~Variant(){exchange();}
};
}

API const char* init61(const wchar_t* file,const char* weights,const char* model,double* info) try {
    auto& g=mainGpu();
    prepare61=effects.load(g,file,"prepare");
    apply61=effects.load(g,file,"guided");
    steep61=effects.load(g,file,"steep");
    local61=effects.load(g,file,"local61",weights);
    guidance=std::make_unique<Fraction>();
    guidance->init(*pipe56,model,90,160,4);
    if(guidance->model.devices!=fraction->model.devices) throw std::runtime_error("NPU mismatch");
    info[0]=guidance->slot.input.get_byte_size();
    info[1]=guidance->slot.output.get_byte_size();
    info[2]=game->slot.input.get_byte_size();
    info[3]=game->slot.output.get_byte_size();
    info[4]=guidance->model.compilation_ms;
    return nullptr;
} FAIL

API const char* window61(HWND hwnd,DWORD pid,int code,double* rows,double* bounds) try {
    pool61=int(bounds[0]); interval61=int(bounds[1]); tight61=bounds[2]!=0;
    windowMs61=int(bounds[3]);
    if(windowMs61<1000||windowMs61>3600||pool61<2||pool61>4)
        throw std::runtime_error("Trace capacity or pool depth");
    Variant chosen(code);
    direct61=code=='N';
    return window60(hwnd,pid,(code=='P'||direct61)?'F':code,rows,bounds);
} FAIL

// Single-frame validation outside measured capture. The source is an RGBA fixture.
API const char* image61(int code,void* src,void* dst) try {
    auto& g=mainGpu();
    Variant chosen(code);
    upload(g,src);
    double scratch[6]{};
    g.begin(0,0);
    if(code=='O'||code=='J'){
        auto& s=code=='J'?game->slot:fraction->slot;
        pack(g,s,Color);
        g.finish(scratch,1);
        submit(s,0,scratch);
        s.drain();
        g.begin(0,0);
        compose58(g,s,Color,code=='J');
        s.owner=-1;
    } else {
        dispatch(g,Linear,effects.sharp,Color,Final,code=='N'?2560:1920,code=='N'?1440:1080);
    }
    g.finish(scratch,1);
    g.snapshot(Final,1920,1080,dst);
    return nullptr;
} FAIL

API void close61(){
    guidance.reset();
    prepare61.Reset(); apply61.Reset(); steep61.Reset(); local61.Reset();
    close60();
}
