// Included in the private VALAR Session. The measured replay has no copy or I/O.
    bool single=option("NB_SINGLE")!=0;
    UINT sample() const { return (frame+32)%64; }
    bool cut() const { return sample()%8==0 || sample()==60; }
    bool recording() const { return frame>=warm+measured; }
    UINT64 offset=0;
    ComPtr<ID3D12Resource> archive;
    std::ofstream stream,meta;
    void prepare81(ID3D12Device* device){
        check(tail==64 && measured==64 && warm==32 && (!single || width==1280),120);
        D3D12_HEAP_PROPERTIES mem={D3D12_HEAP_TYPE_READBACK};
        D3D12_RESOURCE_DESC b={D3D12_RESOURCE_DIMENSION_BUFFER,0,48ull<<20,1,1,1,
                               DXGI_FORMAT_UNKNOWN,{1,0},D3D12_TEXTURE_LAYOUT_ROW_MAJOR};
        check(SUCCEEDED(device->CreateCommittedResource(&mem,D3D12_HEAP_FLAG_NONE,&b,
              D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&archive))),121);
        stream.open(dir+"planes.bin",std::ios::binary);
        meta.open(dir+"metadata.txt");
        meta.precision(10);
        check(stream.good() && meta.good(),122);
    }
    void plane(GraphicsContext& ctx, ColorBuffer& tex, DXGI_FORMAT fmt, UINT bytes, UINT w){
        auto d=tex.GetResource()->GetDesc();
        // VALAR creates the linear depth view on an R16_TYPELESS allocation.
        bool backing=d.Format==fmt || (fmt==DXGI_FORMAT_R16_UNORM && d.Format==DXGI_FORMAT_R16_TYPELESS);
        check(d.Width==w && d.Height==w*9/16 && tex.GetFormat()==fmt && backing && d.SampleDesc.Count==1,123);
        UINT pitch=(w*bytes+255)&~255u;
        D3D12_TEXTURE_COPY_LOCATION src={},dst={};
        src.pResource=tex.GetResource();
        src.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
        dst.pResource=archive.Get();
        dst.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
        dst.PlacedFootprint={offset,{fmt,w,d.Height,1,pitch}};
        offset+=UINT64(pitch)*d.Height;
        check(offset<=(48ull<<20) && offset%512==0,124);
        ctx.TransitionResource(tex,D3D12_RESOURCE_STATE_COPY_SOURCE,true);
        ctx.GetCommandList()->CopyTextureRegion(&dst,0,0,0,&src,nullptr);
        // The next consumer transitions through the host state tracker.
    }
    void matrix(const void* ptr){
        float v[16]; memcpy(v,ptr,sizeof(v));
        for(float x:v) meta<<" "<<x;
    }
    void store(){
        D3D12_RANGE used={0,SIZE_T(offset)},empty={};
        void* data=nullptr;
        check(SUCCEEDED(archive->Map(0,&used,&data)),125);
        stream.write(static_cast<const char*>(data),offset);
        archive->Unmap(0,&empty);
        meta<<" "<<offset<<"\n";
        check(stream.good() && meta.good(),126);
        offset=0;
        if(frame+1==total()){
            stream.close(); meta.close();
            check(stream.good() && meta.good(),127);
            archive.Reset();
        }
    }
