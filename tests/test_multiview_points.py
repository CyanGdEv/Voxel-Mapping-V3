import unittest
import numpy as np
from voxel_mapper.multiview_points import camera,project,triangulate

class MultiViewTests(unittest.TestCase):
    def fixture(self):
        origin=np.array([400000.,300000.,100.])
        k=[[800,0,500],[0,800,500],[0,0,1]]
        specs=[]
        for i,offset in enumerate(([-2,0,0],[2,0,0],[0,-2,0])):
            s={"id":str(i),"intrinsics":k,"world_to_camera_rotation":np.eye(3).tolist(),
               "centre_bng_odn":(origin+offset).tolist(),"image_size":[1000,1000],"undistorted":True,
               "crs":"EPSG:27700","vertical_datum":"ODN","capture_date":"2022-01-05","capture_group":str(i),"image_sha256":str(i)}
            check=[origin+[x,y,z] for x,y,z in [(-3,-3,10),(3,-3,10),(-3,3,10),(3,3,11),(-2,2,12),(2,-2,12)]]
            s["checkpoints"]=[{"xyz_bng_odn":p.tolist(),"pixel":project(p,camera(s)).tolist()} for p in check]
            specs.append(s)
        point=origin+[0,0,10]
        track={"id":"track","observations":[{"camera_id":s["id"],"pixel":project(point,camera(s)).tolist(),"role":"fit" if i<2 else "check"} for i,s in enumerate(specs)]}
        return specs,track,point
    def test_exact_bng_triangulation_and_check_view(self):
        specs,track,point=self.fixture()
        result=triangulate(specs,[track]);r=result["tracks"][0]
        self.assertEqual(r["status"],"triangulated_review_candidate")
        np.testing.assert_allclose(r["xyz_bng_odn"],point,rtol=0,atol=1e-7)
        self.assertFalse(r["placement_eligible"]);self.assertEqual(result["generated_mesh_faces"],0)
        track["observations"][2]["pixel"][0]+=10
        self.assertEqual(triangulate(specs,[track])["counts"],{"withheld":1})
    def test_shared_capture_and_epoch_rejected(self):
        s,t,_=self.fixture();s[2]["capture_group"]="0"
        self.assertEqual(triangulate(s,[t])["withheld_reasons"],{"check_capture_not_independent":1})
        s[2]["capture_group"]="2";s[2]["capture_date"]="2022-01-06"
        self.assertEqual(triangulate(s,[t])["withheld_reasons"],{"capture_date_mismatch":1})
    def test_bad_camera_calibration(self):
        s,t,_=self.fixture();s[0]["checkpoints"][0]["pixel"][0]+=5
        with self.assertRaisesRegex(ValueError,"checkpoints failed"):triangulate(s,[t])
