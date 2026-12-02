import importlib.util
import tempfile,unittest
from pathlib import Path
from voxel_mapper.measured_ride_geometry import extract_reviewed
from voxel_mapper.public_evidence import sha
@unittest.skipUnless(importlib.util.find_spec("laspy"),"optional GIS runtime")
class MeasuredRideTests(unittest.TestCase):
    def setup_cloud(self,path):
        import laspy,numpy as np
        from pyproj import CRS
        h=laspy.LasHeader(point_format=6,version="1.4");h.scales=np.array([.01,.01,.01]);h.offsets=np.array([400000.,300000.,0.])
        h.add_crs(CRS.from_epsg(27700));las=laspy.LasData(h)
        las.x=[400001.2,400001.3,400004.2,400006.2,400006.3,400008.2]
        las.y=[300014.8]*6;las.z=[110.2,110.3,111.2,112.2,112.3,113.2]
        las.classification=[1,1,1,1,1,5];las.return_number=[1]*6;las.number_of_returns=[1]*6
        las.write(path)
        grid={"shape":[16,16],"transform":[1,0,400000,0,-1,300016],"vertical_offset_m":40}
        source={"sha256":sha(path),"crs":"EPSG:27700","vertical_datum":"ODN","observation_date":"2022-01-05","registration_rmse_m":.1}
        rows=[{"source_index":i,"xyz_bng_odn":[float(las.x[i]),float(las.y[i]),float(las.z[i])],
            "feature_id":"ride","role":"ride_track" if i!=4 else "ride_support","reviewed":True} for i in range(6)]
        return source,{"cloud_sha256":source["sha256"],"grid":grid,"returns":rows},grid
    def test_exact_coordinates_gaps_and_ambiguous_roles(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"survey.las";s,r,g=self.setup_cloud(path)
            result=extract_reviewed(path,s,r,g)
            self.assertEqual(result["eligible_by_role"],{"ride_track":2})
            self.assertEqual([p["xyz"] for p in result["eligible_voxels"]],[[1,70,1],[4,71,1]])
            self.assertEqual(result["eligible_voxels"][0]["source_indices"],[0,1])
            self.assertEqual(result["rejection_counts"],{"excluded_las_flags_or_class":1,"ambiguous_feature_or_role":1})
            self.assertEqual(result["inferred_voxels"],0)
    def test_stale_ordinal_and_protected(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"survey.las";s,r,g=self.setup_cloud(path)
            result=extract_reviewed(path,s,r,g,protected=[[1,70,1]])
            self.assertEqual(result["eligible_by_role"],{"ride_track":1})
            r["returns"][0]["xyz_bng_odn"][2]+=.1
            with self.assertRaisesRegex(ValueError,"original LAS ordinal"):extract_reviewed(path,s,r,g)
    def test_unreviewed_or_wrong_grid_withheld(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"survey.las";s,r,g=self.setup_cloud(path)
            with self.assertRaises(ValueError):extract_reviewed(path,s,r,{**g,"vertical_offset_m":41})
            r["returns"][0]["reviewed"]=False
            with self.assertRaises(ValueError):extract_reviewed(path,s,r,g)
