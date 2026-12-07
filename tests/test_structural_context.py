import unittest
import numpy as np
from voxel_mapper.lidar_shells import local_shape_metrics,propose_structural_links,repair_lidar_canopy,structural_review_flags


class StructuralContextTests(unittest.TestCase):
    def test_review_flags_cover_both_directions_without_treating_sparse_points_as_labels(self):
        metrics={'planarity':np.array([.9,.1,np.nan]),'linearity':np.array([.1,.2,np.nan]),'roughness':np.array([.05,.5,np.nan]),'scattering':np.array([.01,.3,np.nan])}
        flags=structural_review_flags(np.array([0,10,10]),np.array([10,0,0]),np.array([10,10,10]),metrics,np.array([1,1,1]),np.array([-1,-1,-1]))
        self.assertEqual(flags['vegetation_structure_conflict'].tolist(),[True,False,False])
        self.assertEqual(flags['irregular_structure_class'].tolist(),[False,True,False])
        with self.assertRaisesRegex(ValueError,'source counts'):
            structural_review_flags([0],[0],[float('nan')],{k:[0.] for k in metrics},[-1],[-1])

    def test_canopy_closing_does_not_reinsert_a_verified_structure_collision(self):
        leaves={(x,y,z) for x in range(-1,2) for y in range(-1,2) for z in range(-1,2)}
        repaired,report=repair_lidar_canopy(leaves,(p for p in [(0,0,0)]),clearance=0)
        self.assertNotIn((0,0,0),repaired);self.assertIn((1,0,0),repaired)
        self.assertEqual(report['removed_structure_overlaps'],1);self.assertEqual(report['filled_enclosed_pinholes'],0)

    def test_context_overlap_is_unknown_and_ruin_columns_are_protected(self):
        from affine import Affine
        from shapely.geometry import box,LineString
        from tools.audit_structure_context import context_grids
        features=[(0,box(1,1,8,8),'building',True),(1,box(5,5,10,10),'building',False),(2,LineString([(12,0),(12,16)]),'ride',False)]
        g=context_grids(features,[0,0,16,16],Affine(1,0,0,0,-1,16))
        self.assertEqual(g['building'][10,6],-2);self.assertTrue(g['ruin'][10,6])
        self.assertEqual(g['building'][0,0],-1);self.assertEqual(g['ride'][8,12],2)

    def test_local_geometry_separates_lines_planes_and_sparse_unknowns(self):
        line=np.array([[x,0,0] for x in np.linspace(-2,2,17)])
        plane=np.array([[x,y,0] for x in np.linspace(-2,2,9) for y in np.linspace(-2,2,9)])
        l=local_shape_metrics(line);p=local_shape_metrics(plane)
        self.assertGreater(l['linearity'][8],.99);self.assertLess(l['planarity'][8],.01)
        self.assertGreater(p['planarity'][40],.8);self.assertLess(p['roughness'][40],1e-6)
        self.assertTrue(np.isnan(local_shape_metrics(line[:3])['linearity']).all())

    def plane(self):
        v=np.array([[x,10,z] for x in range(5) for z in range(5) if (x,z)!=(2,2)])
        metrics={'planarity':np.ones(len(v)),'linearity':np.zeros(len(v)),'roughness':np.zeros(len(v))}
        return v,v+.5,np.ones(len(v),np.int32),metrics,np.ones(len(v),bool),np.zeros(len(v),bool)

    def test_surface_connection_is_inferred_and_protected_openings_stay_open(self):
        v,a,f,m,p,l=self.plane()
        proposals=propose_structural_links(v,a,f,m,planar_anchors=p,linear_anchors=l)
        self.assertEqual([x['voxel'] for x in proposals],[[2,10,2]])
        self.assertFalse(proposals[0]['accepted_for_block_edits']);self.assertEqual(proposals[0]['geometry_type'],'inferred')
        self.assertEqual(propose_structural_links(v,a,f,m,planar_anchors=p,linear_anchors=l,protected_columns={(2,2)}),[])
        self.assertEqual(propose_structural_links(v,a,f,m,planar_anchors=p,linear_anchors=l,occupied={(2,10,2)}),[])
        f=np.arange(len(v),dtype=np.int32)
        self.assertEqual(propose_structural_links(v,a,f,m,planar_anchors=p,linear_anchors=l),[])

    def test_short_line_needs_four_same_feature_anchors(self):
        v=np.array([[x,10,0] for x in [0,1,3,4]])
        m={'planarity':np.zeros(4),'linearity':np.ones(4),'roughness':np.zeros(4)}
        args=dict(planar_anchors=np.zeros(4,bool),linear_anchors=np.ones(4,bool))
        p=propose_structural_links(v,v+.5,np.ones(4,np.int32),m,**args)
        self.assertEqual([x['voxel'] for x in p],[[2,10,0]])
        m['linearity'][0]=np.nan
        self.assertEqual(propose_structural_links(v,v+.5,np.ones(4,np.int32),m,**args),[])

    def test_large_wall_gap_is_not_closed_or_filled_recursively(self):
        v=np.array([[x,y,0] for x in range(8) for y in range(8) if not (2<=x<=5 and 2<=y<=5)])
        m={'planarity':np.ones(len(v)),'linearity':np.zeros(len(v)),'roughness':np.zeros(len(v))}
        self.assertEqual(propose_structural_links(v,v+.5,np.ones(len(v),np.int32),m,planar_anchors=np.ones(len(v),bool),linear_anchors=np.zeros(len(v),bool)),[])
