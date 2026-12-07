import unittest
from voxel_mapper.hybrid_tree import generate
from voxel_mapper.metric_forest import connected_to_root

class BranchLeafNoiseTests(unittest.TestCase):
    def test_noise_changes_foliage_not_skeleton_or_envelope(self):
        for family,h,w,seed in [("broadleaf",16,17,7316),("conifer",18,11,7326)]:
            with self.subTest(family=family):
                a,ar=generate(family,h,w,seed,leaf_noise=0)
                b,br=generate(family,h,w,seed)
                self.assertTrue(a and b,(ar,br))
                self.assertEqual({p:n for p,n in a.items() if not n.endswith("_leaves")},{p:n for p,n in b.items() if not n.endswith("_leaves")})
                self.assertNotEqual(set(a),set(b))
                self.assertEqual(br["height_actual"],h)
                self.assertLessEqual(br["width_actual"],w)
                self.assertEqual(b,connected_to_root(b,(0,0,0)))
                self.assertGreater(br["shape_quality"]["leaf_blocks"],.85*ar["shape_quality"]["leaf_blocks"])
                self.assertLess(br["shape_quality"]["leaf_blocks"],1.15*ar["shape_quality"]["leaf_blocks"])
                self.assertEqual(b,generate(family,h,w,seed)[0])
    def test_noise_cannot_escape_measured_mask(self):
        b,r=generate("conifer",16,9,9,allowed=lambda p:p[0]<=2)
        self.assertTrue(b,r);self.assertTrue(all(x<=2 for x,y,z in b))
    def test_strength_is_bounded(self):
        with self.assertRaises(ValueError):generate("broadleaf",12,11,1,leaf_noise=.8)
