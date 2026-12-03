import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
import numpy as np
from voxel_mapper.studio.large_world import partition
from voxel_mapper.studio.regional_world import coordinates,check_overlap,read_plan,assemble
from voxel_mapper.public_evidence import sha

class RegionTests(unittest.TestCase):
    def test_overlap_gate(self):
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE chunks(x INTEGER,z INTEGER,digest TEXT,owner INTEGER,PRIMARY KEY(x,z))")
            check_overlap(db,0,0,"a",False);check_overlap(db,0,0,"a",True)
            with self.assertRaisesRegex(ValueError,"overlap differs"):check_overlap(db,0,0,"b",False)
            with self.assertRaisesRegex(ValueError,"Duplicate"):check_overlap(db,0,0,"a",True)
    def test_global_core_ownership(self):
        p=partition([0,0,64,48],32,16)
        owned=[(x,z) for r in p["regions"] for x,z,_,_,own in coordinates(p,r) if own]
        self.assertEqual(len(owned),12);self.assertEqual(len(set(owned)),12)
    def test_plan_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=partition([0,0,32,32],16,16);path=Path(tmp)/"plan.json"
            path.write_text(json.dumps(p));self.assertEqual(read_plan(path),p)
            p["chunks"]=99;path.write_text(json.dumps(p))
            with self.assertRaises(ValueError):read_plan(path)
    def test_native_synthetic_resume(self):
        try:
            from voxel_mapper.studio.bedrock_storage import available
            from tools.generate_surveyed_park import NAMES,ID
        except ImportError as exc:self.skipTest(str(exc))
        if not available():self.skipTest("Optional native storage unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);packs=root/"packs";packs.mkdir()
            p=partition([400000,340000,400064,340032],32,16)
            plan=root/"plan.json";plan.write_text(json.dumps(p))
            for r in p["regions"]:
                folder=packs/r["id"];folder.mkdir()
                w,s,e,n=r["context_bounds_bng"];shape=(n-s,e-w)
                blank=np.full(shape,-32768,np.int16);ground=np.full(shape,32,np.int16)
                arrays={"ground_y":ground,"ground_material":np.full(shape,ID["stone"],np.uint16),
                        "roof_y":blank,"wall_top":blank,"boundary_top":blank,"canopy_y":blank,"trunk_top":blank,
                        "step_slabs":np.zeros(shape,bool),"lowcover":np.zeros(shape,np.uint16),
                        "seam_low":blank,"roof_half":np.zeros(shape,bool)}
                np.savez(folder/"park.npz",**arrays)
                cw,cs,ce,cn=r["core_bounds_bng"]
                meta={"bounds_bng":[w,s,e,n],"shape":list(shape),"grid_transform":[1,0,w,0,-1,n],"crs":"EPSG:27700",
                      "native_palette":NAMES,"vertical_offset_m":-32,"ground_base_y":20,"spawn_xyz":[cw-w+1,35,n-cn+1],
                      "payload_sha256":sha(folder/"park.npz")}
                (folder/"park.json").write_text(json.dumps(meta))
            def stop(event):
                if event["stage"]=="region_verified":raise RuntimeError("synthetic interruption")
            with self.assertRaisesRegex(RuntimeError,"synthetic interruption"):
                assemble(plan,packs,root/"work",root/"world.mcworld",progress=stop)
            self.assertFalse((root/"world.mcworld").exists())
            events=[]
            report=assemble(plan,packs,root/"work",root/"world.mcworld",progress=events.append)
            self.assertEqual(events[0]["stage"],"resumed")
            self.assertEqual(report["chunks"],8)
            self.assertEqual(report["full_volume_voxels_checked"],8*16*384*16)
            self.assertTrue(report["archive_roundtrip_passed"])
