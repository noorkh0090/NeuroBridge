// Included by ring.inl. One preview ticket and two independent tensor owners.
// The preview clock advances regardless of inference. A late request holds
// only its own heaps, never the right to render a different input.
int pending79=-1;
double due79=0;
const double step79=1000./(syncPreview?60:120);
// Estimate from completed requests only. The first estimate is the archived
// Residual request mean. A delayed callback cannot permanently disable the lane.
double estimate79=2.23;
auto type79=split79?D3D12_COMMAND_LIST_TYPE_COMPUTE:D3D12_COMMAND_LIST_TYPE_DIRECT;
if(modern) for(auto& slot:slots74){
    HR(g.d->CreateCommandAllocator(type79,IID_PPV_ARGS(&slot.packAllocator)));
    HR(g.d->CreateCommandList(0,type79,slot.packAllocator.Get(),nullptr,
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
    if(s.active || (split79 && due79-start<=estimate79)){
        if(measure79) stages79[serial-1][10]=s.active?1:2;
        // A late request keeps both tensors. Retire the new D3D11 copy even
        // if cancellation prevents the queued Sharp draw.
        HR(g.queue->Signal(g.fence.Get(),++g.serial));
        slot.done=g.serial;
        slot.copied=serial;
        return;
    }
    slot.requestId=0;
    slot.copied=serial;
    if(split79){
        slot.awaitingCopy=true;
        HR(fence->SetEventOnCompletion(serial,box->wake.get()));
    }
};
auto dispatch79=[&](int k){
    auto& slot=slots74[k];
    auto& s=lanes[k].net->slot;
    if(slot.copied!=serial || slot.packDone || s.active)
        throw std::logic_error("Feature input still owned");
    g.allocator=slot.packAllocator;
    g.list=slot.packList;
    g.begin(0,0);
    auto input=s.in.buffer.Get();
    g.list->SetComputeRootUnorderedAccessView(3,input->GetGPUVirtualAddress());
    mark79(0);
    run(lanes[k],effects.pack,320,360);
    mark79(1);
    g.barrier(input,UAV,UAV);
    HR(g.list->Close());
    ID3D12CommandList* commands[]={g.list.Get()};
    if(split79) HR(packQueue->Wait(dependency.Get(),serial));
    packQueue->ExecuteCommandLists(1,commands);
    slot.packDone=split79?serial:++g.serial;
    HR(packQueue->Signal(packFence.Get(),slot.packDone));
    slot.awaitingCopy=false;
    if(measure79) stages79[serial-1][5]=now();
    HR(packFence->SetEventOnCompletion(slot.packDone,box->wake.get()));
};
auto service79=[&]{
    for(int i=0;i<2;++i){
        auto& s=lanes[i].net->slot;
        if(!s.active) continue;
        double end=s.completed.load();
        if(end && s.req.wait_for(std::chrono::milliseconds(0))){
            s.active=false;
            if(end<0) throw std::runtime_error("NPU callback failed");
            if(split79) estimate79=.8*estimate79+.2*std::clamp(end-s.submit,.1,step79*.8);
            if(auto log=slots74[i].requestLog) log[4]=end;
        }else if(now()-s.submit>3000) throw std::runtime_error("NPU request timeout");
    }
    if(pending79<0) return false;
    int k=pending79;
    auto& slot=slots74[k];
    auto& s=lanes[k].net->slot;
    if(slot.awaitingCopy && fence->GetCompletedValue()>=serial && now()+estimate79<due79){
        HR(dev->GetDeviceRemovedReason());
        dispatch79(k);
    }
    bool packed=slot.packDone && packFence->GetCompletedValue()>=slot.packDone;
    if(!slot.requestId && packed && now()+(split79?estimate79:0)<due79){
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
        if(measure79) stages79[serial-1][6]=now();
        s.active=true;
    }
    double left=due79-now();
    bool impossible=split79 && ((!slot.packDone && !slot.awaitingCopy) || (slot.requestId!=serial && left<=estimate79));
    bool terminal=slot.requestId==serial && !s.active;
    if(left>0 && !impossible && !(split79 && terminal && !syncPreview)){
        LARGE_INTEGER delay{};
        auto wait=split79 && !slot.requestId?left-estimate79:left;
        delay.QuadPart=-std::max(1LL,std::llround(wait*10000));
        HANDLE events[]={timer76.get(),box->wake.get()};
        if(!SetWaitableTimer(events[0],&delay,0,nullptr,nullptr,FALSE) ||
           MsgWaitForMultipleObjectsEx(2,events,100,QS_ALLINPUT,MWMO_INPUTAVAILABLE)==WAIT_FAILED)
            throw std::runtime_error("Preview clock unavailable");
        return true;
    }
    double end=s.completed.load();
    if(measure79){
        auto& stage=stages79[serial-1];
        stage[7]=now();
        stage[9]=fence->GetCompletedValue()>=serial;
        if(slot.packDone) stage[10]=slot.requestId?0:packed?3:4;
    }
    if(slot.awaitingCopy){
        if(measure79) stages79[serial-1][10]=5;
        // compose74 signals retirement after the GPU-side copy dependency.
        slot.awaitingCopy=false;
    }
    bool learned=slot.requestId==serial && !s.active && end>0 && end<=due79;
    compose74(k,nullptr,0,learned);
    pending79=-1;
    return true;
};
