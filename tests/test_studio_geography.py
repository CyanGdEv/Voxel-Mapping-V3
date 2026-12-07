import unittest
from unittest.mock import patch
from studio.geography import validate_bounds, estimate, plan, provider_config

class TestGeography(unittest.TestCase):
    def test_invalid_bounds(self):
        for b in (None, [], [0,0,0,1], [179,0,-179,1], [0,0,float("nan"),1], [False,0,1,1]):
            with self.subTest(b=b):
                with self.assertRaises(ValueError):
                    validate_bounds(b)
    def test_area_cap(self):
        self.assertFalse(estimate([-2,52,-1,53])["within_area_budget"])
        self.assertEqual(plan([-2,52,-1,53])["status"],"rejected")
    def test_small_area(self):
        self.assertTrue(estimate([-1.89,52.98,-1.88,52.99])["within_area_budget"])
    def test_outside_region(self):
        self.assertEqual(plan([1,45,1.001,45.001])["status"],"rejected")
    def test_provider_opt_in(self):
        with patch.dict("os.environ",{},clear=True):
            self.assertEqual(provider_config()["tile_url"],"")
            self.assertFalse(provider_config()["search_enabled"])
        with patch.dict("os.environ",{"VOXEL_STUDIO_TILE_URL":"https://example.org/{z}/{x}/{y}.png"},clear=True):
            self.assertEqual(provider_config()["tile_url"],"")
        with patch.dict("os.environ",{"VOXEL_STUDIO_TILE_URL":"https://example.org/{z}/{x}/{y}.png","VOXEL_STUDIO_MAP_ATTRIBUTION":"Test attribution"},clear=True):
            self.assertTrue(provider_config()["tile_url"])
