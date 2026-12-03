import tempfile
import unittest
from pathlib import Path
from voxel_mapper.studio.regional_benchmark import fixture,planning_scales
from voxel_mapper.studio.seam_audit import audit

class BenchmarkTests(unittest.TestCase):
    def test_synthetic_fixture_seam_parity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            plan,packs,p=fixture(root/"fixture",64,32,16)
            self.assertEqual(p["chunks"],16)
            report=audit(plan,packs,workers=2,temp_root=root)
            self.assertTrue(report["passed"])
            self.assertGreater(report["overlap_chunk_comparisons"],0)
    def test_planning_not_generation(self):
        rows=planning_scales()
        self.assertEqual(rows[2]["chunks"],390625)
        self.assertEqual(rows[2]["area_m2"],100000000)
        self.assertFalse(any(r["generated"] for r in rows))
