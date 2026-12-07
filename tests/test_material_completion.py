import unittest
import numpy as np
from voxel_mapper.material_completion import complete
class CompletionTests(unittest.TestCase):
    def test_geometry_distance_and_all_palettes(self):
        ids=np.ones((9,12),np.int32);ids[:,7:]=2;ids[4,:7]=0;ids[0,1]=0
        paths=ids>0;blocked=np.zeros_like(paths);blocked[1,2]=True
        labels=np.zeros(ids.shape,np.uint8);labels[1,1]=9;labels[5,0]=30
        out,d,t,r=complete(labels,ids,paths,blocked,max_distance=3)
        self.assertEqual(out[1,0],9);self.assertEqual(out[5,2],30)
        self.assertFalse(out[:,7:].any());self.assertFalse(out[4,:7].any())
        self.assertEqual(out[1,2],0);self.assertEqual(out[5,4],0)
        self.assertEqual(d[5,2],2);self.assertEqual(d[5,4],255)
        self.assertEqual(out[5,0],30)
    def test_competing_materials_abstain_at_equal_distance(self):
        ids=np.ones((1,7),np.int32);paths=ids>0
        labels=np.array([[1,0,0,0,0,0,5]],np.uint8)
        out,d,t,r=complete(labels,ids,paths,~paths,max_distance=6)
        np.testing.assert_array_equal(out,[[1,1,1,0,5,5,5]])
        self.assertTrue(t[0,3]);self.assertEqual(r["filled_cells"],4)
    def test_no_seed_no_invention(self):
        ids=np.ones((8,8),np.int32);labels=np.zeros_like(ids,dtype=np.uint8)
        out,_,_,r=complete(labels,ids,ids>0,ids==0)
        self.assertFalse(out.any());self.assertEqual(r["filled_cells"],0)
