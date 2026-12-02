import json,tempfile,unittest
from pathlib import Path
import numpy as np
import rasterio
from affine import Affine
from voxel_mapper.bathymetry import discover,load_beds,EMPTY
from voxel_mapper.public_evidence import sha
from tools.generate_surveyed_park import ID,chunk_volume
class BathymetryTests(unittest.TestCase):
    def test_catalogue_zero_not_failure(self):
        class Response:
            content=b'{}'
            def raise_for_status(self):pass
            def json(self):return {"features":[]}
        self.assertEqual(discover([1,2,3,4],get=lambda *a,**k:Response())["status"],"no_index_intersection")
    def test_surveyed_bed_and_native_water_column(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);folder=root/"bathymetry";folder.mkdir();path=folder/"bed.tif"
            tf=Affine(1,0,400000,0,-1,300016)
            with rasterio.open(path,"w",driver="GTiff",width=32,height=32,count=1,dtype="float32",crs="EPSG:27700",transform=tf*Affine.scale(.5),nodata=-9999) as ds:ds.write(np.full((32,32),27.,np.float32),1)
            row={"id":"survey","kind":"multibeam","vertical_datum":"ODN","units":"m","reviewed_registration":True,"source_url":"https://example.org/survey","licence":"test","survey_date":"2022-01-01","water_level_date":"2022-01-01","water_level_source":"survey staff gauge","water_surface_odn_m":32,"bed_raster":"bed.tif","sha256":sha(path)}
            (folder/"manifest.json").write_text(json.dumps({"surveys":[row]}))
            g=np.full((16,16),63,np.int16);wet=np.zeros_like(g,bool);wet[3:8,3:8]=True;p=np.zeros_like(wet);p[4,4]=True
            bed,r=load_beds(root,tf,g,wet,-32,p)
            self.assertEqual(r["accepted_cells"],24);self.assertEqual(bed[3,3],58);self.assertEqual(bed[4,4],EMPTY)
            empty=np.full_like(g,EMPTY);a={k:empty.copy() for k in ("roof_y","wall_top","seam_low","boundary_top","canopy_y","trunk_top")}
            a.update(ground_y=g,ground_material=np.where(wet,ID["water"],ID["grass_block"]),roof_half=p&False,step_slabs=p&False,lowcover=np.zeros_like(g,np.uint8),surveyed_bed_y=bed)
            v,start=chunk_volume(a,0,0,48)
            self.assertTrue(np.all(v[3,59-start:64-start,3]==ID["water"]));self.assertEqual(v[3,58-start,3],ID["stone"]);self.assertEqual(v[4,62-start,4],ID["stone"])
            row["water_surface_odn_m"]=33;(folder/"manifest.json").write_text(json.dumps({"surveys":[row]}))
            _,r=load_beds(root,tf,g,wet,-32,p);self.assertEqual(r["accepted_cells"],0)
