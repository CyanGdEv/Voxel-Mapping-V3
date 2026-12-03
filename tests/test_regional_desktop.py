import unittest
from voxel_mapper.studio.large_world import partition
from voxel_mapper.studio.regional_desktop import validate_plan

class RegionalDesktopTests(unittest.TestCase):
    def test_initial_validated_envelope(self):
        self.assertEqual(validate_plan(partition([400000,340000,402000,342000]))["chunks"],15625)
        self.assertEqual(validate_plan(partition([400000,340000,405008,345008]))["chunks"],97969)
        with self.assertRaisesRegex(ValueError,"25.08"):
            validate_plan(partition([400000,340000,406000,346000]))
        with self.assertRaisesRegex(ValueError,"overlap"):
            validate_plan(partition([400000,340000,400064,340064],32,0))
