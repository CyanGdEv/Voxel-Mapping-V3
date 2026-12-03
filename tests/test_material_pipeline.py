import json,tempfile,unittest
from pathlib import Path
import numpy as np
from shapely.geometry import box,mapping
from affine import Affine
from rasterio.features import rasterize
from voxel_mapper.surface_palettes import PALETTES,LABELS,apply
from voxel_mapper.material_pipeline import resolve,extract_terms
from voxel_mapper.public_evidence import sha
from tools.generate_surveyed_park import ID
class MaterialTests(unittest.TestCase):
    def test_palettes(self):
        self.assertEqual(len(PALETTES),30)
        for code,r in PALETTES.items():
            self.assertAlmostEqual(sum(w for n,w in r),100)
            self.assertTrue(all(n in ID and w>0 for n,w in r))
        labels=np.full((10,10),9,np.uint8);r=np.arange(100).reshape(10,10);out=np.zeros_like(labels)
        apply(out,labels,r,ID);self.assertEqual(int((out==ID["sandstone"]).sum()),35)
    def test_documents_not_labels(self):
        self.assertEqual(extract_terms("<script>concrete</script><p>Tarmac and block paving</p>"),["asphalt","block_paving"])
    def test_scoped_area_reviewed_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            source=Path(d);root=source/"materials";root.mkdir()
            def f(g,p,id="way/1"):return {"type":"Feature","id":id,"geometry":mapping(g),"properties":p}
            data={"features":[f(box(1,1,6,6),{"surface":"asphalt","explicit_area":True}),f(box(5,5,8,8),{"surface":"gravel","explicit_area":True},"way/2"),f(box(8,8,10,10),{"surface":"brick","explicit_area":True},"way/3")]}
            path=root/"osm-surfaces.geojson";path.write_text(json.dumps(data));(root/"osm-surfaces-receipt.json").write_text(json.dumps({"status":"available","sha256":sha(path)}))
            paths=np.ones((16,16),bool);paths[2,2]=False
            def cells(g,touched=False):return np.where(rasterize([(mapping(g),1)],out_shape=paths.shape,transform=Affine.identity(),all_touched=touched).astype(bool))
            labels,r=resolve(source,[],{},cells,paths)
            self.assertEqual(labels[3,3],3);self.assertEqual(labels[2,2],0);self.assertEqual(labels[5,5],0);self.assertEqual(labels[6,6],7);self.assertEqual(labels[9,9],0)
            reviewed=f(box(3,3,4,4),{"appearance":"red_brick","reviewed_registration":True,"source_url":"https://example.org","observed_date":"2026-01-01","source_kind":"as_built"})
            (root/"reviewed-materials.json").write_text(json.dumps({"crs":"EPSG:27700","features":[reviewed]}))
            labels,r=resolve(source,[],{},cells,paths);self.assertEqual(labels[3,3],1)
