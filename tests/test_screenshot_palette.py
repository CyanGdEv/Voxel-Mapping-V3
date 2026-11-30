import unittest
import numpy as np
from tools.train_screenshot_palette import clean_pixels,features,predict_palette
class ScreenshotModelTests(unittest.TestCase):
    def test_red_digits_are_excluded_with_margin(self):
        rgb=np.full((30,30,3),140,np.uint8);rgb[14:16,14:16]=[240,30,30]
        mask=clean_pixels(rgb);self.assertFalse(mask[15,15]);self.assertFalse(mask[12,15]);self.assertTrue(mask[0,0])
        self.assertEqual(features(rgb).shape,(30,30,5))
    def test_no_inference_outside_mapped_path(self):
        class Model:
            classes_=np.array([1,2,3,4])
            def predict_proba(self,x):return np.tile([.05,.05,.85,.05],(len(x),1))
        rgb=np.full((12,12,3),140,np.uint8);path=np.zeros((12,12),bool);path[4:8,4:8]=True
        result=predict_palette({'model':Model()},rgb,path)
        self.assertTrue(np.all(result['palette_labels'][~path]==255));self.assertTrue(np.all(result['palette_labels'][path]==3))
