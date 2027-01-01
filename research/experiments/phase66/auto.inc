// Inserted into VanillaSample::ScriptedTests in the private build only.
if (getenv("NB66")) {
    static bool started=false;
    if (started) { application.Quit(); return; }
    if (!IsAllLoadedPrecomputedAndStable()) return;
    started=true;
    m_miniScript.Start([thisPtr=this](vaMiniScriptInterface& msi) {
        AutoBenchTool bench(*thisPtr,msi,false,false);
        auto& dev=thisPtr->GetRenderDevice();
        auto& s=thisPtr->Settings();
        auto camera=thisPtr->GetFlythroughCameraController();
        thisPtr->SetFlythroughCameraEnabled(true);
        camera->SetPlaySpeed(0);
        s.EnableDOF=true;
        std::ofstream log("host66.txt");
        log<<dev.GetAdapterNameShort()<<" "<<dev.GetAPIName()<<std::endl;
        if(dev.GetAPIName()!="DirectX12" || dev.GetAdapterNameShort().find("Arc")==string::npos) return;
        const int modes[]={0,1,2,3,4,5,5,5};
        for(int pass=0;pass<7;pass++) for(int j=0;j<8;j++) {
            int k=pass%2?7-j:j;
            if(!thisPtr->SetVRSOption((VariableRateShadingType)modes[k])) return;
            s.DoFDrivenVRSTransitionOffset=k==6?-.25f:k==7?.25f:.05f;
            camera->SetPlayTime(3.f);
            for(int warm=0;warm<8;warm++){
                if(!msi.YieldExecution() || bench.GetShouldStop()) return;
                if(!thisPtr->IsAllLoadedPrecomputedAndStable()) warm=0;
            }
            auto tex=thisPtr->CurrentFrameTexture();
            log<<pass<<" "<<k<<" "<<tex->GetWidth()<<" "<<tex->GetHeight()<<std::endl;
            if(tex->GetWidth()!=1920 || tex->GetHeight()!=1080) return;
            for(int i=0;i<(pass==6?3:12);i++){
                camera->SetPlayTime(3.f+.05f*i);
                nb66=pass*10000+k*100+i;
                auto t=std::chrono::steady_clock::now();
                if(!msi.YieldExecution() || bench.GetShouldStop()) return;
                double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-t).count();
                log<<"t "<<nb66<<" "<<ms<<"\n";
                nb66=-1;
                if(pass==6) thisPtr->CurrentFrameTexture()->SaveToPNGFile(*dev.GetMainContext(),
                    vaStringTools::Format(L"q%d_%d.png",k,i));
            }
        }
        log<<"done"<<std::endl;
    });
    return;
}
