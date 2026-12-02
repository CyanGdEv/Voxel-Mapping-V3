import importlib.util,json,tempfile,unittest
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha
from tools.generate_surveyed_park import export,NAMES,ID
from tools.build_public_park import make_reference

@unittest.skipUnless(importlib.util.find_spec("amulet"),"optional native runtime")
class PublicParkNativeTests(unittest.TestCase):
    def test_new_reference_and_full_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);ref=make_reference(p/"reference")
            packed=p/"packed";packed.mkdir()
            a={k:np.full((16,16),-32768,np.int16) for k in ("roof_y","wall_top","seam_low","boundary_top","canopy_y","trunk_top")}
            a.update(ground_y=np.full((16,16),70,np.int16),ground_material=np.full((16,16),ID["grass_block"],np.uint16),
                roof_half=np.zeros((16,16),bool),step_slabs=np.zeros((16,16),bool),lowcover=np.zeros((16,16),np.uint16))
            np.savez_compressed(packed/"park.npz",**a)
            (packed/"park.json").write_text(json.dumps({"park":"Native smoke test","shape":[16,16],"ground_base_y":58,"spawn_xyz":[8,73,8],"native_palette":NAMES,"payload_sha256":sha(packed/"park.npz")}))
            out=export(packed,p/"smoke.mcworld",p/"world",ref,chunk_workers=1)
            self.assertEqual(out["chunks"],1);self.assertTrue(out["archive_roundtrip_passed"])
            parallel=export(packed,p/"parallel.mcworld",p/"parallel-world",ref,chunk_workers=4)
            from voxel_mapper.bedrock_patch import snapshot
            self.assertEqual(snapshot(p/"world"),snapshot(p/"parallel-world"))
            self.assertEqual(parallel["performance"]["composed_chunks"],1)
            warm=export(packed,p/"warm.mcworld",p/"warm-world",ref,prior_world=p/"smoke.mcworld",prior_report=p/"smoke.json")
            self.assertEqual(warm["incremental_chunks"]["reused_chunks"],1);self.assertTrue(warm["archive_roundtrip_passed"])
            a["ground_material"][0,0]=ID["stone"];np.savez_compressed(packed/"park.npz",**a)
            m=json.loads((packed/"park.json").read_text());m["payload_sha256"]=sha(packed/"park.npz");(packed/"park.json").write_text(json.dumps(m))
            changed=export(packed,p/"changed.mcworld",p/"changed-world",ref,prior_world=p/"smoke.mcworld",prior_report=p/"smoke.json")
            self.assertEqual(changed["incremental_chunks"]["encoded_chunks"],1);self.assertEqual(changed["incremental_chunks"]["reused_chunks"],0)
