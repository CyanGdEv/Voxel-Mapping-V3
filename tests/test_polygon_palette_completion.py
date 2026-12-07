import unittest
import numpy as np
from voxel_mapper.polygon_palette_completion import complete_polygon_palette
class PolygonCompletionTests(unittest.TestCase):
    def test_nearest_fill_stays_in_polygon_and_keeps_hole(self):
        ids=np.array([[1,1,0,2],[1,0,0,2],[1,1,1,2]]);labels=np.full(ids.shape,255,np.uint8);labels[0,0]=1
        r=complete_polygon_palette(labels,ids)
        self.assertEqual(r['resolved_labels'][2,2],1);self.assertEqual(r['resolved_labels'][1,1],255);self.assertTrue(np.all(r['resolved_labels'][:,3]==255));self.assertEqual(labels[2,2],255)
    def test_connected_hidden_stone_asphalt_becomes_weathered(self):
        ids=np.array([[1,2,2,3]]);labels=np.array([[3,255,255,4]],np.uint8)
        r=complete_polygon_palette(labels,ids,connections=[(1,2),(2,3)])
        np.testing.assert_equal(r['render_groups'][0,1:3],[5,5]);self.assertTrue(np.all(r['provenance'][0,1:3]==3))
    def test_occluded_observations_not_treated_as_visible_support(self):
        r=complete_polygon_palette(np.array([[1,3]],np.uint8),np.ones((1,2),int),occluded=np.array([[False,True]]))
        np.testing.assert_equal(r['resolved_labels'],[[1,1]])

    def test_weathered_group_uses_render_recipe_without_changing_evidence(self):
        from voxel_mapper.path_palette_recipes import rendering_palettes,WEATHERED_ASPHALT
        from voxel_mapper.path_textures import apply_palette_textures
        labels=np.array([[5]],np.uint8);result=apply_palette_textures(np.array([['old']]),labels,np.ones((1,1),bool),np.zeros((1,1)),np.zeros((1,1),bool),rendering_palettes())
        self.assertIn(result['blocks'][0,0],[name for name,_ in WEATHERED_ASPHALT]);self.assertTrue(result['procedural_weathering'][0,0]);self.assertEqual(labels[0,0],5)
