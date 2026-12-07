import json,unittest
import numpy as np
from voxel_mapper.metric_forest import fit_tree,connected_to_root
from voxel_mapper.crown_quality import footprint_quality,shape_quality
from voxel_mapper.canopy_recovery import recover
class CrownQualityTests(unittest.TestCase):
    def test_tall_single_column_and_sheet_are_not_trees(self):
        g=np.full((16,16),63);s=np.full(g.shape,87.)
        for cells in ([(8,8)],[(8,x) for x in range(3,13)]):
            mask=np.zeros(g.shape,bool)
            for z,x in cells:mask[z,x]=True
            b,r=fit_tree({"x":8,"z":8,"width_m":len(cells)},mask,g,s)
            self.assertFalse(b);self.assertEqual(r["status"],"withheld_implausible_narrow_crown")
    def test_broadleaf_and_conifer_stay_inside_measured_envelope(self):
        z,x=np.indices((21,21));g=np.full(z.shape,63)
        for width,height in [(6,19),(10,12)]:
            d=np.hypot(x-10,z-10);mask=d<=width/2
            s=63+height-np.floor(d*.7)
            b,r=fit_tree({"x":10,"z":10,"width_m":width},mask,g,s,seed=7310)
            self.assertTrue(b,r);self.assertTrue(r["shape_quality"]["plausible"])
            self.assertTrue(all(mask[z,x] and y<round(s[z,x]) for x,y,z in b))
            self.assertEqual(b,connected_to_root(b,tuple(r["origin_xyz"])))
    def test_recovery_report_is_json_serializable(self):
        g=np.zeros((5,5),int);s=g+8;mask=np.ones_like(g,bool);blocked=np.zeros_like(mask)
        b={(2,6,2):"oak_leaves"}
        r=recover(b,mask,g,s,blocked,blocked)
        json.dumps(r)
    def test_pole_cap_rejected(self):
        b={(0,y,0):"oak_fence" for y in range(20)};b[(0,20,0)]="oak_leaves"
        self.assertFalse(shape_quality(b,(0,0,0),21)["plausible"])
