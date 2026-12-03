import unittest
from shapely.geometry import box,mapping
from voxel_mapper.heritage_scope import protected_building_shapes
class HeritageScopeTests(unittest.TestCase):
    def test_parent_building_is_protected_without_recursive_spread(self):
        def feature(i,g,**p):return {'id':i,'geometry':mapping(g),'properties':p}
        fs=[feature('ruin',box(0,0,10,10),historic='ruins',building='yes'),feature('main',box(12,0,100,20),building='yes'),feature('modern',box(102,0,110,10),building='yes')]
        shapes=dict(protected_building_shapes(fs,lambda x,y:(x,y)))
        self.assertEqual(set(shapes),{'ruin','main'})
        self.assertTrue(shapes['main'].contains(box(80,2,90,5)))
