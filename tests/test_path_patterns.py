import unittest
from voxel_mapper.ground_surface import path_pattern_block,PATH_PATTERNS

class PathPatternTests(unittest.TestCase):
    def test_render_order_and_chunk_boundaries_do_not_change_world_pattern(self):
        positions=[(x,z)for x in range(-18,19)for z in range(-2,3)]
        for style in ['brick','asphalt','stone']:
            a={p:path_pattern_block(style,*p,seed=7)['block']for p in positions}
            b={p:path_pattern_block(style,*p,seed=7)['block']for p in reversed(positions)}
            self.assertEqual(a,b);self.assertEqual(set(a.values()),{block for block,_ in PATH_PATTERNS[style]})
    def test_boardwalk_strips_follow_direction_without_random_species_noise(self):
        self.assertEqual(path_pattern_block('boardwalk',8,3)['block'],'minecraft:spruce_planks')
        self.assertEqual(path_pattern_block('boardwalk',8,3,direction='z')['block'],'minecraft:oak_planks')
        self.assertEqual(path_pattern_block('boardwalk',-8,3)['block'],'minecraft:spruce_planks')
    def test_unknown_is_not_promoted_to_a_stone_material_label(self):
        result=path_pattern_block('unknown',12,4)
        self.assertEqual(result['material_label'],'unknown');self.assertEqual(result['pattern'],'stone');self.assertTrue(result['fallback_style'])
        self.assertEqual(path_pattern_block('brick_paving',12,4)['pattern'],'brick')
        with self.assertRaises(ValueError):path_pattern_block('brick',.5,1)
