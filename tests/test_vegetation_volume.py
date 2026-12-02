import unittest
import numpy as np
from voxel_mapper.vegetation_volume import strata,ray_cells,height_profile,sightline_proxy
class VegetationVolumeTests(unittest.TestCase):
    def test_distinct_returns_and_structure_context_conflicts(self):
        xyz=np.array([[1.1,6.9,3.1],[1.2,6.8,3.2],[4.1,3.9,5.1],[4.2,3.8,5.2],[4.3,3.7,5.3],[6.1,1.9,2.1],[6.1,1.9,2.1]])
        r=strata(xyz,np.array([5,5,5,5,6,5,5]),xyz[:,2],(0,0,8,8))
        self.assertEqual(r["report"]["supported_candidate_voxels"],2)
        self.assertEqual(r["report"]["same_voxel_class_conflict"],1)
        self.assertEqual(r["review"].tolist(),[[1,3,1]])
    def test_grid_ray_and_vertical_band(self):
        self.assertEqual(ray_cells((.5,1.5,.5),(3.5,1.5,.5)),[(0,1,0),(1,1,0),(2,1,0),(3,1,0)])
        self.assertEqual(ray_cells((.5,.5,.5),(2.5,2.5,.5)),[(0,0,0),(1,1,0),(2,2,0)])
        self.assertEqual(height_profile({(1,2,1),(1,8,1)},np.zeros((4,4),int))["1_to_3m"],1)
    def test_sightline_evidence_not_claimed_clear(self):
        g=np.zeros((64,64),int);mask=np.zeros_like(g,bool);mask[32,20]=True
        c={(30,2,32)}
        r=sightline_proxy(g,mask,c,set(),c)
        self.assertGreater(r["candidate_hit_rays"],0)
        self.assertEqual(r["top_only_missed_candidate_hit_rays"],r["candidate_hit_rays"])
        self.assertEqual(r["guided_missed_candidate_hit_rays"],0)
        self.assertFalse(r["real_visibility_validated"])
