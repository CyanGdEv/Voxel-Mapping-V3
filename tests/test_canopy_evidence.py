import unittest
import numpy as np
from voxel_mapper.canopy_evidence import canopy_extent,coverage_audit,raw_coverage
class CanopyEvidenceTests(unittest.TestCase):
    def test_continuous_overhang_retained_but_not_bridge_or_disconnected_return(self):
        s=(16,16);woods=np.zeros(s,bool);woods[5:11,2:6]=True
        paths=np.zeros(s,bool);paths[5:11,6:14]=True
        ground=np.zeros(s);dsm=np.zeros(s);dsm[woods]=10;dsm[5:11,6:10]=9;dsm[5:11,12:14]=20
        protected=np.zeros(s,bool);protected[5:11,8]=True
        mask,extra=canopy_extent(woods,ground,dsm,paths,protected)
        self.assertTrue(extra[7,6]);self.assertTrue(extra[7,7]);self.assertFalse(mask[7,8]);self.assertFalse(mask[7,9]);self.assertFalse(mask[7,12])
        self.assertTrue(np.all(mask<= (dsm>=3)))
    def test_coverage_distinguishes_missing_overhang_and_eye_level(self):
        observed=np.zeros((4,4),bool);observed[1,1:3]=True;paths=np.zeros_like(observed);paths[1,2]=True
        xyz=np.array([[1,2,1],[1,5,1],[2,7,1]])
        r=coverage_audit(observed,np.zeros((4,4)),np.full((4,4),8),xyz,np.array([1,1,1]),[1],paths)
        self.assertEqual(r["rendered_path_overhang_columns"],1);self.assertEqual(r["missing_observed_columns"],0)
        self.assertEqual(r["leaf_voxels_by_height_band"]["eye_level_1_to_3m"],1)
        self.assertFalse(r["true_sightline_validation"])
        self.assertEqual(raw_coverage(np.array([[1,2,1],[3,3,3]]),xyz)["matching_voxels"],1)
