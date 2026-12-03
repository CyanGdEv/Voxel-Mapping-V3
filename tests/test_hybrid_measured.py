import unittest,json
import numpy as np
from voxel_mapper.hybrid_measured import fit_measured
from voxel_mapper.metric_forest import integrate,connected_to_root
from tools.generate_surveyed_park import ID
class MeasuredHybridTests(unittest.TestCase):
    def test_measured_tree_root_height_and_palette(self):
        z,x=np.indices((23,23));g=np.full(z.shape,63)
        s=np.full(z.shape,78.);zone=(x-11)**2+(z-11)**2<=49
        blocked=np.zeros_like(zone);blocked[:,18:]=True
        paths=np.zeros_like(zone);paths[:,15]=True
        b,r=fit_measured({"x":11,"z":11,"width_m":15},zone,g,s,seed=7310,blocked=blocked,headroom=paths)
        self.assertTrue(b,r);self.assertEqual(r["style"],"hybrid_measured_v1")
        self.assertEqual(b,connected_to_root(b,tuple(r["origin_xyz"])))
        self.assertGreater(r["log_blocks"],0);self.assertGreater(r["fence_blocks"],0);self.assertGreater(r["slab_blocks"],0)
        self.assertTrue(all(zone[z,x] and not blocked[z,x] and y<round(s[z,x]) and y>g[z,x] and (not paths[z,x] or y>=g[z,x]+3) for x,y,z in b))
        self.assertTrue(all(n in ID for n in b.values()));json.dumps(r)
    def test_park_integration_uses_hybrid_only(self):
        z,x=np.indices((32,32));g=np.full(z.shape,63);s=np.full(z.shape,77.);zone=(x-16)**2+(z-16)**2<=49
        a={k:np.full(g.shape,-32768,np.int16) for k in ("roof_y","wall_top","boundary_top","canopy_y","trunk_top")}
        a["canopy_y"][zone]=76
        a.update(ground_y=g.copy(),ground_material=np.full(g.shape,ID["grass_block"]),surface_classes=np.zeros(g.shape,np.uint8))
        r=integrate(a,g,s,vertical_offset=0,block_ids=ID,renderer="hybrid")
        self.assertGreater(r["hybrid_trees"],0);self.assertEqual(r["hybrid_trees"],r["generated_trees"])
        self.assertGreater(r["slab_blocks"],0);self.assertEqual(r["algorithm"],"hybrid_measured_v1")
        self.assertTrue(np.array_equal(a["ground_y"],g));self.assertTrue(np.all(a["ground_material"]==ID["grass_block"]))
        self.assertTrue(all(zone[z,x] and y<77 for x,y,z in a["forest_xyz"]));json.dumps(r)
    def test_no_pole_for_isolated_tall_return(self):
        g=np.full((5,5),63);s=g+24.;zone=np.zeros_like(g,bool);zone[2,2]=True
        b,r=fit_measured({"x":2,"z":2,"width_m":1},zone,g,s)
        self.assertFalse(b)
