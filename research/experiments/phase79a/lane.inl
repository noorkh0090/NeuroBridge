// Included by ring.inl. One preview ticket and two independent tensor owners.
// The preview clock advances regardless of inference. A late request holds
// only its own heaps, never the right to render a different input.
int pending79=-1;
double due79=0;
const double step79=1000./(syncPreview?60:120);
if(modern) for(auto& slot:slots74){
    HR(g.d->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&slot.packAllocator)));
    HR(g.d->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,slot.packAllocator.Get(),nullptr,
                              IID_PPV_ARGS(&slot.packList)));
    HR(slot.packList->Close());
}
auto prepare79=[&](int k){
    auto& slot=slots74[k];
    auto& s=lanes[k].net->slot;
    if(pending79!=-1) throw std::logic_error("Preview ticket still owned");
    pending79=k;
    double start=now();
    due79=(std::floor(start/step79)+1)*step79;
    if(slot.log) slot.log[5]=due79;
    if(s.active){
        // A late request keeps both tensors. Retire the new D3D11 copy even
        // if cancellation prevents the queued Sharp draw.
        HR(g.queue->Signal(g.fence.Get(),++g.serial));
        slot.done=g.serial;
        slot.copied=serial;
        return;
    }
    slot.requestId=0;
    g.allocator=slot.packAllocator;
    g.list=slot.packList;
    g.begin(0,0);
    auto input=s.in.buffer.Get();
    g.list->SetComputeRootUnorderedAccessView(3,input->GetGPUVirtualAddress());
    run(lanes[k],effects.pack,320,360);
    g.barrier(input,UAV,UAV);
    HR(g.list->Close());
    ID3D12CommandList* commands[]={g.list.Get()};
    g.queue->ExecuteCommandLists(1,commands);
    HR(g.queue->Signal(g.fence.Get(),++g.serial));
    slot.done=g.serial;
    slot.copied=serial;
    HR(g.fence->SetEventOnCompletion(slot.done,box->wake.get()));
};
auto service79=[&]{
    for(int i=0;i<2;++i){
        auto& s=lanes[i].net->slot;
        if(!s.active) continue;
        double end=s.completed.load();
        if(end && s.req.wait_for(std::chrono::milliseconds(0))){
            s.active=false;
            if(end<0) throw std::runtime_error("NPU callback failed");
            if(auto log=slots74[i].requestLog) log[4]=end;
        }else if(now()-s.submit>3000) throw std::runtime_error("NPU request timeout");
    }
    if(pending79<0) return false;
    int k=pending79;
    auto& slot=slots74[k];
    auto& s=lanes[k].net->slot;
    if(!slot.requestId && slot.done && g.fence->GetCompletedValue()>=slot.done && now()<due79){
        HR(g.d->GetDeviceRemovedReason());
        if(s.active || slot.copied!=serial) throw std::logic_error("Pack ownership mismatch");
        slot.requestId=serial;
        slot.requestLog=slot.log;
        s.completed=0;
        s.submit=now();
        if(slot.log){
            slot.log[3]=s.submit;
            slot.log[10]=s.submit-slot.log[2];
        }
        s.req.start_async();
        s.active=true;
    }
    double left=due79-now();
    if(left>0){
        LARGE_INTEGER delay{};
        delay.QuadPart=-std::max(1LL,std::llround(left*10000));
        HANDLE events[]={timer76.get(),box->wake.get()};
        if(!SetWaitableTimer(events[0],&delay,0,nullptr,nullptr,FALSE) ||
           MsgWaitForMultipleObjectsEx(2,events,100,QS_ALLINPUT,MWMO_INPUTAVAILABLE)==WAIT_FAILED)
            throw std::runtime_error("Preview clock unavailable");
        return true;
    }
    double end=s.completed.load();
    bool learned=slot.requestId==serial && !s.active && end>0 && end<=due79;
    compose74(k,nullptr,0,learned);
    pending79=-1;
    return true;
};
