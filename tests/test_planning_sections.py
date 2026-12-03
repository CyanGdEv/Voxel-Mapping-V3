import unittest
import numpy as np
from voxel_mapper.planning_sections import register_section,compare_points

class PlanningSectionTests(unittest.TestCase):
    def fixture(self):
        scale=100*.0254/72
        def rows(points):return [[x,y,x*scale,100-y*scale] for x,y in points]
        page={"unrotated_bounds_pt":[0,0,200,200],"vectors":[
            {"id":"a","primitive":"l","coordinates_pt":[[10,40],[90,40]],"source_sha256":"a"*64},
            {"id":"b","primitive":"l","coordinates_pt":[[50,10],[50,90]],"source_sha256":"a"*64},
            {"id":"c","primitive":"l","coordinates_pt":[[10,10],[150,150]],"source_sha256":"a"*64}]}
        spec={"view_type":"cross_section","vertical_datum":"ODN","cut_verified":True,"reverse_cut":False,
            "cut_vector_id":"cut","region_pt":[0,0,100,100],"scale_denominator":100,
            "fit_controls":rows([(0,0),(100,0),(100,100),(0,100)]),
            "check_controls":rows([(20,20),(80,30),(55,75)]),
            "reviewed_vectors":[{"vector_id":i,"feature_id":"ride","role":r} for i,r in [("a","ride_track"),("b","ride_support"),("c","ride_theming")]]}
        plan={"features":[{"geometry":{"type":"LineString","coordinates":[[400000,300000],[400010,300000]]},
                "properties":{"vector_id":"cut","geometry_role":"registered_document_line"}}]}
        return page,spec,plan
    def test_section_coordinates_and_hull(self):
        p,s,plan=self.fixture();r=register_section(p,s,plan)
        self.assertEqual(len(r["lines"]),2);self.assertEqual(len(r["withheld"]),1)
        scale=100*.0254/72
        np.testing.assert_allclose(r["lines"][0]["coordinates_bng_odn"],[[400000+10*scale,300000,100-40*scale],[400000+90*scale,300000,100-40*scale]],atol=1e-7,rtol=0)
        s["reverse_cut"]=True;rr=register_section(p,s,plan)
        self.assertGreater(rr["lines"][0]["coordinates_bng_odn"][0][0],rr["lines"][0]["coordinates_bng_odn"][1][0])
    def test_elevation_and_invalid_levels_rejected(self):
        p,s,plan=self.fixture();s["view_type"]="elevation"
        with self.assertRaisesRegex(ValueError,"true cross-sections"):register_section(p,s,plan)
        s["view_type"]="cross_section";s["vertical_datum"]="local"
        with self.assertRaises(ValueError):register_section(p,s,plan)
    def test_intersection_preserves_ambiguity_and_exact_coordinates(self):
        p,s,plan=self.fixture();r=register_section(p,s,plan);scale=100*.0254/72
        xyz=np.array([[400000+50*scale,300000,100-40*scale],[400000+20*scale,300000,100-40*scale],[400000+50*scale,300002,100-40*scale]])
        audit=compare_points(r,xyz,np.array([5,7,9]))
        self.assertEqual(audit["candidate_returns"],2);self.assertEqual(audit["ambiguous_returns"],1)
        self.assertEqual(audit["point_candidates"][0]["source_index"],5)
        self.assertEqual(audit["point_candidates"][0]["xyz_bng_odn"],xyz[0].tolist())
        self.assertEqual(audit["native_blocks_changed"],0)
        self.assertFalse(audit["point_candidates"][0]["placement_eligible"])
