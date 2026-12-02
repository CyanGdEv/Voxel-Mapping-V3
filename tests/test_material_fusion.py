import unittest
import numpy as np
from voxel_mapper.material_fusion import classify,features
class FusionTests(unittest.TestCase):
    def test_grouped_training_and_protection(self):
        h,w=192,192;z,x=np.indices((h,w));code=(x//48+1).astype(np.uint8)
        rgb=np.zeros((h,w,3),np.float32)
        for c,col in enumerate([(165,105,90),(155,125,85),(85,85,85),(180,180,180)],1):rgb[code==c]=col
        values=code.astype(float)*1000;surveys=np.ones((h,w),np.uint16);paths=np.ones((h,w),bool)
        # 24 disjoint 48x32 mapped polygons, each class with separate holdouts.
        polygons=(x//48)*6+z//32+1
        reviewed=np.where(z<160,code,0).astype(np.uint8);labels=reviewed.copy();blocked=np.zeros_like(paths)
        labels[180,10]=4;blocked[181,10]=True;paths[182,10]=False;values[183,10]=np.nan
        out,r=classify(rgb,values,surveys,reviewed,paths,labels,blocked,polygons)
        self.assertEqual(r["surveys"][0]["status"],"validated_candidate")
        self.assertEqual(out[185,10],1);self.assertEqual(out[185,160],4)
        self.assertFalse(out[180:184,10].any());self.assertFalse(out[:160].any())
        reviewed[reviewed==4]=0
        out,r=classify(rgb,values,surveys,reviewed,paths,labels,blocked,polygons)
        self.assertFalse(out.any())
    def test_missing_and_shadow_not_fabricated(self):
        rgb=np.full((16,16,3),100.,np.float32);vals=np.arange(256,dtype=float).reshape(16,16);ids=np.ones((16,16),np.uint16);paths=np.ones((16,16),bool)
        rgb[5,5]=np.nan;rgb[6,6]=10;vals[7,7]=np.nan
        _,eligible=features(rgb,vals,ids,paths)
        self.assertFalse(eligible[5,5]);self.assertFalse(eligible[6,6]);self.assertFalse(eligible[7,7])
