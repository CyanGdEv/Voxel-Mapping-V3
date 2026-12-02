import unittest
import numpy as np
from voxel_mapper.lidar_calibration import classify
class CalibrationTests(unittest.TestCase):
    def test_weak_calibration_and_gates(self):
        h,w=320,192;z,x=np.indices((h,w));classes=np.array([3,7,29,14],np.uint8)[x//48]
        polygons=(x//48)*10+z//32+1
        labels=np.where(z<256,classes,0).astype(np.uint8)
        provenance=np.where(labels!=0,1,0).astype(np.uint8)
        values=(x//48+1)*1000.+(z%3)
        paths=np.ones((h,w),bool);survey=np.ones((h,w),np.uint16)
        constraints=np.where(np.isin(classes,[7,14]),2,1).astype(np.uint8)
        visible=paths.copy();blocked=np.zeros_like(paths);blocked[300,60]=True;visible[301,60]=False
        constraints[302,60]=0
        labels[303,60]=29;provenance[303,60]=6
        # Inferred labels are protected but never become calibration observations.
        out,r=classify(values,survey,np.zeros_like(values),visible,paths,polygons,constraints,labels,provenance,blocked)
        self.assertEqual(r["surveys"][0]["calibration_basis"],"mapped_tags_only")
        self.assertEqual(out[310,60],7);self.assertEqual(out[310,120],29)
        self.assertFalse(out[:256].any());self.assertFalse(out[:,0:48].any())
        self.assertFalse(out[300:304,60].any())
        self.assertEqual(r["surveys"][0]["available_samples"].get("stone_sett"),int(((labels==29)&(provenance==1)&(x>=48)&(x<144)).sum()))
    def test_inferred_labels_never_train(self):
        shape=(32,32);p=np.ones(shape,bool);a=np.ones(shape,np.uint8)
        out,r=classify(np.arange(1024).reshape(shape),a,np.zeros(shape),p,p,a,a,a,a*5,~p)
        self.assertFalse(out.any());self.assertEqual(r["surveys"][0]["available_samples"],{})
