// CPU-only checks. Same policy and final handoff predicate as the renderer.
#include "budget.hpp"
#include "early.hpp"
#include <thread>
#include <iostream>
#include <fstream>
#include <sstream>

int main(int argc,char** argv){
    using namespace early;
    Record first{}, last{};
    std::atomic<Record*> job{&first};
    std::atomic<bool> stop{false};
    if(drained(stop,job,&first)) return 1;
    // Force publication of the final job between retiring the old one
    // and testing shutdown. Do not rely on thread timing.
    std::thread publish([&]{job.store(&last);stop.store(true);});
    publish.join();
    if(drained(stop,job,&first) || !drained(stop,job,&last)) return 2;
    for(unsigned fps:{30u,45u,60u}){
        Budget80 c;
        const double t=1000./fps;
        for(int i=0;i<96;++i){
            if(c.select(fps,t*.55,t)!=0) return 3;
            if(c.select(fps,t*1.1,t*2)!=0) return 4;
        }
        c={};
        for(int i=1;i<=64;i++){
            auto expected=i<32?0u:i<64?6u:5u;
            if(c.select(fps,t*1.05,t*1.05)!=expected) return 5;
        }
        for(int i=0;i<64;i++) if(c.select(fps,t*(i%2?.89:1.01),t)!=5) return 6;
        for(int i=0;i<96;i++) c.select(fps,.5*t,t);
        if(c.state!=0) return 7;
    }
    double qpc=0;
    if(argc>1 && (!(std::istringstream(argv[1])>>qpc) || qpc<=0)) return 11;
    for(int i=2;i<argc;i++){
        std::ifstream f(argv[i]);
        UINT64 hz,v;
        if(!(f>>hz) || !hz) return 8;
        for(int k=0;k<10;k++) f>>v;
        Budget80 c;
        unsigned changes=0,n=0;
        UINT64 a[16],previous=0;
        while(f>>a[0]){
            for(int k=1;k<16;k++) if(!(f>>a[k])) return 9;
            if(previous){
                unsigned old=c.state;
                c.select(60,1000.*(a[15]-a[10])/hz,1000.*(a[6]-previous)/qpc);
                changes+=old!=c.state;
                ++n;
            }
            previous=a[6];
            if(n==223) break;
        }
        if(n!=223) return 10;
        std::cout<<n<<" intervals including warmup, "<<changes<<" transitions at 60 Hz\n";
    }
    return 0;
}
