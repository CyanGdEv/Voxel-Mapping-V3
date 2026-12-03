import importlib.util
import unittest

import numpy as np

from voxel_mapper.lidar_shells import fit_surface_planes,triangulated_surface_gaps,potential_surface_openings
from tools.repair_park_facades import vertical_support


@unittest.skipUnless(importlib.util.find_spec('scipy'),'optional GIS runtime')
class FacadeTests(unittest.TestCase):
    def angled(self):
        y,z=np.indices((10,12));y=y.ravel()+10.5;z=z.ravel()+.5
        return np.column_stack([30+.8*(y-10)+.3*z,y,z])

    def test_oblique_and_sloping_face_keeps_normal_and_wall_semantics(self):
        p=self.angled();hole=(p[:,1]>13)&(p[:,1]<16)&(p[:,2]>4)&(p[:,2]<7)
        original=p[~hole];expected=np.array([1,-.8,-.3]);expected/=np.linalg.norm(expected)
        fits=fit_surface_planes(original,normal_filter=lambda n:abs(n@expected)>.98)
        self.assertEqual(len(fits),1);plane=fits[0]
        self.assertGreater(abs(plane['normal']@expected),.999)
        self.assertGreater(abs(plane['normal'][1]),.4)
        busy=set(map(tuple,np.floor(original).astype(int)))
        rows=triangulated_surface_gaps(original,plane,occupied=busy,allowed=lambda p,r:not r,
            close_quantization_cracks=True,surface_kind='wall',max_edge_m=4,max_reach_m=1.75)
        self.assertGreater(len(rows),0)
        for row in rows:
            self.assertEqual(row['surface'],'wall');self.assertNotIn(tuple(row['voxel']),busy)
            self.assertLessEqual(row['max_triangle_edge_m'],4)
            self.assertLessEqual(row['nearest_anchor_m'],1.75)
            residual=abs((np.array(row['voxel'])+.5-plane['centre'])@plane['normal'])
            self.assertLessEqual(residual,.5*np.abs(plane['normal']).sum()+1e-8)

    def test_multiple_facets_remain_separate_and_no_axis_snap(self):
        y,z=np.indices((10,10));y=y.ravel()+10.5;z=z.ravel()+.5
        a=np.column_stack([20+.3*z,y,z]);b=np.column_stack([40+.7*z+.5*(y-10),y,z])
        fits=fit_surface_planes(np.concatenate([a,b]),normal_filter=lambda n:abs(n[1])<.8)
        self.assertEqual(len(fits),2)
        self.assertTrue(all(np.count_nonzero(abs(x['normal'])>.05)>=2 for x in fits))
        self.assertTrue(all(x['rmse_m']<.001 for x in fits))

    def test_potential_rectangular_opening_is_excluded_from_interpolation(self):
        y,z=np.indices((9,10));p=np.column_stack([np.full(y.size,20.2),y.ravel()+10.5,z.ravel()+.5])
        hole=(p[:,1]>=13)&(p[:,1]<15)&(p[:,2]>=4)&(p[:,2]<6);p=p[~hole]
        plane=fit_surface_planes(p,normal_filter=lambda n:abs(n[1])<.1)[0]
        axes,keep=potential_surface_openings(p,plane)
        self.assertEqual(len(keep),4)
        rows=triangulated_surface_gaps(p,plane,occupied=set(map(tuple,np.floor(p).astype(int))),
            allowed=lambda v,r:tuple(np.floor(v[axes]).astype(int))not in keep,
            close_quantization_cracks=True,surface_kind='wall',max_edge_m=4,max_reach_m=1.75)
        self.assertTrue(all(tuple(np.array(row['voxel'])[axes])not in keep for row in rows))

    def test_roof_line_does_not_establish_a_facade(self):
        p=np.column_stack([np.arange(20.),np.full(20,15.),np.zeros(20)])
        self.assertEqual(vertical_support(p,np.array([1.,0]),np.zeros(2)),[])
        self.assertEqual(fit_surface_planes(p,normal_filter=lambda n:abs(n[1])<.8),[])

    def test_door_zone_and_empty_evidence_gate_leave_candidates_unplaced(self):
        p=self.angled();plane=fit_surface_planes(p,normal_filter=lambda n:abs(n[1])<.8)[0]
        rows=triangulated_surface_gaps(p,plane,occupied=(),allowed=lambda v,r:False,close_quantization_cracks=True,surface_kind='wall')
        self.assertEqual(rows,[])


class FacadeAnchorProofTests(unittest.TestCase):
    def test_context_anchors_bind_raw_colours_without_relabelling(self):
        from voxel_mapper.raw_preview import source_anchor_blocks,colour
        arrays={'point_chunk':np.array([0,0,0]),'point_x':np.array([1,2,3]),'point_z':np.array([4,5,6]),'point_y':np.array([10,11,12]),'point_colour':np.array([colour('white'),colour('green'),colour('magenta')])}
        xyz=np.array([[1.2,10.3,4.4],[2.2,11.3,5.4],[3.2,12.3,6.4]])
        expected=['minecraft:white_concrete','minecraft:green_concrete','minecraft:magenta_concrete']
        self.assertEqual(source_anchor_blocks(arrays,16,16,xyz),expected)
        with self.assertRaisesRegex(ValueError,'unique measured'):source_anchor_blocks(arrays,16,16,np.array([[4.,10,4]]))
        with self.assertRaisesRegex(ValueError,'outside'):source_anchor_blocks(arrays,16,16,np.array([[20.,10,4]]))
        # Source colours remain unchanged and carry no accepted wall targets.
        self.assertEqual(arrays['point_colour'].tolist(),[colour('white'),colour('green'),colour('magenta')])


    @unittest.skipUnless(importlib.util.find_spec('shapely'),'optional vector geometry runtime')
    def test_untagged_ruin_neighbour_and_historic_structure_require_review(self):
        from shapely.geometry import box
        from tools.repair_park_facades import heritage_review_features
        info=lambda i,ruin=False,tags=None:{'id':i,'ruin':ruin,'tags':tags or {}}
        features=[(info(1,True,{'historic':'ruins'}),box(0,0,10,10)),
                  (info(2),box(13,0,20,10)),(info(3),box(40,0,50,10)),
                  (info(4,False,{'historic':'fort'}),box(100,0,110,10))]
        self.assertEqual(heritage_review_features(features),{1,2,4})
        with self.assertRaises(ValueError):heritage_review_features(features,distance_m=100)

    def test_full_voxel_stays_above_door_zone_after_sloped_plane_sampling(self):
        from tools.repair_park_facades import facade_voxel_clearance
        # A fitted point at height 2.9m can land in a block whose bottom is only
        # 2m high. The whole block must be withheld, even if the sample passed.
        rows=[{'voxel':[0,2,0]},{'voxel':[0,3,0]}]
        result=facade_voxel_clearance(rows,np.array([[98.4]]),98)
        self.assertEqual(result,[{'voxel':[0,3,0]}])
        self.assertEqual(facade_voxel_clearance(rows,np.array([[np.nan]]),98),[])
