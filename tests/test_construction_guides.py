import unittest,json
import numpy as np
from shapely.geometry import LineString,mapping
from affine import Affine
from rasterio.features import rasterize
from voxel_mapper.construction_guides import build,ride_kind
from tools.generate_surveyed_park import ID,chunk_volume
class ConstructionGuideTests(unittest.TestCase):
    def test_ground_marking_preserves_height_and_protection(self):
        shape=(16,16);ground=np.full(shape,63,np.int16);empty=np.full(shape,-32768,np.int16);roof=empty.copy();building=np.zeros(shape,bool);building[2:9,2:9]=True;roof[building]=70;half=np.zeros(shape,bool)
        protected=np.zeros(shape,bool);protected[:,10]=True
        def cells(g,touched=False):
            return np.where(rasterize([(mapping(g),1)],out_shape=shape,transform=Affine.identity(),all_touched=touched).astype(bool))
        f={"properties":{"TOID":"track","source_tags":{"roller_coaster":"track"}},"geometry":mapping(LineString([(1,12),(14,12)]))}
        a,r=build(building,roof,half,ground,[f],cells,ID,protected)
        self.assertEqual(a["guide_block"][2,2],ID["blue_wool"])
        self.assertEqual(a["guide_block"][5,5],ID["light_blue_wool"])
        self.assertEqual(a["guide_roof_height_half_m"][5,5],14)
        self.assertEqual(a["guide_block"][12,10],0);self.assertTrue(a["guide_ride_mask"][12,10])
        self.assertGreater(r["ride_route_columns"],0);json.dumps(r)
        a.update({k:empty.copy() for k in ("roof_y","wall_top","seam_low","boundary_top","canopy_y","trunk_top")})
        a.update(ground_y=ground,ground_material=np.full(shape,ID["grass_block"]),roof_half=half,step_slabs=half,lowcover=np.zeros(shape,np.uint8))
        v,start=chunk_volume(a,0,0,48)
        self.assertEqual(v[5,63-start,5],ID["light_blue_wool"])
        self.assertEqual(v[5,64-start,5],0)
        self.assertEqual(v[10,63-start,12],ID["grass_block"])
    def test_semantics(self):
        self.assertTrue(ride_kind({"source_tags":{"roller_coaster":"track"}}))
        self.assertFalse(ride_kind({"source_tags":{"railway":"rail"}}))
        self.assertFalse(ride_kind({"source_tags":{"attraction":"roller_coaster","area":"yes"}}))
