import unittest,json,tempfile
from pathlib import Path
import numpy as np
from tools.retrain_reviewed_materials import verified_reviews
from voxel_mapper.public_evidence import sha
class ReviewedRetrainTests(unittest.TestCase):
    def test_only_hash_bound_human_points_are_loaded(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory);manifest=p/'review.json';payload=p/'points.npz';row={'card_id':10,'reviewer':'user','accepted_training_label':True,'reviewed_appearance':'brick','easting_cell':1,'northing_cell':2};manifest.write_text(json.dumps({'reviews':[row]}));np.savez(payload,features=np.ones((1,5)),labels=[1],easting=[1],northing=[2]);policy={'reviewed_material_sample_manifests':[{'review_manifest_sha256':sha(manifest),'feature_payload_sha256':sha(payload),'accepted_sample_points':1,'card_ids':[10]}]}
            r,a=verified_reviews(manifest,payload,policy);self.assertEqual(len(a['features']),1)
            row['reviewer']='model';manifest.write_text(json.dumps({'reviews':[row]}))
            with self.assertRaises(ValueError):verified_reviews(manifest,payload,policy)
    def test_review_payload_must_match_approved_ground_point(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory);m=p/'review.json';f=p/'points.npz';m.write_text(json.dumps({'reviews':[{'card_id':2,'reviewer':'user','accepted_training_label':True,'reviewed_appearance':'brick','easting_cell':1,'northing_cell':2}]}));np.savez(f,features=np.ones((1,5)),labels=[1],easting=[99],northing=[2]);policy={'reviewed_material_sample_manifests':[{'review_manifest_sha256':sha(m),'feature_payload_sha256':sha(f),'accepted_sample_points':1,'card_ids':[2]}]}
            with self.assertRaises(ValueError):verified_reviews(m,f,policy)
    def test_similarity_retrieval_excludes_seeds_and_spatial_duplicates(self):
        from tools.find_reviewed_material_matches import select_similar
        xy=np.array([[0,0],[10,0],[11,0],[20,0],[30,0]],float);d=np.array([0,.1,.11,.2,.5])
        picked,count=select_similar(xy,d,[[0,0]],[[20,0]],spacing=8)
        self.assertEqual(picked,[1]);self.assertEqual(count,2)
