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
