import unittest
from collections import Counter
from voxel_mapper.retaining_walls import wall_block,wall_levels,PALETTE
class WallTests(unittest.TestCase):
    def test_pattern_is_stable_and_weights_normalised(self):
        self.assertEqual(sum(w for _,w in PALETTE),100)
        a=Counter(wall_block(x,y,-x)for x in range(-1000,1000)for y in range(3))
        self.assertEqual(set(a),{n for n,_ in PALETTE})
        for n,w in PALETTE:self.assertLess(abs(a[n]/6000-w/100),.025)
        self.assertEqual(wall_block(-3,5,17),wall_block(-3,5,17))
    def test_height_and_unknown_classification(self):
        self.assertEqual(wall_levels(70,73),wall_levels(73,70))
        self.assertIsNone(wall_levels(70,70));self.assertIsNone(wall_levels(70,80))
        self.assertEqual(wall_levels(70,70,explicit_retaining=True)['top'],72)

class SlabTests(unittest.TestCase):
    def test_caps_use_supported_variants_and_only_half_height(self):
        from voxel_mapper.retaining_walls import cap_slab
        self.assertEqual(cap_slab('cracked_stone_bricks',.25),'stone_brick_slab')
        self.assertEqual(cap_slab('mossy_stone_bricks',.49),'mossy_stone_brick_slab')
        self.assertIsNone(cap_slab('stone',.5))
        with self.assertRaises(ValueError):cap_slab('stone',1)
