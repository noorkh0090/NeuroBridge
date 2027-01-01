#include "../phase58/contention.cpp"
namespace {
char probe60=0;
bool queueWait60=false;
std::unique_ptr<Fraction> minimal60;
std::unique_ptr<Slot> independent60;
}
#define NB_ISOLATE60
#include "../phase59/delivery.cpp"

API const char* setup60(const char* path) try {
    minimal60=std::make_unique<Fraction>();
    minimal60->init(*pipe56,path);
    independent60=std::make_unique<Slot>();
    auto& s=*independent60;
    s.req=fraction->model.model.create_infer_request();
    s.input=ov::Tensor(ov::element::f16,{1,4,360,640});
    s.output=ov::Tensor(ov::element::f16,{1,9,360,640});
    auto p=s.input.data<ov::float16>();
    for(size_t i=0;i<s.input.get_size();i++) p[i]=ov::float16(float(i%251)/250.f);
    s.req.set_input_tensor(s.input);
    s.req.set_output_tensor(s.output);
    s.req.set_callback([&s](std::exception_ptr e){s.completed=e?-1.:now();});
    return nullptr;
} FAIL
API const char* isolated60(int index,double* row) try {
    auto& s=*independent60;
    s.input.data<ov::float16>()[10101]=ov::float16((index%30)/30.f);
    submit(s,index,row);
    s.drain();
    row[5]=s.completed.load();
    row[6]=now();
    s.owner=-1;
    return nullptr;
} FAIL
API const char* window60(HWND hwnd,DWORD pid,int code,double* rows,double* bounds){
    queueWait60=code=='M';
    probe60=(code=='E'||code=='H'||code=='K'||code=='L')?char(code):0;
    int mode=code=='C'?1:code=='D'?2:code=='F'||code=='K'?4:code=='J'||code=='M'?8:6;
    return window59(hwnd,pid,30+mode,rows,bounds);
}
API void close60(){
    independent60.reset();
    minimal60.reset();
    close58();
}
