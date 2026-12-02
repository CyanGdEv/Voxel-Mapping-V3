import unittest
import numpy as np
from shapely.geometry import LineString,box,mapping
from voxel_mapper.extra_material_sources import route_observations,overture_features,gridrefs,line_seeds
class ExtraSourcesTests(unittest.TestCase):
    def test_route_scope(self):
        rows=route_observations("<h2>Gardens</h2><h3>Slope</h3><li>The slope surface is cracked tarmac.</li><h3>Walkway</h3><p>Surface is tarmac and loose stone chippings.</p><script>path concrete</script>")
        self.assertEqual(len(rows),2);self.assertEqual(rows[0]["section"],"Gardens / Slope");self.assertTrue(rows[0]["weathering_mentioned"]);self.assertTrue(rows[1]["mixed"]);self.assertFalse(rows[0]["may_assign_blocks"])
    def test_overture_fraction_and_broad_classes(self):
        f={"id":"a","geometry":mapping(LineString([(0,0),(.01,0)])),"properties":{"subtype":"road","road_surface":[{"value":"gravel","between":[.2,.6]},{"value":"paved","between":[.6,1]}]}}
        result=overture_features({"features":[f]},lambda x,y:(np.asarray(x)*100000,np.asarray(y)*100000),[0,-10,1001,10])
        self.assertEqual(len(result),2);self.assertAlmostEqual(result[0]["geometry"]["coordinates"][0][0],200,places=3);self.assertAlmostEqual(result[0]["geometry"]["coordinates"][-1][0],600,places=3)
    def test_grid(self):
        self.assertEqual(gridrefs([407170,343130,407750,343405]),["SK0743"])
    def test_lines_never_repaint_unrelated_polygon(self):
        from rasterio.features import rasterize
        from affine import Affine
        paths=np.ones((10,10),bool);labels=np.zeros((10,10),np.uint8);labels[2,3]=4
        areas=[{"geometry":mapping(box(0,0,5,10)),"properties":{}},{"geometry":mapping(box(5,0,10,10)),"properties":{}}]
        def cells(g,touched=False):return np.where(rasterize([(mapping(g),1)],out_shape=paths.shape,transform=Affine.identity(),all_touched=touched).astype(bool))
        ev=[{"geometry":LineString([(1,2.5),(4.5,2.5)]),"render_code":7},{"geometry":LineString([(6,5.5),(9,5.5)]),"render_code":None}]
        seed,conflict=line_seeds(None,ev,areas,cells,paths,labels,np.zeros_like(paths))
        self.assertEqual(seed[2,2],7);self.assertEqual(seed[2,3],0);self.assertTrue(conflict[2,3]);self.assertFalse(seed[:,5:].any())
