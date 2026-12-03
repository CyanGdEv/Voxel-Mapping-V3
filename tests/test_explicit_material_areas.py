import unittest
import numpy as np
from shapely.geometry import box,mapping
from rasterio.features import rasterize
from affine import Affine
from voxel_mapper.explicit_material_areas import correction_mask
class ExplicitAreaTests(unittest.TestCase):
    def test_scope(self):
        areas=[]
        for i,(g,kind) in enumerate([(box(1,1,3,3),'Path'),(box(3,1,5,3),'Road Or Track'),(box(5,1,7,3),'Path'),(box(8,1,9,3),'Path')],1):
            areas.append({'geometry':mapping(g),'properties':{'TOID':str(i),'DescriptiveGroup':kind}})
        ids=rasterize([(f['geometry'],i) for i,f in enumerate(areas,1)],out_shape=(10,10),transform=Affine.identity())
        def cells(g,touched=False):return np.where(rasterize([(mapping(g),1)],out_shape=ids.shape,transform=Affine.identity(),all_touched=touched))
        c={'gardens_envelope_bng':[0,0,6,6],'weathered_route_toids':['4']}
        mask,r=correction_mask(areas,cells,ids>0,ids,{'park':'alton-towers'},c)
        np.testing.assert_array_equal(mask,(ids==1)|(ids==4))
        self.assertEqual(r['partially_intersecting_paths_excluded'],1)
        mask,_=correction_mask(areas,cells,ids>0,ids,{'park':'chessington'},c);self.assertFalse(mask.any())
