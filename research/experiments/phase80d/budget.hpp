#pragma once
// No new latency target for presentation. Adjust only the next shading image.
// Never reduce scene quality on CPU or refresh pressure alone.
struct Budget80 {
    double gpu=0, period=0;
    unsigned dwell=0, slow=0, spare=0, state=0;
    unsigned select(unsigned fps, double gpuMs, double intervalMs) {
        const double budget=1000.0/fps;
        gpu=gpu ? gpu+.125*(gpuMs-gpu) : gpuMs;
        period=period ? period+.125*(intervalMs-period) : intervalMs;
        const bool pressure=gpu>.96*budget && period>.96*budget && gpu>.80*period;
        slow=pressure ? slow+1 : 0;
        spare=gpu<.78*budget ? spare+1 : 0;
        if(++dwell>=32){
            if(slow>=8 && state<2){ ++state; dwell=slow=0; }
            else if(spare>=24 && state){ --state; dwell=spare=0; }
        }
        return state==0 ? 0 : state==1 ? 6 : 5;
    }
};
