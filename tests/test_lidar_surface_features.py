import unittest
import numpy as np
from voxel_mapper.lidar_surface_features import PlaneMoments,unresolved_audit
class SurfaceTests(unittest.TestCase):
    def test_planar_slope_removed_and_roughness_detected(self):
        x,y=np.meshgrid([.1,.4,.7,.9],[.1,.4,.7,.9]);x=x.ravel();y=y.ravel()
        m=PlaneMoments(4);z=300+2*x-3*y
        m.add(np.zeros(16,int),x,y,z)
        m.add(np.ones(16,int),x,y,z+.15*np.tile([1,-1,1,-1],4))
        m.add(np.full(16,2),x,np.zeros(16),z)
        m.add(np.full(4,3),x[:4],y[:4],z[:4])
        r=m.finish(np.array([16,16,16,4]))
        self.assertLess(r[0],1e-5);self.assertGreater(r[1],.08)
        self.assertTrue(np.isnan(r[2]));self.assertTrue(np.isnan(r[3]))
    def test_gap_audit_exhaustive_and_no_overwrite(self):
        labels=np.array([[3,0,0,0,0,0]],np.uint8);paths=np.ones_like(labels,bool)
        polygons=np.array([[1,1,1,1,0,1]]);constraints=np.zeros_like(labels)
        blocked=np.array([[0,0,0,0,0,1]],bool)
        density=np.array([[3,np.nan,4,8,8,8]],float);rough=np.array([[np.nan,np.nan,np.nan,.02,.02,.02]])
        gap,r=unresolved_audit(labels,paths,polygons,constraints,blocked,density,rough)
        np.testing.assert_array_equal(gap,[[0,1,2,3,4,4]])
        self.assertEqual(sum(x['cells'] for x in r['categories']),5)
        self.assertEqual(r['material_assignments'],0)
