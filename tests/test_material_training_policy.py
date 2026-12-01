import unittest
from voxel_mapper.material_training_policy import validate_training_images,validate_material_bundle
class MaterialTrainingPolicyTests(unittest.TestCase):
    def setUp(self):self.policy={'batch_id':'latest','rgb_training_source_sha256s':['clean-new']}
    def test_previous_and_unproven_models_rejected(self):
        for bundle in [{},{'training_provenance':{'batch_id':'old','source_image_sha256s':['clean-new'],'overlays_excluded':True}}]:
            with self.assertRaises(ValueError):validate_material_bundle(bundle,self.policy)
    def test_only_latest_clean_provenance_allowed(self):
        validate_material_bundle({'training_provenance':{'batch_id':'latest','source_image_sha256s':['clean-new'],'overlays_excluded':True}},self.policy)
        with self.assertRaises(ValueError):validate_training_images(['old-image'],self.policy)
        with self.assertRaises(ValueError):validate_training_images([],self.policy)
    def test_tinted_only_batch_cannot_silently_train_colour(self):
        with self.assertRaises(ValueError):validate_training_images(['annotated-new'],{'rgb_training_source_sha256s':[]})

    def test_shared_predictor_blocks_old_bundle_before_running_model(self):
        import numpy as np
        from tools.train_screenshot_palette import predict_palette
        with self.assertRaises(ValueError):predict_palette({'model':object()},np.zeros((2,2,3),np.uint8),np.ones((2,2),bool))
    def test_partial_current_batch_model_is_not_promoted_to_world(self):
        policy={**self.policy,'require_full_class_coverage_for_world_inference':True}
        with self.assertRaises(ValueError):validate_material_bundle({'training_provenance':{'batch_id':'latest','source_image_sha256s':['clean-new'],'overlays_excluded':True,'supported_material_classes':[1,3]}},policy)
