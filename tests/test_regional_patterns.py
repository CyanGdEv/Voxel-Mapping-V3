import unittest
from pathlib import Path
import numpy as np
from voxel_mapper.studio.regional_patterns import global_pattern,pattern_origin,composer,POLICY
from tools.generate_surveyed_park import ID,NAMES,chunk_volume as original
from tools.build_regional_variant import derive

class RegionalPatternTests(unittest.TestCase):
    def test_reviewed_derivative(self):
        root=Path(__file__).resolve().parents[1]
        self.assertEqual((root/"voxel_mapper/studio/regional_variant.py").read_text(encoding="utf-8"),derive((root/"tools/generate_surveyed_park.py").read_text(encoding="utf-8")))
    def test_overlap_patterns(self):
        z,x=np.indices((32,48));a=global_pattern(x,z,(400000,-340032))
        z,x=np.indices((32,48));b=global_pattern(x,z,(400016,-340032))
        np.testing.assert_array_equal(a[:,16:],b[:,:32])
        self.assertGreater(len(np.unique(a)),90)
    def test_wall_overlap(self):
        def pack(w):
            shape=(16,32);blank=np.full(shape,-32768,np.int16)
            arrays={k:blank.copy() for k in ("roof_y","wall_top","seam_low","canopy_y","trunk_top")}
            arrays.update(ground_y=np.full(shape,32,np.int16),ground_material=np.full(shape,ID["stone"],np.uint16),
                          boundary_top=np.full(shape,36,np.int16),roof_half=np.zeros(shape,bool),
                          step_slabs=np.zeros(shape,bool),lowcover=np.zeros(shape,np.uint16))
            m={"bounds_bng":[w,340000,w+32,340016],"grid_transform":[1,0,w,0,-1,340016],"shape":list(shape),"crs":"EPSG:27700",
               "regional_pattern_policy":POLICY,"regional_pattern_origin":[w,-340016]}
            return arrays,m
        a,am=pack(400000);b,bm=pack(400016)
        av,ay=composer(am)(a,1,0,20);bv,by=composer(bm)(b,0,0,20)
        self.assertEqual(ay,by);np.testing.assert_array_equal(av,bv)
        self.assertFalse(np.array_equal(original(a,1,0,20)[0],original(b,0,0,20)[0]))
        self.assertIs(composer({}),original)
        bm["regional_pattern_origin"][0]+=16
        with self.assertRaises(ValueError):composer(bm)
