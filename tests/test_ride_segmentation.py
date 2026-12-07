import importlib.util,unittest
import numpy as np
from voxel_mapper.ride_segmentation import ROLES,descriptors,reviewed_labels,train

@unittest.skipUnless(importlib.util.find_spec("scipy") and importlib.util.find_spec("sklearn"),"optional GIS/learning runtime")
class RideSegmentationTests(unittest.TestCase):
    def test_multiscale_horizontal_vertical_planar_and_duplicate(self):
        x=np.linspace(0,4,41);horizontal=np.column_stack([x,np.zeros_like(x),np.zeros_like(x)])
        vertical=np.column_stack([np.full_like(x,20),np.zeros_like(x),x])
        u,v=np.meshgrid(np.linspace(0,4,11),np.linspace(0,4,11));plane=np.column_stack([u.ravel()+40,v.ravel(),np.zeros(u.size)])
        xyz=np.concatenate([horizontal,vertical,plane,horizontal[:1]])
        old=xyz.copy();f,ok,names=descriptors(xyz)
        i=names.index("axis_vertical_1.5m")
        self.assertLess(f[20,i],.01);self.assertGreater(f[61,i],.99)
        self.assertGreater(f[82+60,names.index("planarity_1.5m")],.8)
        np.testing.assert_array_equal(f[0],f[-1]);np.testing.assert_array_equal(xyz,old)
        self.assertTrue(ok[20])
    def test_review_is_exact_point_not_voxel(self):
        xyz=np.array([[1.1,2.1,3.1],[1.2,2.1,3.1]])
        ids=np.array([8,9]);r=[{"source_index":8,"xyz_bng_odn":xyz[0].tolist(),"reviewed":True,"role":"ride_track"}]
        self.assertEqual(reviewed_labels(ids,xyz,r).tolist(),[0,255])
        r[0]["xyz_bng_odn"][0]+=.1
        with self.assertRaises(ValueError):reviewed_labels(ids,xyz,r)
    def scenes(self):
        rng=np.random.default_rng(22);scenes=[]
        for park in ("a","b","c"):
            features=[];labels=[]
            for c in (0,1,2,6):
                for j in range(40):
                    features.append([c+rng.normal(0,.01),c/8+rng.normal(0,.01)])
                    labels.append(c)
            features.append([999,999]);labels.append(255)
            scenes.append({"park":park,"source_sha256":park,"features":np.array(features),"labels":np.array(labels),"supported":np.ones(len(labels),bool)})
        return scenes
    def test_independent_holdout_and_abstention(self):
        s=self.scenes();predict,report=train(s,["c"])
        self.assertGreater(report["accepted_accuracy"],.95)
        self.assertEqual(report["test_reviewed_points"],160)
        self.assertEqual(report["training_reviewed_supported_points"],320)
        labels,confidence,gap=predict(np.array([[0,0],[1,.125]]),[True,False])
        self.assertEqual(labels.tolist(),[0,255])
        self.assertFalse(report["model_promoted"])
    def test_source_leakage_and_missing_roles(self):
        s=self.scenes();s[2]["source_sha256"]="a"
        with self.assertRaisesRegex(ValueError,"leakage"):train(s,["c"])
        s=self.scenes();s[0]["labels"][:]=255
        with self.assertRaises(ValueError):train(s,["c"])
