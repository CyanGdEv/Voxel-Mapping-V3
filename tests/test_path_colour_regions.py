import unittest
import numpy as np
from voxel_mapper.path_colour_regions import rgb_to_lab,colour_regions
class RegionTests(unittest.TestCase):
    def test_lab_reference_black_white(self):
        np.testing.assert_allclose(rgb_to_lab([[0,0,0],[255,255,255]])[:,0],[0,100],atol=.001)
    def test_equal_brightness_different_chroma_remains_distinct(self):
        rgb=np.array([[170,80,65],[170,80,65],[65,130,70],[65,130,70]])
        a,c=colour_regions(rgb,2);self.assertEqual(a[0],a[1]);self.assertNotEqual(a[0],a[2])
        perm=[2,0,3,1];b,_=colour_regions(rgb[perm],2);np.testing.assert_array_equal(b,a[perm])
    def test_invalid_rgb_rejected(self):
        for rgb in [[],[[float('nan'),0,0]],[[256,0,0]]]:
            with self.assertRaises(ValueError):colour_regions(rgb)
