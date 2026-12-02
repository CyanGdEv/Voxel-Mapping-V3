import json,tempfile,unittest
from pathlib import Path
import numpy as np
from tools.build_os_park import verify_os,LAYERS,path_audit
from tools.generate_surveyed_park import ID
from voxel_mapper.path_palette_recipes import RECIPES

class OSExportTests(unittest.TestCase):
    def test_missing_or_partial_os_fails(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);bounds=[0,0,16,16]
            with self.assertRaises(FileNotFoundError):verify_os(p,bounds)
            (p/"acquisition-report.json").write_text(json.dumps({"bbox_bng":bounds,"layers":[{"type":LAYERS[0],"complete":True}]}))
            with self.assertRaisesRegex(ValueError,"Complete OS"):verify_os(p,bounds)
    def test_exact_path_mask_and_overwritten_material(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);packed=p/"packed";packed.mkdir();root=p/"os";root.mkdir()
            poly={"type":"Polygon","coordinates":[[[1,14],[4,14],[4,15],[1,15],[1,14]]]}
            (root/(LAYERS[0]+".geojson")).write_text(json.dumps({"features":[{"geometry":poly,"properties":{"TOID":"a","DescriptiveGroup":"Path"}}]}))
            (packed/"park.json").write_text(json.dumps({"geometry_source":"OS MasterMap Topography","shape":[16,16],"grid_transform":[1,0,0,0,-1,16],"counts":{"wall_columns":1,"roof_cells":1}}))
            classes=np.zeros((16,16),np.uint8);classes[1,1:4]=4
            material=np.full((16,16),ID["grass_block"],np.uint16);material[1,1:4]=ID[RECIPES[4][0][0]]
            np.savez_compressed(packed/"park.npz",surface_classes=classes,ground_material=material)
            self.assertEqual(path_audit(packed,p)["expected_os_paving_cells"],3)
            material[1,2]=ID["grass_block"];np.savez_compressed(packed/"park.npz",surface_classes=classes,ground_material=material)
            with self.assertRaisesRegex(ValueError,"overwritten"):path_audit(packed,p)
            classes[1,2]=0;np.savez_compressed(packed/"park.npz",surface_classes=classes,ground_material=material)
            with self.assertRaisesRegex(ValueError,"coverage mismatch"):path_audit(packed,p)
