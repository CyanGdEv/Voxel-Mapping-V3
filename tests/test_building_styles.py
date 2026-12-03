import unittest
import numpy as np
from shapely.geometry import box, mapping
from rasterio.features import rasterize
from affine import Affine
from tools.generate_surveyed_park import ID,chunk_volume
from voxel_mapper.building_styles import build_styles

class BuildingStylesTests(unittest.TestCase):
    def setup_grid(self):
        s=(16,16)
        a={k:np.full(s,-32768,np.int16) for k in ("roof_y","wall_top","seam_low","boundary_top","canopy_y","trunk_top")}
        a.update(ground_y=np.full(s,70,np.int16),ground_material=np.full(s,ID["grass_block"],np.uint8),
                 roof_half=np.zeros(s,bool),step_slabs=np.zeros(s,bool),lowcover=np.zeros(s,np.uint8))
        a["roof_y"][4:8,4:8]=80;a["seam_low"][4:8,4:8]=79
        a["roof_half"][4,4]=True;a["wall_top"][4,4:8]=80
        return a
    def cells(self,g,boundary=False):
        return np.where(rasterize([(mapping(g),1)],out_shape=(16,16),transform=Affine.identity(),all_touched=boundary,dtype="uint8"))
    def feature(self,id,tags,geom=None):
        return {"geometry":mapping(geom if geom is not None else box(4,4,8,8)),
                "properties":{"TOID":id,"DescriptiveGroup":"Building","source_tags":tags}}
    def test_tagged_materials_keep_every_occupied_cell_and_half_roof(self):
        a=self.setup_grid()
        f=self.feature("a",{"building:material":"brick","roof:material":"wood"})
        p,r=build_styles([f],[{"TOID":"a","status":"complete_inferred_envelope"}],a,self.cells,ID)
        old,start=chunk_volume(a,0,0,58)
        new,_=chunk_volume({**a,**p},0,0,58)
        np.testing.assert_array_equal(old!=0,new!=0)
        self.assertEqual(new[4,80-start,4],ID["oak_slab"])
        self.assertEqual(new[5,80-start,5],ID["oak_planks"])
        self.assertGreater(np.count_nonzero(new==ID["brick_block"]),0)
        self.assertEqual(r["roof_columns"],16)
        self.assertEqual(new[4,70-start,4],old[4,70-start,4])
    def test_overlap_unknown_and_unaccepted_are_withheld(self):
        a=self.setup_grid()
        f=self.feature("a",{"roof:material":"wood"})
        g=self.feature("b",{})
        rows=[{"TOID":"a","status":"complete_inferred_envelope"}]
        p,r=build_styles([f,g],rows,a,self.cells,ID)
        self.assertEqual(r["roof_columns"],0)
        p,r=build_styles([f],[],a,self.cells,ID)
        self.assertEqual(r["counts"],{"no_supported_shell":1})
        p,r=build_styles([self.feature("a",{"roof:material":"unknown"})],rows,a,self.cells,ID)
        self.assertEqual(r["roof_columns"],0)
