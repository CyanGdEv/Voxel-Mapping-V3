import unittest
from tools.reconstruct_os_buildings import roof_piece
class RoofGeometryTests(unittest.TestCase):
    def test_half_metre_quantisation_keeps_surface_within_quarter_metre(self):
        for height in [-20.7,0.1,78.34,78.5,79.,130.9]:
            y,name=roof_piece(height);surface=y+(.5 if name.endswith('_slab')else 1)
            self.assertLessEqual(abs(surface-height),.2500001)
    def test_actual_wool_slab_and_full_roof(self):
        self.assertEqual(roof_piece(78.5),(78,'white_wool_slab'))
        self.assertEqual(roof_piece(79.),(78,'white_wool'))
        with self.assertRaises(ValueError):roof_piece(float('nan'))

class RoofGapTests(unittest.TestCase):
    def test_enclosed_planar_gap_fills_without_extrapolating_edges(self):
        import numpy as np
        from tools.reconstruct_os_buildings import supported_roof_gaps
        xy=np.array([[0,0],[2,0],[0,2],[2,2],[1,1],[4,1]])
        heights=np.array([10.,10.,10.,10.,np.nan,np.nan]);valid=np.array([1,1,1,1,0,0],bool)
        out,filled=supported_roof_gaps(xy,heights,valid)
        self.assertTrue(filled[4]);self.assertAlmostEqual(out[4],10)
        self.assertFalse(filled[5]);np.testing.assert_array_equal(out[:4],heights[:4])
    def test_conflicting_surface_does_not_fill(self):
        import numpy as np
        from tools.reconstruct_os_buildings import supported_roof_gaps
        _,filled=supported_roof_gaps([[0,0],[2,0],[0,2],[2,2],[1,1]],[10,10,10,14,np.nan],[1,1,1,1,0])
        self.assertFalse(filled[-1])

class ContinuousRoofTests(unittest.TestCase):
    def test_small_roof_edge_extends_only_from_original_planar_support(self):
        import numpy as np
        from tools.reconstruct_os_buildings import complete_local_roof
        xy=np.array([[x,z]for z in range(3)for x in range(4)]+[[4,1],[10,1]],float)
        levels=np.array([10+.2*x for x,z in xy]);valid=np.ones(len(xy),bool);valid[-2:]=False;levels[-2:]=np.nan
        out,filled=complete_local_roof(xy,levels,valid)
        self.assertTrue(filled[-2]);self.assertAlmostEqual(out[-2],10.8)
        self.assertFalse(filled[-1]);np.testing.assert_array_equal(out[:-2],levels[:-2])
