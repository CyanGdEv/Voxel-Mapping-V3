import unittest
import numpy as np
from voxel_mapper.path_palette_labels import reviewed_palette_mask,infer_occluded_palette
class UserPaletteTests(unittest.TestCase):
    def test_digits_exclusions_and_outside_paths_never_train(self):
        labels=np.array([[1,2],[3,4]]);path=np.array([[1,0],[1,1]]);excluded=np.array([[0,0],[1,0]])
        np.testing.assert_array_equal(reviewed_palette_mask(labels,path,excluded),[[1,255],[255,4]])
    def test_hidden_predictions_are_separate_and_conflicts_abstain(self):
        labels=np.full((1,7),255);labels[0,0]=1;labels[0,2]=1;labels[0,6]=3
        ids=np.ones((1,7),int);ids[0,3]=2;hidden=np.zeros((1,7),bool);hidden[0,[1,3,4]]=True
        original=labels.copy();r=infer_occluded_palette(labels,ids,hidden)
        self.assertEqual(r['inferred_labels'][0,1],1)
        self.assertEqual(r['inferred_labels'][0,3],255)
        self.assertEqual(r['inferred_labels'][0,4],255)
        np.testing.assert_array_equal(labels,original)
    def test_distance_bound_abstains(self):
        labels=np.full((1,20),255);labels[0,:2]=2;hidden=np.zeros((1,20),bool);hidden[0,-1]=True
        r=infer_occluded_palette(labels,np.ones_like(labels),hidden,maximum_distance_m=3)
        self.assertEqual(r['inferred_labels'][0,-1],255)
