import unittest
from tools.plan_building_foundations import foundation_levels
from voxel_mapper.raw_preview import height_indices
class FoundationsTests(unittest.TestCase):
    def test_rounded_surface_uses_actual_terrain_block(self):
        terrain=int(height_indices([100.2],98)[0])
        self.assertEqual(terrain,1);self.assertEqual(foundation_levels(terrain,3),[2])
    def test_existing_contact_and_large_gaps_not_filled(self):
        self.assertEqual(foundation_levels(10,11),[])
        self.assertEqual(foundation_levels(10,20),[])
        self.assertEqual(foundation_levels(10,14),[11,12,13])
