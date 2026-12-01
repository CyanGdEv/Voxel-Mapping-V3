import unittest
import numpy as np
from voxel_mapper.feature_continuity import ring_height_profile,bounded_roof_holes,boundary_column_levels
class FeatureContinuityTests(unittest.TestCase):
    def test_closed_ring_seam_and_long_unsupported_gap(self):
        out=ring_height_profile([0,5,25],[2,8,38],[10,11,10],40,edge_distance=0)
        self.assertAlmostEqual(out[0],10)
        self.assertAlmostEqual(out[1],10.5)
        self.assertTrue(np.isnan(out[2]))
    def test_roof_hole_filled_but_courtyard_and_open_edge_not_closed(self):
        mask=np.ones((12,12),bool);mask[7:9,7:9]=False
        support=mask.copy();support[3,3]=False;support[0,4]=False;support[6,7]=False
        heights=np.ones((12,12))*10
        filled=bounded_roof_holes(mask,support,heights)
        self.assertIn((3,3),filled);self.assertNotIn((4,0),filled)
        self.assertNotIn((7,6),filled);self.assertNotIn((7,7),filled)
    def test_inconsistent_roof_not_bridged(self):
        mask=np.ones((9,9),bool);support=mask.copy();support[4,4]=False
        height=np.ones((9,9))*10;height[3,:]=17
        self.assertFalse(bounded_roof_holes(mask,support,height))

    def test_sloping_boundary_connects_without_filling_path_crossing(self):
        ground=np.array([[10,12,13]])
        cells={(0,0),(1,0),(2,0)};blocked=np.array([[False,False,True]])
        self.assertEqual(list(boundary_column_levels(0,0,cells,ground,blocked)),[11,12,13])
        self.assertEqual(list(boundary_column_levels(1,0,cells,ground,blocked)),[13])
        self.assertEqual(list(boundary_column_levels(2,0,cells,ground,blocked)),[])
