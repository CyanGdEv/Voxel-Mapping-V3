import unittest
import numpy as np
from voxel_mapper.canopy_recovery import recover
from voxel_mapper.metric_forest import fit_tree,connected_to_root
class ConnectedCrownTests(unittest.TestCase):
    def test_connected_overhang_no_unobserved_or_protected_voxels(self):
        shape=(16,16);g=np.full(shape,63);s=np.full(shape,71.)
        observed=np.zeros(shape,bool);observed[8,3:13]=True;observed[7,3]=True
        protected=np.zeros(shape,bool);protected[8,9]=True
        path=np.zeros(shape,bool);path[8,4:]=True
        root=(3,64,8);blocks={(3,y,8):"oak_log" for y in range(64,68)}
        blocks[(3,68,8)]="oak_leaves";blocks[(3,69,8)]="oak_leaves"
        before=dict(blocks);r=recover(blocks,observed,g,s,protected,path,max_distance=6)
        self.assertGreater(r["recovered_columns"],0)
        self.assertEqual(r["recovered_path_overhang_columns"],5)
        self.assertEqual(connected_to_root(blocks,root),blocks)
        self.assertTrue(all(blocks[p]==b for p,b in before.items()))
        self.assertTrue(all(observed[z,x] and not protected[z,x] and (not path[z,x] or y>=66) and y<=70 for x,y,z in blocks))
        self.assertFalse(any(x>=9 for x,y,z in blocks))
    def test_no_floating_shell_for_isolated_path_canopy(self):
        g=np.zeros((4,4),int);s=g+9;obs=np.ones_like(g,bool);blocks={}
        r=recover(blocks,obs,g,s,np.zeros_like(obs),obs)
        self.assertFalse(blocks);self.assertEqual(r["recovered_columns"],0)
    def test_small_tree_retains_leaf_top(self):
        g=np.full((3,3),63);s=g+5.;zone=np.zeros((3,3),bool);zone[1,1]=True
        b,r=fit_tree({"x":1,"z":1,"width_m":1},zone,g,s)
        self.assertTrue(b);self.assertTrue(b[(1,67,1)].endswith("_leaves"))
