import unittest
import numpy as np
from tools.train_latest_material_batch import legend_rgb,screen_samples
class LatestMaterialBatchTests(unittest.TestCase):
    def test_pastel_unknown_swatch_is_not_missed_or_relabelled(self):
        rgb=np.full((200,200,3),25,np.uint8);rgb[170:190,10:40]=[163,119,231]
        self.assertEqual(legend_rgb(rgb,'purple'),[163,119,231])
        with self.assertRaises(ValueError):legend_rgb(rgb,'blue')
    def test_cars_foliage_and_excluded_regions_do_not_supply_colour_samples(self):
        rgb=np.full((100,100,3),140,np.uint8);labels=np.ones((100,100),np.uint8)
        rgb[20:40,20:40]=[250,250,250];rgb[60:80,60:80]=[60,140,60];labels[:10]=255
        out=screen_samples(rgb,labels)
        self.assertEqual(out[30,30],255);self.assertEqual(out[70,70],255);self.assertEqual(out[5,50],255);self.assertEqual(out[50,50],1)
    def test_gravel_candidate_is_not_forced_into_four_group_rendering(self):
        from unittest.mock import patch
        from tools.train_screenshot_palette import predict_palette
        class Model:
            classes_=np.array([1,2,3,4,6])
            def predict_proba(self,features):return np.tile([0,0,0,0,1],(len(features),1))
        with patch('voxel_mapper.material_training_policy.active_policy',return_value=None):
            result=predict_palette({'model':Model()},np.full((8,8,3),140,np.uint8),np.ones((8,8),bool))
        self.assertTrue(np.all(result['candidate_labels']==6));self.assertTrue(np.all(result['palette_labels']==255))
