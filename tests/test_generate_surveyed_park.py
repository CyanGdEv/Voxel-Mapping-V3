import unittest
import numpy as np
from tools.generate_surveyed_park import quantized_roof,chunk_volume,ID
class SurveyedParkTests(unittest.TestCase):
    def test_roof_half_block_geometry_matches_full_block_top_convention(self):
        y,half=quantized_roof([80,80.5,81])
        np.testing.assert_equal(y,[79,80,80]);np.testing.assert_equal(half,[False,True,False])
    def test_complete_walls_roofs_and_vegetation_precedence(self):
        shape=(16,16)
        a={k:np.full(shape,-32768,np.int16) for k in ('roof_y','wall_top','seam_low','boundary_top','canopy_y','trunk_top')}
        a.update(ground_y=np.full(shape,70,np.int16),ground_material=np.full(shape,ID['grass_block'],np.uint8),roof_half=np.zeros(shape,bool),step_slabs=np.zeros(shape,bool),lowcover=np.zeros(shape,np.uint8))
        a['roof_y'][3,4]=80;a['roof_half'][3,4]=True;a['wall_top'][3,4]=80;a['seam_low'][3,4]=79;a['canopy_y'][3,4]=80
        a['step_slabs'][5,5]=True;a['canopy_y'][5,5]=72
        volume,start=chunk_volume(a,0,0,58)
        self.assertTrue(np.all(volume[4,71-start:79-start,3]==ID['gray_wool']))
        self.assertEqual(volume[4,79-start,3],ID['white_wool']);self.assertEqual(volume[4,80-start,3],ID['white_wool_slab'])
        self.assertEqual(volume[5,71-start,5],ID['normal_stone_slab'])
        self.assertEqual(volume[0,70-start,0],ID['grass_block'])
        self.assertEqual(volume[0,71-start,0],ID['air'])
