import unittest
import numpy as np
from affine import Affine
from shapely.geometry import LineString
from voxel_mapper.wall_cross_sections import sections
class CrossSectionTests(unittest.TestCase):
    def test_stable_terrace_and_crest(self):
        t=np.full((20,20),30.,np.float32);t[:,10:]=33.
        s=t.copy();s[:,9]=33.5
        z=np.arange(4,16);x=np.full_like(z,9);mask=np.zeros_like(t,bool)
        v,lo,hi,c=sections(LineString([(10,1),(10,19)]),z,x,t,s,Affine.identity(),mask)
        self.assertTrue(v.all());np.testing.assert_allclose(lo,30);np.testing.assert_allclose(hi,33);np.testing.assert_allclose(c,33.5)
    def test_smooth_slope_not_retaining_candidate(self):
        t=np.broadcast_to(np.arange(20)*.6,(20,20)).astype(np.float32)
        z=np.arange(4,16);x=np.full_like(z,9)
        v,*_=sections(LineString([(10,1),(10,19)]),z,x,t,t,Affine.identity(),np.zeros_like(t,bool))
        self.assertFalse(v.any())
    def test_protected_bank_and_vegetation(self):
        t=np.full((20,20),30.,np.float32);t[:,10:]=33.
        s=t.copy();s[:,9]=50
        z=np.arange(4,16);x=np.full_like(z,9);mask=np.zeros_like(t,bool);mask[:,12]=True
        line=LineString([(10,1),(10,19)])
        v,*_=sections(line,z,x,t,s,Affine.identity(),mask)
        self.assertFalse(v.any())
        v,lo,hi,c=sections(line,z,x,t,s,Affine.identity(),np.zeros_like(t,bool))
        self.assertTrue(v.all());np.testing.assert_allclose(c,33)
