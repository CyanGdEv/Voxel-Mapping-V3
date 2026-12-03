import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from voxel_mapper.studio.regional_prepare import worker_limit,source_inventory,prepare_one,offline_guard
from voxel_mapper.studio.large_world import partition
from voxel_mapper.public_evidence import sha

class PrepareTests(unittest.TestCase):
    def test_memory_budget(self):
        gib=1024**3
        self.assertEqual(worker_limit(memory=8*gib,cpus=8),2)
        self.assertEqual(worker_limit(2,memory=6*gib,cpus=8),1)
        self.assertEqual(worker_limit(memory=16*gib,cpus=2),1)
        with self.assertRaises(ValueError):worker_limit(memory=4*gib,cpus=8)
        with self.assertRaises(ValueError):worker_limit(True,memory=16*gib,cpus=8)
    def test_offline_guard(self):
        import requests,subprocess
        with offline_guard():
            with self.assertRaisesRegex(ValueError,"external I/O"):requests.get("https://example.invalid")
            with self.assertRaisesRegex(ValueError,"external I/O"):subprocess.Popen(["not-started"])
    def test_prepare_cache_and_changed_source(self):
        import numpy as np
        from tools.generate_surveyed_park import NAMES
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);sources=root/"sources";packs=root/"packs";packs.mkdir()
            r=partition([400000,340000,400032,340032],32,16)["regions"][0]
            folder=sources/r["id"];(folder/"os").mkdir(parents=True)
            for name in ("ea-dtm.tif","ea-dsm.tif","os/acquisition-report.json","os/Topography_TopographicArea.geojson","os/Topography_TopographicLine.geojson","os/Topography_TopographicPoint.geojson"):
                (folder/name).write_text("fixture")
            def fake(region,source,out):
                self.assertEqual(source_inventory(source),source_inventory(folder))
                packed=out/"packed";packed.mkdir(parents=True)
                np.savez(packed/"park.npz",ground_y=np.ones((32,32),np.int16))
                w,s,e,n=region["context_bounds_bng"]
                meta={"bounds_bng":[w,s,e,n],"shape":[n-s,e-w],"grid_transform":[1,0,w,0,-1,n],"crs":"EPSG:27700",
                      "native_palette":NAMES,"vertical_offset_m":-32,"ground_base_y":0,"payload_sha256":sha(packed/"park.npz")}
                (packed/"park.json").write_text(json.dumps(meta))
                return {"passed_upstream_inspection":True,"paving_audit":{}}
            with patch("voxel_mapper.studio.regional_prepare.run_phase55",side_effect=fake) as run:
                self.assertEqual(prepare_one(r,sources,packs)["status"],"prepared")
                self.assertEqual(prepare_one(r,sources,packs)["status"],"cache_hit")
                self.assertEqual(run.call_count,1)
                (folder/"ea-dtm.tif").write_text("changed")
                with self.assertRaisesRegex(ValueError,"Existing prepared region differs"):prepare_one(r,sources,packs)
    def test_missing_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):source_inventory(tmp)
