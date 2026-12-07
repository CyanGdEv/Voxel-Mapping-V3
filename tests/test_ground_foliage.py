import unittest
import numpy as np
from tools.ground_foliage_preview import eligible_ground_cells
class GroundCoverTests(unittest.TestCase):
    def test_paving_water_unmapped_and_protected_never_receive_cover(self):
        ground=np.array([[1,6,13],[1,1,1]]);wood=np.array([[1,1,1],[0,1,1]]);lawn=np.zeros((2,3),bool);protect=np.array([[0,0,0],[0,1,0]])
        np.testing.assert_array_equal(eligible_ground_cells(ground,wood,lawn,protect),[[1,0,0],[0,0,1]])
    def test_mask_misalignment_rejected(self):
        with self.assertRaises(ValueError):eligible_ground_cells(np.ones((2,2)),np.ones((3,3)),np.ones((2,2)),np.zeros((2,2)))
