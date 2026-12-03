import unittest
import numpy as np
from voxel_mapper.metric_forest import canopy_targets,fit_tree,integrate,connected_to_root
from tools.generate_surveyed_park import ID

class CanopyFirstTests(unittest.TestCase):
    def test_competing_peaks_do_not_swallow_other_crown(self):
        z,x=np.indices((31,31));g=np.zeros_like(z,float)
        s=np.maximum(14-np.hypot(x-9,z-15),12-np.hypot(x-22,z-15));mask=s>=3
        targets,zones=canopy_targets(g,s,mask)
        self.assertGreaterEqual(len(targets),2)
        self.assertTrue(np.all(zones[mask]>0))
        self.assertNotEqual(zones[15,9],zones[15,22])
        self.assertGreater(np.count_nonzero(zones==zones[15,22]),25)

    def test_crown_envelope_root_and_protected_headroom(self):
        z,x=np.indices((21,21));g=np.full((21,21),63)
        s=63+np.maximum(0,15-1.1*np.hypot(x-10,z-10))
        mask=(s-g)>=5;path=np.zeros_like(mask);path[:,10]=True
        blocked=np.zeros_like(mask);blocked[:,14:]=True
        t={"x":10,"z":10,"width_m":19}
        blocks,r=fit_tree(t,mask,g,s,seed=23,blocked=blocked,headroom=path)
        self.assertTrue(blocks)
        root=tuple(r["origin_xyz"]);self.assertFalse(path[root[2],root[0]])
        self.assertEqual(blocks,connected_to_root(blocks,root))
        for (x,y,z),b in blocks.items():
            self.assertTrue(mask[z,x]);self.assertFalse(blocked[z,x]);self.assertLessEqual(y+1,round(s[z,x]))
            if path[z,x]:self.assertGreaterEqual(y,g[z,x]+3)
        self.assertGreater(r["leaf_to_wood_ratio"],3)
        self.assertGreaterEqual(r["crown_coverage"],.5)
        self.assertEqual(blocks,fit_tree(t,mask,g,s,seed=23,blocked=blocked,headroom=path)[0])
        self.assertNotEqual(blocks,fit_tree(t,mask,g,s,seed=24,blocked=blocked,headroom=path)[0])

    def test_integration_no_flat_fallback_and_ground_unchanged(self):
        shape=(32,32);z,x=np.indices(shape);g=np.full(shape,63)
        surface=g+np.maximum(0,12-np.hypot(x-15,z-15));mask=surface-g>=3
        a={k:np.full(shape,-32768,np.int16) for k in ("roof_y","wall_top","boundary_top","canopy_y","trunk_top")}
        a["canopy_y"][mask]=np.rint(surface[mask]).astype(np.int16)-1
        a.update(ground_y=g.copy(),ground_material=np.full(shape,ID["grass_block"]),surface_classes=np.zeros(shape,np.uint8))
        original=a["ground_material"].copy()
        r=integrate(a,g,surface,vertical_offset=0,block_ids=ID,seed=23)
        self.assertGreater(r["generated_trees"],0)
        self.assertTrue(np.all(a["canopy_y"][mask]==-32768))
        self.assertTrue(np.array_equal(a["ground_material"],original))
        self.assertEqual(a["forest_chunk_offsets"][-1],len(a["forest_xyz"]))
        self.assertEqual(len(a["forest_xyz"]),len(set(map(tuple,a["forest_xyz"]))))
        first=a["forest_xyz"].copy()
        integrate(a,g,surface,vertical_offset=0,block_ids=ID,seed=23)
        self.assertTrue(np.array_equal(first,a["forest_xyz"]))
