import unittest
import numpy as np
from voxel_mapper.facade_openings import candidate_openings,plan_openings
from tools.generate_surveyed_park import ID,chunk_volume

def fixture():
    s=(16,32)
    a={k:np.full(s,-32768,np.int16) for k in ("roof_y","wall_top","seam_low","boundary_top","canopy_y","trunk_top")}
    a.update(ground_y=np.full(s,70,np.int16),ground_material=np.full(s,ID["grass_block"],np.uint8),
             roof_half=np.zeros(s,bool),step_slabs=np.zeros(s,bool),lowcover=np.zeros(s,np.uint8))
    a["wall_top"][5,12:20]=78
    return a
def face(mask,origin=[15,71,5]):
    return {"id":"face","feature_id":"building","origin_xyz":origin,"tangent_xz":[1,0],
            "registration_rmse_m":.2,"source_sha256":"a"*64,"mask_bottom_up":mask}
def plan(a,c,approved):
    def at(x,y,z):
        v,s=chunk_volume(a,x//16,z//16,58)
        return int(v[x%16,y-s,z%16]) if s<=y<s+v.shape[1] else 0
    return plan_openings(a,c,approved,ID,at)
class FacadeOpeningTests(unittest.TestCase):
    def test_window_cross_chunk_and_review_gate(self):
        a=fixture();c=candidate_openings([face([[0,0],[1,1],[1,1]])])
        p,r=plan(a,c,[])
        self.assertEqual(r["changed_voxels"],0)
        p,r=plan(a,c,[c[0]["id"]])
        self.assertEqual(r["changed_voxels"],4)
        self.assertEqual(list(p["opening_chunk_offsets"]),[0,2,4])
        for cx in (0,1):
            old,start=chunk_volume(a,cx,0,58)
            new,_=chunk_volume({**a,**p},cx,0,58)
            np.testing.assert_equal(old!=0,new!=0)
            self.assertEqual(np.count_nonzero(new==ID["glass"]),2)
    def test_door_clearance_and_reviewed_removal(self):
        a=fixture();c=candidate_openings([face([[2],[2]])])
        p,r=plan(a,c,[c[0]["id"]]);self.assertEqual(r["changed_voxels"],2)
        v,s=chunk_volume({**a,**p},0,0,58)
        self.assertEqual(v[15,71-s,5],0);self.assertEqual(v[15,72-s,5],0)
        self.assertEqual(v[15,70-s,5],ID["grass_block"])
        self.assertEqual(v[15,73-s,5],ID["gray_wool"])
        a["lowcover"][4,15]=ID["short_grass"]
        p,r=plan(a,c,[c[0]["id"]]);self.assertEqual(r["counts"],{"blocked_access":1})
    def test_shape_and_invalid_review(self):
        c=candidate_openings([face([[1,1],[1,255]])])
        self.assertEqual(c[0]["status"],"withheld_shape")
        with self.assertRaises(ValueError):plan(fixture(),c,[c[0]["id"]])
        f=face([[1]]);f["registration_rmse_m"]=.7
        with self.assertRaises(ValueError):candidate_openings([f])
    def test_reject_roof_or_changed_baseline(self):
        a=fixture();c=candidate_openings([face([[1],[1]],origin=[15,75,5])])
        a["roof_y"][5,15]=77;a["seam_low"][5,15]=76
        _,r=plan(a,c,[c[0]["id"]]);self.assertEqual(r["counts"],{"protected_geometry":1})
        a=fixture();p,_=plan(a,c,[c[0]["id"]])
        a["wall_top"][5,15]=75
        with self.assertRaises(ValueError):chunk_volume({**a,**p},0,0,58)
