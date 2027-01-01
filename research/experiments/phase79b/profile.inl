// Fixture diagnostics only. GPU queries are resolved on the existing queue.
// No timestamp maps or device waits in the measured loop.
const bool measure79=fixture && gaming && L==Monitor;
UINT64 gpuOrigin=0,cpuOrigin=0,packOrigin=0,packCPU=0,packFreq=0;
Resource packReadback;
LARGE_INTEGER frequency{};
if(measure79){
    for(auto& row:stages79) std::fill_n(row,12,-1.);
    HR(g.queue->GetClockCalibration(&gpuOrigin,&cpuOrigin));
    QueryPerformanceFrequency(&frequency);
    HR(packQueue->GetClockCalibration(&packOrigin,&packCPU));
    HR(packQueue->GetTimestampFrequency(&packFreq));
    packReadback=g.resource(512*32,D3D12_HEAP_TYPE_READBACK,Dst);
}
auto mark79=[&](UINT offset){
    if(!measure79) return;
    if(serial>512) throw std::runtime_error("79B trace capacity");
    UINT index=UINT(serial-1)*4+offset;
    g.stamp(index);
    if(offset%2){
        g.list->ResolveQueryData(g.queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,
                                 index-1,2,offset==1?packReadback.Get():g.times.Get(),8*(index-1));
        stages79[serial-1][offset==1?1:3]=0;
    }
};
auto finish79=[&]{
    if(!measure79 || !serial) return;
    ctx->End(disjoint74.Get());
    ctx->Flush();
    UINT64 gpu=0,cpu=0;
    HR(g.queue->GetClockCalibration(&gpu,&cpu));
    double endOffset=1000.*(double(cpu)-cpuOrigin)/frequency.QuadPart-
                     1000.*(double(gpu)-gpuOrigin)/g.freq;
    HR(packQueue->GetClockCalibration(&gpu,&cpu));
    double packOffset=1000.*(double(cpu)-packCPU)/frequency.QuadPart-
                      1000.*(double(gpu)-packOrigin)/packFreq;
    auto timeout=GetTickCount64()+3000;
    auto read=[&](ID3D11Query* query,auto& out){
        HRESULT hr;
        while((hr=ctx->GetData(query,&out,sizeof out,0))==S_FALSE){
            if(GetTickCount64()>timeout) throw std::runtime_error("Copy timestamp timeout");
            Sleep(1);
        }
        HR(hr);
    };
    D3D11_QUERY_DATA_TIMESTAMP_DISJOINT clock{};
    read(disjoint74.Get(),clock);
    if(!clock.Disjoint && clock.Frequency){
        for(UINT i=0;i<serial;++i){
            UINT64 a=0,b=0;
            read(ticks74[i][1].Get(),a);
            read(ticks74[i][2].Get(),b);
            if(b>=a) stages79[i][0]=1000.*(b-a)/clock.Frequency;
        }
    }
    UINT64 *ticks=nullptr,*pack=nullptr;
    HR(packReadback->Map(0,nullptr,(void**)&pack));
    HR(g.times->Map(0,nullptr,(void**)&ticks));
    for(UINT i=0;i<serial;++i){
        auto& r=stages79[i];
        r[8]=endOffset; r[11]=packOffset;
        for(int j:{0,2}) if(r[j+1]==0){
            for(int t=0;t<2;t++)
                r[j+1+t]=(j?cpuOrigin:packCPU)*1000./frequency.QuadPart+
                    (double((j?ticks:pack)[4*i+j+t])-(j?gpuOrigin:packOrigin))*1000./(j?g.freq:packFreq);
        }
    }
    packReadback->Unmap(0,nullptr);
    g.times->Unmap(0,nullptr);
};
