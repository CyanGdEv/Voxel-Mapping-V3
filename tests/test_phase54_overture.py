import unittest
from unittest.mock import patch
from pathlib import Path
from voxel_mapper.extra_material_sources import duckdb_overture
class FallbackTests(unittest.TestCase):
    @patch('voxel_mapper.extra_material_sources.subprocess.run')
    def test_child_compiles_and_is_bounded(self,run):
        self.assertEqual(duckdb_overture((-2,52,-1,53),Path('unused.json')),'2026-11-18.0')
        args=run.call_args.args[0]
        compile(args[2],'<overture-child>','exec')
        self.assertEqual(run.call_args.kwargs['timeout'],180)
        self.assertIn('LIMIT 10001',args[2])
