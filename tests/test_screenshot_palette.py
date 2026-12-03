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
        from unittest.mock import patch
        with patch('voxel_mapper.material_training_policy.active_policy',return_value=None):
            result=predict_palette({'model':Model()},rgb,path)
        self.assertTrue(np.all(result['palette_labels'][~path]==255));self.assertTrue(np.all(result['palette_labels'][path]==3))

class AnnotationRevisionTests(unittest.TestCase):
    def test_superseded_source_is_excluded_before_loading(self):
        import tempfile,json,io,contextlib
        from pathlib import Path
        from PIL import Image
        from unittest.mock import patch
        from tools.train_screenshot_palette import train
        with tempfile.TemporaryDirectory()as directory:
            root=Path(directory)
            for i in [2,3,4,5]:Image.new('RGB',(30,30),(140,130,120)).save(root/f'{i}-Photo-{i}.jpg')
            annotations=root/'annotations.json';annotations.write_text(json.dumps({'exclude_base_image_ids':[1],'images':[{'id':'corrected','image':'5-Photo-5.jpg','patches':[[1,[5,5,25,25]]]}]}))
            patches={i:[(i,[5,5,25,25])]for i in range(1,5)}
            with patch('voxel_mapper.material_training_policy.active_policy',return_value=None),patch('tools.train_screenshot_palette.PATCHES',patches),contextlib.redirect_stdout(io.StringIO()):r=train(root,root/'experiment',extra_annotations=annotations)
            self.assertEqual(r['excluded_base_image_ids'],['1'])
            self.assertEqual(r['classes'],[1,2,3,4]);self.assertEqual(r['source_screenshots'],4)
