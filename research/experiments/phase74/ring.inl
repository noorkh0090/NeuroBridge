// Included inside loop63 only by the owned queue experiment.
// One D3D12 queue orders all writes and copies of Final. Only the input,
// WGC lease, allocator and command list need per-flight ownership.
struct Flight74 {
    Frame lease{nullptr};
    ComPtr<ID3D12CommandAllocator> allocator;
    ComPtr<ID3D12GraphicsCommandList> list;
    UINT64 done=0, copied=0;
    double* record=nullptr;
};
Flight74 slots74[2];
Resource sink74;
ComPtr<ID3D11Query> disjoint74, ticks74[512][3];
if(probe){
    if(!gaming){
        memset(metrics74,0,sizeof metrics74);
        for(auto& m:metrics74) m[6]=m[7]=m[8]=m[9]=-1;
        D3D11_QUERY_DESC q{D3D11_QUERY_TIMESTAMP_DISJOINT,0};
        HR(dev->CreateQuery(&q,&disjoint74));
        q.Query=D3D11_QUERY_TIMESTAMP;
        for(auto& frame:ticks74) for(auto& t:frame) HR(dev->CreateQuery(&q,&t));
    }
    if(offscreen) sink74=g.resource(Width,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COMMON,Height);
    if(!captureOnly&&!copyOnly){
        if(!gaming||cfg.hybrid==78){
            HR(g.queue->GetTimestampFrequency(&g.freq));
            if(!g.freq) throw std::runtime_error("Missing GPU timestamp frequency");
            D3D12_QUERY_HEAP_DESC query{D3D12_QUERY_HEAP_TYPE_TIMESTAMP,512*3,0};
            HR(g.d->CreateQueryHeap(&query,IID_PPV_ARGS(&g.queries)));
            g.times=g.resource(512*24,D3D12_HEAP_TYPE_READBACK,Dst);
        }
        slots74[0].allocator=g.allocator;
        slots74[0].list=g.list;
        if(ring){
            auto& other=slots74[1];
            HR(g.d->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&other.allocator)));
            HR(g.d->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,other.allocator.Get(),nullptr,
                                      IID_PPV_ARGS(&other.list)));
            HR(other.list->Close());
        }
    }
}
auto retire74=[&](int k){
    auto& slot=slots74[k];
    if(!slot.done) return;
    double start=gaming?0:now();
    if(g.fence->GetCompletedValue()<slot.done){
        HR(g.fence->SetEventOnCompletion(slot.done,g.event.value));
        if(WaitForSingleObject(g.event.value,3000)!=WAIT_OBJECT_0)
            throw std::runtime_error("Preview retirement timeout");
    }
    if(!gaming) slot.record[4]=now()-start;
    HR(g.d->GetDeviceRemovedReason());
    HR(dev->GetDeviceRemovedReason());
    if(fence->GetCompletedValue()<slot.copied || g.fence->GetCompletedValue()<slot.done)
        throw std::runtime_error("Resource still owned");
    if(slot.lease){slot.lease.Close();slot.lease=nullptr;}
    slot.done=0;
};
auto submit74=[&](Frame& frame,ID3D11Texture2D* source,double* row,int index){
    int k=int((serial-1)%depth);
    auto& slot=slots74[k];
    auto& lane=lanes[k];
    auto& m=metrics74[index];
    if(slot.done) throw std::runtime_error("Premature reuse");
    if(!gaming){
        if(serial==1) ctx->Begin(disjoint74.Get());
        ctx->End(ticks74[index][0].Get());
        if(cfg.policy!=86) marker.issue(ctx.Get(),source,serial,row);
        ctx->End(ticks74[index][1].Get());
    }
    if(!captureOnly) ctx->CopySubresourceRegion(lane.writer.Get(),0,0,0,0,source,0,&region);
    if(!gaming) ctx->End(ticks74[index][2].Get());
    HR(writer->Signal(fence.Get(),serial));
    double t=gaming?0:now();
    ctx->Flush();
    if(!gaming){m[1]=now()-t; t=now();}
    if(ring){
        slot.lease=std::move(frame);
        HR(g.queue->Wait(dependency.Get(),serial));
    }else{
        HR(fence->SetEventOnCompletion(serial,ready.get()));
        if(WaitForSingleObject(ready.get(),3000)!=WAIT_OBJECT_0)
            throw std::runtime_error("Capture copy timeout");
        HR(dev->GetDeviceRemovedReason());
        frame.Close();
    }
    if(!gaming){
        row[3]=now(); // Ring records dependency enqueue, not completion.
        m[2]=row[3]-t;
    }
    if(copyOnly||captureOnly){row[8]=5;return;}
    g.allocator=slot.allocator;
    g.list=slot.list;
    g.begin(0,0);
    if(!gaming) g.stamp(3*index);
    if(!passthrough) run(lane,effects.sharp,cfg.ow,cfg.oh);
    if(!gaming) g.stamp(3*index+1);
    auto dst=offscreen?sink74.Get():back[swap->GetCurrentBackBufferIndex()].Get();
    auto src=passthrough?lane.image.Get():g.tex[Final].Get();
    auto state=passthrough?D3D12_RESOURCE_STATE_COMMON:UAV;
    g.barrier(src,state,Src);
    g.barrier(dst,D3D12_RESOURCE_STATE_PRESENT,Dst);
    D3D12_TEXTURE_COPY_LOCATION to{},from{};
    to.pResource=dst; from.pResource=src;
    D3D12_BOX area{0,0,0,sc.Width,sc.Height,1};
    g.list->CopyTextureRegion(&to,0,0,0,&from,&area);
    g.barrier(dst,Dst,D3D12_RESOURCE_STATE_PRESENT);
    g.barrier(src,Src,state);
    if(!gaming) g.stamp(3*index+2);
    if(!gaming) g.list->ResolveQueryData(g.queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,3*index,3,g.times.Get(),24*index);
    HR(g.list->Close());
    ID3D12CommandList* work[]={g.list.Get()};
    g.queue->ExecuteCommandLists(1,work);
    HR(g.queue->Signal(g.fence.Get(),++g.serial));
    slot.done=g.serial;
    slot.copied=serial;
    slot.record=m;
    if(!gaming) m[3]=now()-row[3];
    if(!ring) retire74(k);
    if(offscreen){row[3]=now();row[8]=5;return;}
    // Diagnostic only. Keep dispatch, back-buffer copy and retirement identical.
    // A hidden window presents nothing. A held window shows only frame one.
    if(hiddenPreview || (heldPreview && serial>1)){row[8]=5;return;}
    if(!gaming) row[6]=now();
    // Phase 78A changes only the preview's sync interval. Retain busy outcomes.
    auto status=swap->Present(syncPreview ? 1 : 0,DXGI_PRESENT_DO_NOT_WAIT);
    if(heldPreview && status!=S_OK) throw std::runtime_error("Static preview not submitted");
    if(!gaming) row[7]=now();
    if(status!=DXGI_ERROR_WAS_STILL_DRAWING&&status!=S_OK)
        throw std::runtime_error("Preview failed or occluded");
    if(!gaming) row[8]=status==S_OK?1:2;
    if(status==S_OK&&L!=Play) ++submitted63;
    if(!gaming&&status==S_OK&&cfg.hybrid==77){
        UINT id=0;
        HR(swap->GetLastPresentCount(&id));
        DXGI_FRAME_STATISTICS stats{};
        auto& out=flips77[index];
        out[0]=id;
        out[1]=swap->GetFrameStatistics(&stats);
        out[2]=stats.PresentCount;
        out[3]=stats.PresentRefreshCount;
        out[4]=stats.SyncRefreshCount;
        out[5]=double(stats.SyncQPCTime.QuadPart);
    }
};
auto replay74=[&]{
    if(!serial||cfg.ow!=Width||cfg.oh!=Height) throw std::runtime_error("Expected 1080p replay");
    // Drain-only check against the blocking scaler replay on the retained input.
    g.pixels=g.resource(Width*Height*4,D3D12_HEAP_TYPE_READBACK,Dst);
    std::vector<unsigned char> actual(Width*Height*4),expected(actual.size());
    g.snapshot(Final,Width,Height,actual.data());
    g.begin(0,0);
    run(lanes[(serial-1)%depth],effects.sharp,cfg.ow,cfg.oh);
    execute(g);
    g.snapshot(Final,Width,Height,expected.data());
    if(actual!=expected) throw std::runtime_error("Scaler replay mismatch");
    if(gaming){
        auto firstPixel=*actual.data();
        bool varied=false;
        for(size_t i=0;i<actual.size();i+=4){
            if(actual[i+3]!=255) throw std::runtime_error("Missing preview pixels");
            varied|=actual[i]!=firstPixel;
        }
        if(!varied) throw std::runtime_error("Uniform test output");
    }
};
auto finish74=[&]{
    if(!serial) throw std::runtime_error("No accepted frame");
    ctx->End(disjoint74.Get());
    ctx->Flush();
    retire74(0);retire74(1);
    D3D11_QUERY_DATA_TIMESTAMP_DISJOINT clock{};
    auto until=GetTickCount64()+3000;
    auto read=[&](ID3D11Query* query,auto& value){
        HRESULT hr;
        while((hr=ctx->GetData(query,&value,sizeof value,0))==S_FALSE){
            if(GetTickCount64()>until) throw std::runtime_error("Timestamp timeout");
            Sleep(1);
        }
        HR(hr);
    };
    read(disjoint74.Get(),clock);
    if(!clock.Disjoint&&clock.Frequency) for(int i=0;i<count;i++){
        if(!trace[10*i+3]) continue;
        UINT64 ticks[3]{};
        for(int j=0;j<3;j++) read(ticks74[i][j].Get(),ticks[j]);
        for(int j=0;j<2;j++) if(ticks[j+1]>=ticks[j])
            metrics74[i][6+j]=1000.*(ticks[j+1]-ticks[j])/clock.Frequency;
    }
    if(copyOnly||captureOnly) return;
    UINT64* data=nullptr;
    HR(g.times->Map(0,nullptr,(void**)&data));
    for(int i=0;i<count;i++) if(trace[10*i+3]){
        auto t=data+3*i;
        for(int j=0;j<2;j++) if(t[j+1]>=t[j])
            metrics74[i][8+j]=1000.*(t[j+1]-t[j])/g.freq;
    }
    g.times->Unmap(0,nullptr);
    if(passthrough) return;
    replay74();
    metrics74[0][5]=1;
};
