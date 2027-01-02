import unittest
import numpy as np
import replay81 as t


class InputTests(unittest.TestCase):
    def test_halves_and_signed_motion(self):
        packed=16 | (528<<10) | (256<<20)
        np.testing.assert_allclose(t.unpack_motion(np.array([packed],np.uint32))[0],
                                   [0.5,-0.5,0.0078125])
        np.testing.assert_allclose(t.decode_hdr(np.array([[960|(960<<11)|(480<<22)]],np.uint32)),1)

    def test_crop_padding(self):
        self.assertEqual(t.size("high"),28569600)
        self.assertLess(max(map(t.size,t.ARMS)),48<<20)

    def test_analytic_translation(self):
        x,y=np.mgrid[:4,:4].astype(float)
        z=x*0+.25
        m=np.eye(4)
        m[3,0]=.5
        m[3,1]=-.25
        u,v,d=t.project(x,y,z,m,8,8)
        np.testing.assert_allclose(u,x+2)
        np.testing.assert_allclose(v,y+1)
        np.testing.assert_allclose(d,z)

    def test_reject_occluded_and_outside(self):
        z=np.ones((4,4),np.float32)*.2
        x=np.array([[0,-1,2,3]],np.float32)
        d=np.array([[.20,.20,.15,.2]],np.float32)
        ok,occ=t.visible(x,x*0,d,z)
        self.assertEqual(ok.tolist(),[[True,False,False,False]])
        self.assertEqual(occ.tolist(),[[False,False,True,False]])

    def test_identity_and_exposure(self):
        meta=np.zeros((64,71))
        meta[:,0]=np.arange(64)
        meta[:,1]=meta[:,0]+96
        meta[:,2]=(meta[:,0]%8==0)|(meta[:,0]==60)
        meta[:,3]=meta[:,0]%8/8
        meta[:,5]=2
        meta[:,-1]=42
        t.validate_meta(meta,42)
        for i in (0,1,2,3,5,70):
            bad=meta.copy()
            bad[22,i]+=1
            with self.assertRaises(ValueError):
                t.validate_meta(bad,42)


class HistoryTests(unittest.TestCase):
    def test_reset_generation_cut_resize_and_invalid(self):
        from temporal81 import reset
        key=((720,1280),1)
        self.assertFalse(reset(4,5,key,key,False))
        for args in ((3,5,key,key,False),(4,5,key,key,True),(4,5,key,key,False,False),
                     (4,5,key,((900,1600),1),False),(4,5,key,((720,1280),2),False)):
            self.assertTrue(reset(*args))

    def test_unseen_history_rejected(self):
        from temporal81 import oracle
        low=np.zeros((8,8,3),np.uint8)
        target=low+120
        valid=np.zeros((8,8),bool)
        valid[:,4:]=True
        state=dict(current=low,warped=[(low+240,valid)],temporal=low)
        iterator=oracle(state,low,target)
        self.assertTrue((next(iterator)[1]==0).all())
        best=next(iterator)[1]
        self.assertTrue((best[:,:4]==0).all())
        self.assertTrue((best[:,4:]==120).all())

    def test_segment_bounds_and_region_gate(self):
        from temporal81 import segment
        a=np.zeros((6,6,3),np.uint8)
        truth=(a+10)
        truth[:3]=250
        px=segment(a,a+50,truth)
        self.assertTrue((px[:3]==50).all())
        self.assertTrue((px[3:]==10).all())
        self.assertTrue((segment(a,a+50,truth,(1,1))==50).all())

    def test_gap_is_signed(self):
        s=t.summarize([dict(low=dict(ssim=.90),high=dict(ssim=.95),bad=dict(ssim=.89))])
        self.assertEqual(s["bad"]["recovery_pct"],-20)

    def test_cut_is_independent_of_previous_frame(self):
        from temporal81 import Replay
        class Camera:
            jitter=np.zeros((8,2),np.float32)
            cut=[True,False,True,False]
            vp=np.repeat(np.eye(4)[None],4,axis=0)
            plane={"sdr":np.zeros((4,6,6),np.uint32)}
            def depth(self,i):
                return np.full((6,6),.1,np.float32)
            def mv(self,i):
                return np.full((6,6,3),np.nan if i==3 else 0,np.float32)
        replay=Replay(Camera())
        replay.y,replay.x=np.mgrid[:5,:5].astype(np.float32)
        replay.next(0)
        self.assertEqual(len(replay.next(1)["warped"]),1)
        self.assertEqual(replay.next(2)["warped"],[])
        self.assertEqual(replay.next(3)["warped"],[])
        self.assertFalse(replay.frames)


class ProbeTests(unittest.TestCase):
    def test_missing_device_or_mismatch(self):
        import tempfile
        from pathlib import Path
        from probe81 import reduce
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"probe.txt"
            def write(device,error):
                p.write_text("NPU full\nGPU full\n"+device+" GPU.0 1 2 3 4\n"+
                             "".join(f"{i} {j} 1 1 1 1 1 1 1 {error} 100 1 1\n"
                                     for i in range(68) for j in range(3)))
            case=dict(coverage="unavailable",samples=[])
            write("CPU",0)
            with self.assertRaises(ValueError):
                reduce(p,160,case)
            write("NPU.0",.1)
            with self.assertRaises(ValueError):
                reduce(p,160,case)
            write("NPU.0",0)
            row=reduce(p,160,case)
            self.assertIsNone(row["acpi_session_max_c"])
            self.assertEqual(row["npu_trial"]["npu_callback_ms"]["n"],64)


    def test_complete_clip_alignment_negative_control(self):
        # Jitter must improve residuals and reversed vectors must fail validation.
        from types import SimpleNamespace
        fake=SimpleNamespace(cut=np.zeros(64,bool),jitter=np.zeros((64,2)),
                             vp=np.repeat(np.eye(4)[None],64,axis=0))
        fake.depth=lambda i: np.full((720,1280),.2,np.float32)
        fake.mv=lambda i: np.full((720,1280,3),-4,np.float32)
        with self.assertRaisesRegex(ValueError,"Bad vectors"):
            t.alignment(fake)

    def test_raw_oracle_has_no_extra_candidate_at_reset(self):
        from temporal81 import segments
        frame=np.full((6,6,3),128,np.uint8)
        outputs=dict(segments(frame,frame.copy(),[],frame+10,"raw"))
        self.assertEqual(set(outputs),{"raw0","raw1","raw2","raw4"})
        for image in outputs.values():
            np.testing.assert_array_equal(image,frame)
