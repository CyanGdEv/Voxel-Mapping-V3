import unittest
import numpy as np
from studio.world_preview import sample_blocks

class TestPreview(unittest.TestCase):
    def test_exact_sample_and_hidden_backing(self):
        def compose(a,cx,cz,base):
            v=np.ones((16,4,16),dtype=np.uint16)
            v[:,3,:]=2
            return v,0
        m={"shape":[16,32],"native_palette":["air","stone","grass"],"ground_base_y":0}
        p=sample_blocks({},m,compose)
        self.assertEqual(p["sample_chunks"],2)
        self.assertEqual(p["sample_non_air_blocks"],32*16*4)
        self.assertEqual(p["rendered_blocks"],32*16+3*(32*16-30*14))
        self.assertEqual(len({tuple(b[:3]) for b in p["blocks"]}),p["rendered_blocks"])
        self.assertTrue(all(b[3]==(2 if b[1]==3 else 1) for b in p["blocks"]))
        self.assertEqual(p["blocks"],sorted(p["blocks"],key=lambda b:(b[1],b[0]+b[2],b[0])))
    def test_crop_to_budget(self):
        def compose(a,cx,cz,base):return np.ones((16,1,16),np.uint16),0
        m={"shape":[96,96],"native_palette":["air","stone"],"ground_base_y":0}
        p=sample_blocks({},m,compose,max_instances=1100)
        self.assertEqual(p["sample_chunks"],4)
        self.assertEqual(p["rendered_blocks"],1024)
        self.assertEqual(p["origin"],[32,0,32])
    def test_bad_volume(self):
        m={"shape":[16,16],"native_palette":["air","stone"],"ground_base_y":0}
        with self.assertRaises(ValueError):
            sample_blocks({},m,lambda *a:(np.full((16,1,16),2,np.uint16),0))
    def test_budget_failure(self):
        m={"shape":[16,16],"native_palette":["air","stone"],"ground_base_y":0}
        with self.assertRaises(ValueError):
            sample_blocks({},m,lambda *a:(np.ones((16,1,16),np.uint16),0),max_instances=10)
