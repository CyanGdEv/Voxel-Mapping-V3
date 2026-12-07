import unittest
import numpy as np
from tools.train_matched_material_pilot import extract_pair
class MatchedPairTests(unittest.TestCase):
    def test_pixels_come_from_original_and_old_digits_are_excluded(self):
        clean=np.full((100,100,3),140,np.uint8);clean[30:33,30:33]=[240,20,20];annotated=clean.astype(float);color=np.array([232,54,48]);annotated[10:75,10:85]=.57*annotated[10:75,10:85]+.43*color
        rgb,labels,report=extract_pair(annotated.astype(np.uint8),clean,np.eye(3),[(1,color)])
        np.testing.assert_equal(rgb,clean);self.assertEqual(labels[50,50],1);self.assertEqual(labels[31,31],255);self.assertEqual(labels[90,50],255)
        self.assertAlmostEqual(report[0]['median_overlay_alpha'],.43,places=2)
    def test_singular_transform_is_rejected(self):
        with self.assertRaises(ValueError):extract_pair(np.zeros((10,10,3),np.uint8),np.zeros((10,10,3),np.uint8),np.zeros((3,3)),[])
