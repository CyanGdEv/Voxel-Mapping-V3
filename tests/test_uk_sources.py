import unittest

import numpy as np
from affine import Affine
from shapely.geometry import box, mapping

from voxel_mapper.uk_sources import Raster, merge_buildings, osm_height_from_levels


def building(geometry, **properties):
    return {"type": "Feature", "geometry": mapping(geometry), "properties": {"kind": "building", "source_id": "osm", **properties}}


class UkSourceTests(unittest.TestCase):
    def test_merge_fills_height_and_adds_missing_footprints(self):
        collection = {"features": [building(box(0, 0, 10, 10)), building(box(20, 0, 30, 10), height_m=5)]}
        candidates = [
            {"id": "a", "geometry": mapping(box(1, 1, 10, 10)), "properties": {"height": 7}},
            {"id": "b", "geometry": mapping(box(21, 1, 30, 10)), "properties": {"height": 99}},
            {"id": "c", "geometry": mapping(box(50, 0, 60, 10)), "properties": {"num_floors": 2}},
        ]
        stats = merge_buildings(collection, candidates, "overture", lambda p: p.get("height") or (p.get("num_floors") or 0) * 3.2 or None)
        self.assertEqual(stats, {"heights_filled": 1, "features_added": 1})
        self.assertEqual(collection["features"][0]["properties"]["height_m"], 7)
        self.assertEqual(collection["features"][1]["properties"]["height_m"], 5)
        self.assertAlmostEqual(collection["features"][2]["properties"]["height_m"], 6.4)

    def test_levels_height(self):
        self.assertAlmostEqual(osm_height_from_levels({"building:levels": "3"}), 9.6)
        self.assertIsNone(osm_height_from_levels({"building:levels": "x"}))

    def test_raster_samples_footprint_and_masks_nodata(self):
        raster = Raster(np.array([[1, 2], [3, -9999]], dtype=float), Affine(1, 0, 0, 0, -1, 2), -9999)
        index, mask = raster.values(box(0, 0, 2, 2))
        values = raster.array[index][mask]
        self.assertEqual(sorted(values[np.isfinite(values)]), [1, 2, 3])


if __name__ == "__main__":
    unittest.main()
