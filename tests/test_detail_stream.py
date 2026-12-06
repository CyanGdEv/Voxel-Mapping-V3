import unittest
import numpy as np
from voxel_mapper.studio.detail_stream import with_halo

class DetailStreamTests(unittest.TestCase):
    def test_halo_registration(self):
        def get(x,z):return np.full((16,384,16),1+x+z*3,dtype="<u2")
        a=with_halo(get,1,1,3,3)
        self.assertEqual(a.shape,(18,384,18))
        self.assertTrue((a[1:17,:,1:17]==5).all())
        self.assertTrue((a[0,:,1:17]==4).all())
        self.assertTrue((a[17,:,1:17]==6).all())
        self.assertTrue((a[1:17,:,0]==2).all())
        self.assertTrue((a[1:17,:,17]==8).all())
        self.assertFalse(with_halo(get,0,0,3,3)[0].any())
        with self.assertRaises(ValueError):with_halo(get,-1,0,3,3)
