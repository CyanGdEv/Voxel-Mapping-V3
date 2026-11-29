import importlib.util
import unittest

import numpy as np

from voxel_mapper.lidar_shells import fit_surface_planes,triangulated_surface_gaps


@unittest.skipUnless(importlib.util.find_spec('scipy'),'optional GIS runtime')
class BuildingSurfaceTests(unittest.TestCase):
    def roof(self,hole=1):
        x,z=np.indices((12,12));p=np.column_stack([x.ravel()+.5,10+.1*x.ravel(),z.ravel()+.5])
        missing=(abs(p[:,0]-6)<=hole)&(abs(p[:,2]-6)<=hole)
        return p[~missing],p[missing]

    def test_measured_roof_interpolates_bracketed_hole_without_extrapolation(self):
        p,heldout=self.roof()
        planes=fit_surface_planes(p);self.assertEqual(len(planes),1)
        plane=planes[0];busy={tuple(v)for v in np.floor(p).astype(int)}
        rows=triangulated_surface_gaps(p,plane,occupied=busy,allowed=lambda p,r:r)
        self.assertEqual({tuple(r['voxel'])for r in rows},{tuple(v)for v in np.floor(heldout).astype(int)})
        self.assertTrue(all(r['max_triangle_edge_m']<=8 and r['nearest_anchor_m']<=3 for r in rows))
        # Every anchor belongs to the original measurement, not to a new fill.
        for row in rows:
            for a in row['anchor_xyz']:self.assertTrue(np.any(np.all(p==a,axis=1)))

    def test_openings_occupied_and_dsm_veto_are_preserved(self):
        p,heldout=self.roof();plane=fit_surface_planes(p)[0]
        busy={tuple(v)for v in np.floor(p).astype(int)}
        targets=np.floor(heldout).astype(int);protected={(int(v[0]),int(v[2]))for v in targets}
        self.assertEqual(triangulated_surface_gaps(p,plane,occupied=busy,protected=protected,allowed=lambda p,r:True),[])
        self.assertEqual(triangulated_surface_gaps(p,plane,occupied=busy,allowed=lambda p,r:False),[])
        busy|={tuple(v)for v in targets}
        self.assertEqual(triangulated_surface_gaps(p,plane,occupied=busy,allowed=lambda p,r:True),[])

    def test_large_gap_and_line_do_not_establish_missing_surface(self):
        p,_=self.roof(hole=5);planes=fit_surface_planes(p)
        rows=triangulated_surface_gaps(p,planes[0],occupied=set(map(tuple,np.floor(p).astype(int))),allowed=lambda p,r:True,max_edge_m=3,max_reach_m=1)
        self.assertNotIn([5,10,5],[row['voxel']for row in rows])
        self.assertTrue(all(row['max_triangle_edge_m']<=3 for row in rows))
        p=np.column_stack([np.arange(30.),np.full(30,10.),np.zeros(30)])
        self.assertEqual(fit_surface_planes(p),[])
        with self.assertRaises(ValueError):triangulated_surface_gaps(p,{'normal':[0,1,0],'centre':[0,10,0],'rmse_m':0},occupied=(),allowed=lambda p,r:True,max_edge_m=20)

    def test_two_roof_planes_are_separate_and_foliage_scatter_not_solidified(self):
        x,z=np.indices((12,12));p=np.column_stack([x.ravel()+.5,10+abs(x.ravel()-5.5)*.5,z.ravel()+.5])
        fits=fit_surface_planes(p)
        self.assertEqual(len(fits),2)
        self.assertTrue(all(f['rmse_m']<.01 for f in fits))
        # A very sparse, widely spaced random cloud cannot bridge its interior.
        rng=np.random.default_rng(3);q=rng.uniform(0,100,(20,3))
        self.assertEqual(fit_surface_planes(q),[])

    def test_quantized_sloped_roof_is_supercovered_without_solid_extrusion(self):
        x,z=np.indices((10,10));p=np.column_stack([x.ravel()+.5,10+.8*(x.ravel()+.5),z.ravel()+.5])
        plane=fit_surface_planes(p)[0];busy=set(map(tuple,np.floor(p).astype(int)))
        rows=triangulated_surface_gaps(p,plane,occupied=busy,allowed=lambda p,r:r,close_quantization_cracks=True)
        self.assertGreater(len(rows),10)
        normal=plane['normal'];centre=plane['centre']
        for r in rows:
            self.assertNotIn(tuple(r['voxel']),busy)
            residual=abs((np.array(r['voxel'])+.5-centre)@normal)
            self.assertLessEqual(residual,.5*np.abs(normal).sum()+1e-8)
            self.assertLessEqual(r['max_triangle_edge_m'],8)
        x,z=np.indices((10,10));flat=np.column_stack([x.ravel()+.5,np.full(x.size,10.2),z.ravel()+.5])
        plane=fit_surface_planes(flat)[0]
        self.assertEqual(triangulated_surface_gaps(flat,plane,occupied=set(map(tuple,np.floor(flat).astype(int))),allowed=lambda p,r:True,close_quantization_cracks=True),[])

    def test_vertical_facade_has_strict_short_gap_limits(self):
        y,z=np.indices((8,8));p=np.column_stack([np.full(y.size,20.2),y.ravel()+10.5,z.ravel()+.5])
        hole=(p[:,1]==13.5)&(p[:,2]==3.5);held=p[hole];p=p[~hole]
        plane=fit_surface_planes(p)[0]
        rows=triangulated_surface_gaps(p,plane,occupied=set(map(tuple,np.floor(p).astype(int))),allowed=lambda p,r:not r,max_edge_m=2.5,max_reach_m=1.25)
        self.assertEqual([r['voxel']for r in rows],np.floor(held).astype(int).tolist())
        self.assertTrue(all(r['surface']=='wall'for r in rows))
