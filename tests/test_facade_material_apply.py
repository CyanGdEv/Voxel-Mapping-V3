import unittest
import numpy as np
from shapely.geometry import box,mapping
from voxel_mapper.facade_material_apply import wall_ownership,plan_material_edits
from voxel_mapper.facade_openings import digest
from tools.generate_surveyed_park import ID,chunk_volume

def fixture():
    s=(16,32);a={k:np.full(s,-32768,np.int16) for k in ("roof_y","wall_top","seam_low","boundary_top","canopy_y","trunk_top")}
    a.update(ground_y=np.full(s,70,np.int16),ground_material=np.full(s,ID["grass_block"],np.uint8),
        roof_half=np.zeros(s,bool),step_slabs=np.zeros(s,bool),lowcover=np.zeros(s,np.uint8))
    a["wall_top"][5,12:20]=78
    owners=np.zeros(s,np.int32);owners[5,12:20]=1
    return a,owners
def candidate(x=15,material="brick",feature="b"):
    r={"feature_id":feature,"face_id":"f","xyz":[x,73,5],"material":material,
       "block":{"brick":"brick_block","sandstone":"sandstone"}[material],"confidence":.95,
       "source_sha256":"a"*64,"status":"candidate_review_required"}
    r["id"]=digest(r);return r
def plan(a,owners,rows,approved=None):
    def at(x,y,z):
        v,s=chunk_volume(a,x//16,z//16,58)
        return int(v[x%16,y-s,z%16]) if s<=y<s+v.shape[1] else 0
    return plan_material_edits(a,rows,[r["id"] for r in rows] if approved is None else approved,owners,{1:"b"},ID,at)
class FacadeMaterialApplyTests(unittest.TestCase):
    def test_native_occupancy_and_cross_chunk(self):
        a,o=fixture();p,r=plan(a,o,[candidate(),candidate(16,"sandstone")])
        self.assertEqual(r["changed_voxels"],2)
        self.assertEqual(p["material_chunk_offsets"].tolist(),[0,1,2])
        for cx,material in enumerate(("brick_block","sandstone")):
            old,start=chunk_volume(a,cx,0,58);new,_=chunk_volume({**a,**p},cx,0,58)
            np.testing.assert_array_equal(old!=0,new!=0)
            self.assertEqual(np.count_nonzero(new==ID[material]),1)
    def test_conflicts_and_review(self):
        a,o=fixture();r=candidate();p,report=plan(a,o,[r],[])
        self.assertEqual(report["changed_voxels"],0)
        p,report=plan(a,o,[r,candidate(material="sandstone")],[r["id"]])
        self.assertEqual(report["counts"],{"conflicting_observations":1})
        r["confidence"]=.99
        with self.assertRaises(ValueError):plan(a,o,[r])
    def test_protect_explicit_and_openings(self):
        a,o=fixture();r=candidate()
        a["style_wall"]=np.zeros_like(o);a["style_wall"][5,15]=ID["brick_block"]
        a["style_roof"]=np.zeros_like(o);a["style_roof_half"]=np.zeros_like(o)
        self.assertEqual(plan(a,o,[r])[1]["counts"],{"explicit_material_protected":1})
        a,o=fixture();a["opening_xyz"]=np.array([[15,73,5]])
        self.assertEqual(plan(a,o,[r])[1]["counts"],{"protected_geometry":1})
        a,o=fixture();self.assertEqual(plan(a,o,[candidate(feature="wrong")])[1]["counts"],{"unowned_or_ambiguous":1})
    def test_ownership_overlap_and_historic(self):
        def feature(ident,geom,tags=None):
            return {"geometry":mapping(geom),"properties":{"TOID":ident,"DescriptiveGroup":"Building","source_tags":tags or {}}}
        a=feature("a",box(4,4,10,10));b=feature("b",box(4,4,10,10))
        grid=(16,16);tf=[1,0,0,0,-1,16]
        owner,names=wall_ownership([a],tf,grid,{"a"})
        self.assertGreater(np.count_nonzero(owner),0)
        owner,names=wall_ownership([a,b],tf,grid,{"a"})
        self.assertFalse(owner.any())
        owner,names=wall_ownership([feature("a",box(4,4,10,10),{"historic":"ruins"})],tf,grid,{"a"})
        self.assertFalse(owner.any())
