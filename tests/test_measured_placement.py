import unittest
import numpy as np
from voxel_mapper.measured_placement import plan
from voxel_mapper.geometry_fusion import fuse
from tools.generate_surveyed_park import ID,chunk_volume
class MeasuredPlacementTests(unittest.TestCase):
    def fixture(self):
        shape=(16,32);a={k:np.full(shape,-32768,np.int16) for k in ('roof_y','wall_top','seam_low','boundary_top','canopy_y','trunk_top')}
        a.update(ground_y=np.full(shape,70,np.int16),ground_material=np.full(shape,ID['grass_block'],np.uint8),roof_half=np.zeros(shape,bool),step_slabs=np.zeros(shape,bool),lowcover=np.zeros(shape,np.uint8))
        a['wall_top'][2,2]=80
        grid={"shape":[16,32],"transform":[1,0,100,0,-1,200],"vertical_offset_m":0,"frame":"production_baseline"}
        points=np.array([[102.2,197.8,74.2],[115.2,197.8,85.2],[116.2,197.8,90.2],[117.2,197.8,91.2]])
        ids=np.array([1,2,3,4]);source={"sha256":"a"*64,"crs":"EPSG:27700","vertical_datum":"ODN","date":"2022-01-05","lineage":"EA"}
        review=[{"source_index":int(i),"xyz_bng_odn":p.tolist(),"feature_id":"ride","role":"ride_support","reviewed":True} for i,p in zip(ids[:3],points[:3])]
        l=fuse(points,ids,grid,source,reviews=review);l["original_las_replayed"]=True
        def at(x,y,z):
            v,start=chunk_volume(a,x//16,z//16,58);return int(v[x%16,y-start,z%16]) if start<=y<start+v.shape[1] else 0
        def row(x,y):return {"xyz":[x,y,2],"feature_id":"ride","role":"ride_support","block":"oak_planks"}
        return a,l,at,[row(2,74),row(15,85),row(16,90),row(17,91)]
    def test_only_approved_air_and_chunk_extension(self):
        a,l,at,rows=self.fixture();patch,r=plan(l,rows,a,ID,at)
        self.assertEqual(r["counts"],{"occupied_protected":1,"approved_air_addition":2,"unsupported_or_unreviewed":1})
        self.assertEqual(patch["measured_chunk_offsets"].tolist(),[0,1,2])
        for cx in (0,1):
            before,start=chunk_volume(a,cx,0,58);after,start2=chunk_volume({**a,**patch},cx,0,58)
            expected=np.zeros_like(after);expected[:,:before.shape[1],:]=before
            x,y=(15,85) if cx==0 else (16,90)
            expected[x%16,y-start,2]=ID["oak_planks"]
            np.testing.assert_array_equal(after,expected)
    def test_unsupported_material_role_and_grid(self):
        a,l,at,rows=self.fixture();rows[1]["block"]="air";rows[2]["role"]="ride_track"
        _,r=plan(l,rows,a,ID,at)
        self.assertEqual(r["placed_voxels"],0)
        self.assertEqual(r["counts"]["unsupported_material"],1);self.assertEqual(r["counts"]["semantic_mismatch"],1)
        l["grid"]["frame"]="local_inspection_only"
        with self.assertRaises(ValueError):plan(l,rows,a,ID,at)
    def test_replay_cannot_overwrite_existing(self):
        a,l,at,rows=self.fixture();patch,_=plan(l,rows,a,ID,at)
        a["wall_top"][2,15]=95
        with self.assertRaisesRegex(ValueError,"air only"):chunk_volume({**a,**patch},0,0,58)
