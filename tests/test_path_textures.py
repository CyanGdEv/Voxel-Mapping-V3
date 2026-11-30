import unittest
import numpy as np
from voxel_mapper.path_textures import apply_palette_textures
class TextureTests(unittest.TestCase):
    def test_geometry_holes_barriers_and_labels_preserved(self):
        g=np.full((4,4),'old',object);labels=np.full((4,4),3);path=np.ones((4,4),bool);path[1,1]=False;barriers=np.zeros((4,4),bool);barriers[2,2]=True;h=np.zeros((4,4));old=labels.copy()
        r=apply_palette_textures(g,labels,path,h,barriers,{3:[('dark',1)]})
        self.assertEqual(r['blocks'][1,1],'old');self.assertEqual(r['blocks'][2,2],'old');np.testing.assert_array_equal(labels,old);np.testing.assert_array_equal(g,np.full((4,4),'old',object))
    def test_weathering_only_on_contact_and_same_level(self):
        labels=np.full((100,4),3);labels[:,2:]=4;path=np.ones_like(labels,bool);h=np.zeros_like(labels,float)
        palettes={3:[('asphalt',1)],4:[('stone',1)]};r=apply_palette_textures(np.full(labels.shape,'old'),labels,path,h,np.zeros_like(path),palettes)
        self.assertTrue(r['procedural_weathering'][:,1].any());self.assertFalse(r['procedural_weathering'][:,0].any())
        h[:,2:]=3;r=apply_palette_textures(np.full(labels.shape,'old'),labels,path,h,np.zeros_like(path),palettes);self.assertFalse(r['procedural_weathering'].any())
