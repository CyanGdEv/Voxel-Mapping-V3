import unittest
import numpy as np
from tools.sample_aerial_material_candidates import merge_votes,rgb_quality
from voxel_mapper.material_training_policy import validate_material_bundle
class AerialSamplingTests(unittest.TestCase):
    def row(self,material,score,status='material_candidate',view='a'):
        return {'easting_cell':1,'northing_cell':2,'TOID':'p','candidate_class':material,'model_score_uncalibrated':score,'proposal_status':status,'source_view':view}
    def test_disagreement_is_not_turned_into_training_truth(self):
        rows,conflicts=merge_votes([self.row(3,.9),self.row(6,.8,view='b')]);self.assertEqual(conflicts,1);self.assertEqual(rows[0]['candidate_class'],255);self.assertEqual(rows[0]['proposal_status'],'conflicting_views_review')
    def test_supported_source_wins_over_high_score_outlier(self):
        rows,_=merge_votes([self.row(255,.99,'uncertain_review','outlier'),self.row(3,.75,view='supported')]);self.assertEqual(rows[0]['source_view'],'supported');self.assertEqual(rows[0]['model_score_uncalibrated'],.75)
    def test_partial_model_allowed_for_review_but_not_world(self):
        policy={'batch_id':'new','rgb_training_source_sha256s':['a'],'require_full_class_coverage_for_world_inference':True}
        bundle={'training_provenance':{'batch_id':'new','source_image_sha256s':['a'],'overlays_excluded':True,'supported_material_classes':[3]}}
        validate_material_bundle(bundle,policy,purpose='review')
        with self.assertRaises(ValueError):validate_material_bundle(bundle,policy)
        bundle['training_provenance']['batch_id']='old'
        with self.assertRaises(ValueError):validate_material_bundle(bundle,policy,purpose='review')
    def test_paving_quality_rejects_green_canopy_and_white_objects(self):
        rgb=np.full((40,40,3),140,np.uint8);rgb[5:15,5:15]=[60,140,60];rgb[25:35,25:35]=250;q=rgb_quality(rgb)
        self.assertFalse(q[10,10]);self.assertFalse(q[30,30]);self.assertTrue(q[20,3])
