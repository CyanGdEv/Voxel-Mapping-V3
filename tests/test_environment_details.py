import unittest
import numpy as np
from voxel_mapper.environment_details import plan_details
from tools.generate_surveyed_park import ID, chunk_volume

def fixture():
    shape=(16,32)
    a={k:np.full(shape,-32768,np.int16) for k in ("roof_y","wall_top","seam_low","boundary_top","canopy_y","trunk_top")}
    a.update(ground_y=np.full(shape,70,np.int16),ground_material=np.full(shape,ID["grass_block"],np.uint8),
             roof_half=np.zeros(shape,bool),step_slabs=np.zeros(shape,bool),lowcover=np.zeros(shape,np.uint8),
             surface_classes=np.zeros(shape,np.uint8))
    a["surface_classes"][:,13]=4
    return a
def feature(id,x,z,tags=None):
    return {"id":id,"east":100+x+.5,"north":200-z-.5,"tags":tags or {"amenity":"bench"}}
def plan(a,features,occupied=lambda *p:False):
    return plan_details(a,features,[1,0,100,0,-1,200],ID,occupied)
class EnvironmentDetailTests(unittest.TestCase):
    def test_deterministic_chunk_seam_and_composition(self):
        a=fixture()
        a["surface_classes"][:,:]=0
        a["surface_classes"][3,:]=4
        features=[feature("b",16,5),feature("a",20,5,{"highway":"street_lamp"})]
        payload,report=plan(a,features)
        again,_=plan(a,list(reversed(features)))
        for k in payload:np.testing.assert_equal(payload[k],again[k])
        self.assertEqual(report["placed_voxels"],8)
        self.assertEqual(list(payload["detail_chunk_offsets"]),[0,2,8])
        for cx in (0,1):
            old,start=chunk_volume(a,cx,0,58)
            new,start2=chunk_volume({**a,**payload},cx,0,58)
            self.assertEqual(start,start2)
            self.assertTrue(np.array_equal(old[old!=0],new[:,:old.shape[1],:][old!=0]))
        v,start=chunk_volume({**a,**payload},1,0,58)
        self.assertEqual(v[4,74-start,5],ID["glowstone"])
    def test_all_or_nothing_and_path_protection(self):
        a=fixture()
        p,r=plan(a,[feature("a",14,5)],lambda x,y,z: x==15)
        self.assertEqual(r["placed_voxels"],0)
        self.assertEqual(r["counts"],{"native_collision":1})
        p,r=plan(a,[feature("a",13,5)])
        self.assertEqual(r["placed_voxels"],0)
    def test_overlap_and_uneven_ground(self):
        a=fixture()
        f=[feature("a",14,5),feature("b",14,5)]
        p,r=plan(a,f)
        self.assertEqual(r["placed_voxels"],4)
        self.assertEqual(r["counts"],{"placed_inferred":1,"native_collision":1})
        a["ground_y"][5,15]=71
        _,r=plan(a,f[:1])
        self.assertEqual(r["placed_voxels"],0)
    def test_native_composer_fails_on_collision(self):
        a=fixture()
        p,_=plan(a,[feature("a",14,5,{"highway":"street_lamp"})])
        a["lowcover"][5,14]=ID["short_grass"]
        with self.assertRaises(ValueError):chunk_volume({**a,**p},0,0,58)
    def test_skip_disused_and_duplicate_ids(self):
        a=fixture()
        _,r=plan(a,[feature("a",14,5,{"amenity":"bench","disused":"yes"})])
        self.assertEqual(r["placed_voxels"],0)
        with self.assertRaises(ValueError):plan(a,[feature("a",14,5),feature("a",15,5)])
