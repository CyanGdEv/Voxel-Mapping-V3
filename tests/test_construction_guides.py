import unittest,json
import numpy as np
from shapely.geometry import LineString,mapping
from affine import Affine
from rasterio.features import rasterize
from voxel_mapper.construction_guides import build,ride_kind
from tools.generate_surveyed_park import ID,chunk_volume
class ConstructionGuideTests(unittest.TestCase):
    def test_ground_marking_preserves_height_and_protection(self):
        shape=(16,16);ground=np.full(shape,63,np.int16);ground[:,11:]=66
        empty=np.full(shape,-32768,np.int16);building=np.zeros(shape,bool);building[2:9,2:9]=True;half=np.zeros(shape,bool)
        protected=np.zeros(shape,bool);protected[:,10]=True;protected[:,5]=True
        def cells(g,touched=False):
            return np.where(rasterize([(mapping(g),1)],out_shape=shape,transform=Affine.identity(),all_touched=touched).astype(bool))
        f={"properties":{"TOID":"track","source_tags":{"roller_coaster":"track"}},"geometry":mapping(LineString([(1,12),(14,12)]))}
        a,r=build(building,ground,[f],cells,ID,protected)
        self.assertEqual(a["guide_block"][2,2],ID["blue_wool"])
        self.assertEqual(a["guide_block"][5,6],ID["blue_wool"])
        self.assertEqual(a["guide_block"][5,5],0)
        self.assertNotIn("guide_roof_height_half_m",a)
        self.assertEqual(a["guide_ride_y"][12,10],73)
        self.assertEqual(a["guide_ride_y"][12,11],76)
        self.assertEqual(r["visible_ride_columns"],r["ride_route_columns"])
        json.dumps(r)
        a.update({k:empty.copy() for k in ("roof_y","wall_top","seam_low","boundary_top","canopy_y","trunk_top")})
        material=np.full(shape,ID["grass_block"]);material[:,10]=ID["stone_bricks"];material[:,11]=ID["water"]
        a.update(ground_y=ground,ground_material=material,roof_half=half,step_slabs=half,lowcover=np.zeros(shape,np.uint8))
        v,start=chunk_volume(a,0,0,48)
        self.assertEqual(v[6,63-start,5],ID["blue_wool"])
        self.assertEqual(v[6,64-start,5],0)
        self.assertEqual(v[10,63-start,12],ID["stone_bricks"])
        self.assertEqual(v[10,73-start,12],ID["yellow_wool"])
        self.assertEqual(v[11,66-start,12],ID["water"])
        self.assertEqual(v[11,76-start,12],ID["yellow_wool"])
        self.assertTrue(np.all(v[10,64-start:73-start,12]==0))
    def test_raised_marker_collision(self):
        g=np.full((16,16),63,np.int16);mask=np.zeros_like(g,bool);boundary=np.full_like(g,-32768);bridge=boundary.copy()
        boundary[5,5]=73;bridge[5,6]=72
        f={"properties":{"source_tags":{"roller_coaster":"track"}},"geometry":mapping(LineString([(5,5),(8,5)]))}
        def cells(geom,touched=False):return np.array([5,5,5]),np.array([5,6,7])
        a,r=build(mask,g,[f],cells,ID,mask,boundary=boundary,bridge=bridge)
        self.assertEqual(a["guide_ride_y"][5,5],-32768)
        self.assertEqual(a["guide_ride_y"][5,6],-32768)
        self.assertEqual(a["guide_ride_y"][5,7],73)
        self.assertEqual(r["ride_columns_hidden_by_protection"],2)
    def test_semantics(self):
        self.assertTrue(ride_kind({"source_tags":{"roller_coaster":"track"}}))
        self.assertFalse(ride_kind({"source_tags":{"railway":"rail"}}))
        self.assertFalse(ride_kind({"source_tags":{"attraction":"roller_coaster","area":"yes"}}))
