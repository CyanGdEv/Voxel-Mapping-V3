import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
from voxel_mapper.studio.seam_audit import compare_chunk,normalise,audit,pairs
from voxel_mapper.studio.large_world import partition
from voxel_mapper.studio.regional_patterns import POLICY
from voxel_mapper.public_evidence import sha
from tools.generate_surveyed_park import NAMES,ID

class SeamTests(unittest.TestCase):
    def test_air_material_height_categories(self):
        a=np.zeros((16,384,16),np.uint16);b=a.copy()
        a[0,96,0]=ID["stone"];b[0,96,0]=ID["grass_block"]
        a[1,96,0]=ID["stone"];b[1,97,0]=ID["stone"]
        r=compare_chunk(a,b,2,3,NAMES)
        self.assertEqual(r["different_voxels"],3)
        self.assertEqual((r["left_only"],r["right_only"],r["material_differences"]),(1,1,1))
        self.assertEqual(r["surface_height_columns"],1)
        self.assertEqual(r["max_height_delta"],1)
        self.assertIn({"world_xyz":[32,32,48],"left":"stone","right":"grass_block"},r["examples"])
    def test_registered_regional_overlap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);packs=root/"packs";packs.mkdir()
            plan=partition([400000,340000,400064,340032],32,16)
            path=root/"plan.json";path.write_text(json.dumps(plan))
            self.assertEqual(len(list(pairs(plan["regions"]))),1)
            for r in plan["regions"]:
                folder=packs/r["id"];folder.mkdir()
                w,s,e,n=r["context_bounds_bng"];shape=(n-s,e-w)
                blank=np.full(shape,-32768,np.int16)
                a={k:blank.copy() for k in ("roof_y","wall_top","seam_low","canopy_y","trunk_top")}
                a.update(ground_y=np.full(shape,32,np.int16),ground_material=np.full(shape,ID["stone"],np.uint16),
                         boundary_top=np.full(shape,36,np.int16),roof_half=np.zeros(shape,bool),
                         step_slabs=np.zeros(shape,bool),lowcover=np.zeros(shape,np.uint16))
                np.savez(folder/"park.npz",**a)
                m={"bounds_bng":[w,s,e,n],"shape":list(shape),"grid_transform":[1,0,w,0,-1,n],"crs":"EPSG:27700",
                   "native_palette":NAMES,"vertical_offset_m":-32,"ground_base_y":20,
                   "regional_pattern_policy":POLICY,"regional_pattern_origin":[w,-n],"payload_sha256":sha(folder/"park.npz")}
                (folder/"park.json").write_text(json.dumps(m))
            same=audit(path,packs,workers=2,temp_root=root)
            self.assertTrue(same["passed"]);self.assertEqual(same["overlap_chunk_comparisons"],4)
            folder=packs/plan["regions"][1]["id"]
            with np.load(folder/"park.npz",allow_pickle=False) as data:a=dict(data)
            a["ground_material"][0,0]=ID["grass_block"];np.savez(folder/"park.npz",**a)
            m=json.loads((folder/"park.json").read_text());m["payload_sha256"]=sha(folder/"park.npz")
            (folder/"park.json").write_text(json.dumps(m))
            different=audit(path,packs,workers=2,temp_root=root)
            self.assertFalse(different["passed"])
            self.assertEqual(different["different_voxels"],1)
            self.assertEqual(different["material_differences"],1)
            self.assertEqual(different["surface_height_columns"],0)
