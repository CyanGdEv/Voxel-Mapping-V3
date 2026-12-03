import unittest
import numpy as np
from voxel_mapper.geometry_fusion import fuse
class GeometryFusionTests(unittest.TestCase):
    def fixture(self):
        p=np.array([[100.2,200.8,70.1],[100.3,200.7,70.4],[104.1,200.8,73.2]])
        grid={"shape":[16,16],"transform":[1,0,100,0,-1,201],"vertical_offset_m":0}
        source={"sha256":"a"*64,"crs":"EPSG:27700","vertical_datum":"ODN","date":"2022-01-05","lineage":"EA"}
        return p,np.array([5,6,9]),grid,source
    def row(self,i,role="ride_track"):
        p,ids,_,_=self.fixture();j=list(ids).index(i)
        return {"source_index":i,"xyz_bng_odn":p[j].tolist(),"feature_id":"ride","role":role}
    def test_context_never_promotes_or_creates_points(self):
        p,ids,g,s=self.fixture();c={**self.row(5),"kind":"planning_section","source_sha256":"b"*64,"lineage":"plan","date":"2023-01-01"}
        r=fuse(p,ids,g,s,[c])
        self.assertEqual(r["observed_voxels"],2);self.assertEqual(r["counts"],{"unreviewed_measurement":2})
        self.assertEqual(r["strict_gate"]["counts"],{});self.assertEqual(r["records"][0]["context_observations"][0]["days_from_survey"],361)
    def test_mixed_returns_and_conflicting_context_withheld(self):
        p,ids,g,s=self.fixture();reviews=[{**self.row(5),"reviewed":True},{**self.row(6,"ride_support"),"reviewed":True},{**self.row(9),"reviewed":True}]
        c={**self.row(9,"ride_theming"),"kind":"model_prediction","source_sha256":"b"*64,"lineage":"EA","date":"2022-01-05"}
        r=fuse(p,ids,g,s,[c],reviews)
        self.assertEqual(r["counts"],{"mixed_reviewed_roles":1,"context_conflict_review_required":1})
        self.assertTrue(r["records"][1]["context_observations"][0]["same_survey_lineage"])
    def test_exact_review_pass_and_stale_coordinates(self):
        p,ids,g,s=self.fixture();r=fuse(p,ids,g,s,reviews=[{**self.row(9),"reviewed":True}])
        self.assertEqual(r["strict_gate"]["counts"],{"directly_supported_review_candidate":1})
        self.assertEqual(r["native_blocks_changed"],0)
        row={**self.row(5),"reviewed":True};row["xyz_bng_odn"][0]+=.1
        with self.assertRaisesRegex(ValueError,"exact measured"):fuse(p,ids,g,s,reviews=[row])
    def test_unreviewed_neighbour_and_protection(self):
        p,ids,g,s=self.fixture();r=fuse(p,ids,g,s,reviews=[{**self.row(5),"reviewed":True}],protected=[[4,73,0]])
        self.assertEqual(r["counts"],{"mixed_review_status":1,"protected":1})
