#pragma once
// No new latency target for presentation. Adjust only the next shading image.
// Never reduce scene quality on CPU or refresh pressure alone.
struct Budget80 {
    double gpu=0, period=0, scene=0;
    unsigned dwell=0, slow=0, spare=0, state=0;
    unsigned select(unsigned fps, double gpuMs, double intervalMs, bool synced=false,
                    double sceneMs=0, unsigned maxStep=2) {
        const double budget=1000.0/fps;
        gpu=gpu ? gpu+.125*(gpuMs-gpu) : gpuMs;
        period=period ? period+.125*(intervalMs-period) : intervalMs;
        // Queue gaps span whole refresh intervals in the synchronized host.
        // Require actual pacing misses before spending quality in that case.
        const bool pressure=gpu>.96*budget && period>(synced?1.02:.96)*budget && gpu>.80*period;
        // The UI gap may include refresh stalls. Only use the shorter
        // scene span for recovery, never to report end-to-end latency.
        scene=scene ? scene+.125*(sceneMs-scene) : sceneMs;
        const bool idleSync=synced && sceneMs>0 && scene<.70*budget && period<=1.02*budget;
        slow=pressure ? slow+1 : 0;
        spare=(gpu<.78*budget || idleSync) ? spare+1 : 0;
        if(++dwell>=32){
            if(slow>=8 && state<maxStep){ ++state; dwell=slow=0; }
            else if(spare>=24 && state){ --state; dwell=spare=0; }
        }
        return state==0 ? 0 : state==1 ? 6 : 5;
    }
};
