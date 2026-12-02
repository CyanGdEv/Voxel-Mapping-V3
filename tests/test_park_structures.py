import unittest,json
import numpy as np
from affine import Affine
from rasterio.features import rasterize
from shapely.geometry import LineString,box,mapping
from voxel_mapper.park_structures import build,is_water,kind,EMPTY
from tools.generate_surveyed_park import ID,chunk_volume
class ParkStructureTests(unittest.TestCase):
    def test_classification(self):
        self.assertTrue(is_water({"DescriptiveTerm":"Watercourse"}))
        self.assertFalse(is_water({"DescriptiveTerm":"Footbridge","DescriptiveGroup":"Inland Water"}))
        self.assertEqual(kind({"DescriptiveTerm":"Fence"},"line"),"fence")
        self.assertEqual(kind({"DescriptiveTerm":"Rock"},"area"),"rock")
    def test_separate_geometry_and_native_deck_over_water(self):
        shape=(16,16);g=np.full(shape,63,np.int16);terrain=np.full(shape,32.);surface=terrain.copy()
        surface[1:5,1:5]=34.;surface[7:10,3:12]=35.
        tf=Affine(1,0,0,0,1,0)
        def cells(geom,touched=False):
            return np.where(rasterize([(mapping(geom),1)],out_shape=shape,transform=tf,all_touched=touched).astype(bool))
        def feat(geom,term):
            return {"geometry":mapping(geom),"properties":{"TOID":term,"DescriptiveTerm":term}}
        rock=feat(box(1,1,4,4),"Rock");fence=feat(LineString([(1,12),(6,12)]),"Fence")
        bridge=feat(box(3,7,11,9),"Footbridge")
        water=np.zeros(shape,bool);water[7:10,3:12]=True
        empty=np.zeros(shape,bool);wall=np.full(shape,EMPTY,np.int16)
        a,r=build([rock,bridge],[fence],cells,g,terrain,surface,-32,empty,empty,water,wall)
        self.assertGreater(r["layer_columns"]["fence_top"],0)
        self.assertGreater(r["layer_columns"]["rock_top"],0)
        self.assertGreater(r["layer_columns"]["bridge_y"],0)
        self.assertTrue(np.all(a["bridge_y"][a["bridge_y"]!=EMPTY]>=65))
        a.update({k:wall.copy() for k in ("roof_y","wall_top","seam_low","canopy_y","trunk_top")})
        a.update(ground_y=g,ground_material=np.where(water,ID["water"],ID["grass_block"]),boundary_top=np.maximum.reduce([a[k] for k in ("fence_top","rock_top","retaining_top","unknown_boundary_top")]),roof_half=empty,step_slabs=empty,lowcover=np.zeros(shape,np.uint8))
        v,start=chunk_volume(a,0,0,48)
        self.assertEqual(v[5,63-start,8],ID["water"])
        self.assertEqual(v[5,66-start,8],ID["stone_bricks"])
        self.assertEqual(v[2,64-start,12],ID["oak_fence"])
        json.dumps(r)
