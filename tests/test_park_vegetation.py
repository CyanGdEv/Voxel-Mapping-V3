import unittest
import numpy as np
from voxel_mapper.park_vegetation import guide
from voxel_mapper.metric_forest import fit_tree
class ParkVegetationTests(unittest.TestCase):
    def test_guide_gates_context_epoch_proxy_and_structures(self):
        shape=(4,4);g=np.full(shape,63.);s=g+10
        a={"dated_ground_odn":g.copy(),"vegetation_low_odn":np.full(shape,65),"vegetation_high_odn":np.full(shape,72),"supported_vertical_cells":np.full(shape,3),"structure_context":np.zeros(shape,bool)}
        context=np.ones(shape,bool);context[0,0]=False
        protect=np.zeros(shape,bool);protect[0,1]=True;a["dated_ground_odn"][0,2]+=1;a["vegetation_high_odn"][0,3]=90;a["structure_context"][1,0]=True
        bottom,r=guide(a,g,s,context,protect,np.zeros(shape,bool),0)
        self.assertEqual(r["accepted_context_columns"],11)
        self.assertTrue(np.all(bottom[0]==32767));self.assertEqual(bottom[1,0],32767);self.assertEqual(bottom[2,2],65)
    def test_observed_low_return_deepens_crown_without_blocking_path(self):
        z,x=np.indices((15,15));g=np.full((15,15),63);s=np.full((15,15),74.)
        zone=(x-7)**2+(z-7)**2<=25;t={"x":7,"z":7,"width_m":11}
        low=np.full(zone.shape,65);path=np.zeros_like(zone);path[:,9]=True
        base,_=fit_tree(t,zone,g,s,seed=10,headroom=path)
        guided,_=fit_tree(t,zone,g,s,seed=10,headroom=path,observed_bottom=low)
        self.assertTrue(base and guided)
        self.assertGreater(sum(y<=67 and b.endswith("_leaves") for (x,y,z),b in guided.items()),sum(y<=67 and b.endswith("_leaves") for (x,y,z),b in base.items()))
        self.assertTrue(all(not path[z,x] or y>=66 for x,y,z in guided))
