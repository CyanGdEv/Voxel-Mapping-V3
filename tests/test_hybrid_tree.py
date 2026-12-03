import unittest
from voxel_mapper.hybrid_tree import generate
from voxel_mapper.metric_forest import connected_to_root
from tools.preview_hybrid_trees import SPECS
class HybridTreesTests(unittest.TestCase):
    def test_twenty_hybrid_shapes(self):
        for i,(family,h,w) in enumerate(SPECS):
            with self.subTest(i=i,family=family):
                b,r=generate(family,h,w,7310+i)
                self.assertTrue(b,r)
                self.assertEqual(r["height_actual"],h)
                self.assertLessEqual(r["width_actual"],w)
                self.assertEqual(b,connected_to_root(b,(0,0,0)))
                self.assertGreater(r["log_blocks"],0);self.assertGreater(r["fence_blocks"],0);self.assertGreater(r["slab_blocks"],0)
                self.assertTrue(r["shape_quality"]["plausible"])
    def test_repeatable_but_seed_varies(self):
        b,_=generate("broadleaf",14,13,1)
        self.assertEqual(b,generate("broadleaf",14,13,1)[0])
        self.assertNotEqual(b,generate("broadleaf",14,13,2)[0])
    def test_allowed_envelope_never_exceeded(self):
        b,r=generate("conifer",16,9,9,allowed=lambda p:p[0]<=2)
        self.assertTrue(b,r);self.assertTrue(all(x<=2 for x,y,z in b))
