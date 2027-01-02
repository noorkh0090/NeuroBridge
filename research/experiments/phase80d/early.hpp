#pragma once
#include <d3d12.h>
#include <atomic>

// Host and worker write disjoint fields. Read traces only after worker join.
namespace early {
enum Arm : UINT { Intact, Split, Pack, Signal, Shadow, Hybrid, GpuMap, Fixed, FullRate, Coarse, Half, Mixed };
inline bool needsSplit(UINT a){return a>=Split && a<=Hybrid;}
inline bool needsPack(UINT a){return a>=Pack && a<=GpuMap;}
inline bool usesNpu(UINT a){return a==Shadow || a==Hybrid;}
struct Record {
    UINT64 id, generation, slot;
    UINT64 beforeFlush, afterFlush, published, wake, submit, returned, callback, terminal;
    UINT64 ao, shading, dof, post, decision, hit, consumed, retired;
};
inline bool drained(const std::atomic<bool>& stop,const std::atomic<Record*>& job,const Record* current){
    return stop.load() && job.load()==current;
}
#ifdef EARLY_EXPORT
#define NB80 __declspec(dllexport)
#else
#define NB80 __declspec(dllimport)
#endif
extern "C" {
    NB80 void init80(ID3D12Device*, ID3D12CommandQueue*, UINT arm);
    NB80 ID3D12Resource* reserve80(Record*, UINT64 retired);
    NB80 void submit80(Record*);
    NB80 ID3D12Resource* take80(Record*, UINT64 generation);
    NB80 void close80(const char* folder);
}
#undef NB80
}
