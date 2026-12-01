import unittest
import numpy as np
from voxel_mapper.facade_imagery import rectify,fuse,train_predict

class FacadeImageryTests(unittest.TestCase):
    def setUp(self):
        self.rgb=np.zeros((81,81,3),np.uint8);self.rgb[:]=[150,90,50]
        self.rgb[20:40,20:40]=[50,100,180]
        self.fit=[[0,0,0,0],[80,0,8,0],[80,80,8,8],[0,80,0,8]]
        self.check=[[20,20,2,2],[60,60,6,6]]
    def test_rectification_and_held_out_error(self):
        f,v,r=rectify(self.rgb,self.fit,self.check,(8,8))
        self.assertTrue(v[2,2]);self.assertAlmostEqual(f[2,2,2],180/255,places=2)
        self.assertLess(r["check_rmse_m"],1e-5)
        with self.assertRaises(ValueError):rectify(self.rgb,self.fit,[[20,20,3,3],[60,60,5,5]],(8,8))
    def test_visibility_and_capture_group_fusion(self):
        mask=np.ones((81,81),np.uint8);mask[20:40,20:40]=0
        a,v,_=rectify(self.rgb,self.fit,self.check,(8,8),mask)
        b,w,_=rectify(self.rgb,self.fit,self.check,(8,8))
        f,known,count=fuse([("same",b,w),("same",b,w)])
        self.assertFalse(known.any())
        f,known,count=fuse([("a",a,v),("b",b,w)])
        self.assertFalse(known[2,2]);self.assertTrue(known[5,5])
        f,known,count=fuse([("a",b,w),("b",1-b,w)])
        self.assertFalse(known[2,2])
    def test_supervised_group_holdout_and_unknown_cells(self):
        rng=np.random.default_rng(5);x=[];y=[];g=[]
        for group in ("a","b","test"):
            for label,colour in enumerate(([.7,.3,.1],[.2,.4,.8],[.1,.1,.1])):
                for _ in range(24):
                    x.append(np.r_[np.array(colour)+rng.normal(0,.01,3),[.02,.02,.02]])
                    y.append(label);g.append(group)
        training={"features":x,"labels":y,"groups":g,"held_out":["test"]}
        features=np.array([[[.2,.4,.8,.02,.02,.02],[.1,.1,.1,.02,.02,.02]]],np.float32)
        labels,scores,r=train_predict(training,(features,np.array([[True,False]])))
        self.assertEqual(labels.tolist(),[[1,255]])
        self.assertEqual(r["test_samples"],72)
        self.assertGreater(r["accepted_accuracy"],.95)
        self.assertFalse(r["production_promoted"])
        training["held_out"]=[]
        with self.assertRaises(ValueError):train_predict(training,(features,np.array([[True,False]])))
