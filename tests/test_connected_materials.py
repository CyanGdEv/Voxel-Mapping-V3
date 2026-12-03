import unittest
import numpy as np
from shapely.geometry import box,LineString,mapping
from voxel_mapper.connected_materials import propagate,polygon_constraints,group
class ConnectedTests(unittest.TestCase):
    def test_crossing_boundaries_and_surface_constraints(self):
        ids=np.array([[1]*4+[2]*4+[3]*4+[4]*4],np.int32)
        paths=ids>0;labels=np.zeros(ids.shape,np.uint8);labels[0,0]=3
        constraints=np.array([[1]*8+[2]*4+[1]*4],np.uint8)
        out,dist,crossed,ties,r=propagate(labels,ids,paths,~paths,constraints,np.zeros_like(labels,float),{(1,2),(2,3),(3,4)})
        np.testing.assert_array_equal(out,[[3]*8+[0]*8])
        self.assertEqual(r["cross_polygon_cells"],4);self.assertEqual(dist[0,7],7)
    def test_no_edge_no_cross_and_height_barrier(self):
        ids=np.array([[1,1,2,2,3,3]],np.int32);paths=ids>0;labels=np.array([[7,0,0,0,0,0]],np.uint8)
        heights=np.array([[0,0,0,0,2,2]],float);constraints=np.full_like(labels,2)
        out,*_=propagate(labels,ids,paths,~paths,constraints,heights,{(1,2),(2,3)})
        np.testing.assert_array_equal(out,[[7,7,7,7,0,0]])
        out,*_=propagate(labels,ids,paths,~paths,constraints,heights,set())
        np.testing.assert_array_equal(out,[[7,7,0,0,0,0]])
    def test_no_reset_and_no_overwrite(self):
        ids=np.array([[1,1,2,2,3,3,3]],np.int32);paths=ids>0
        labels=np.array([[1,0,0,0,0,0,3]],np.uint8)
        out,dist,crossed,ties,r=propagate(labels,ids,paths,~paths,np.zeros_like(labels),np.zeros_like(labels,float),{(1,2),(2,3)},max_distance=2)
        np.testing.assert_array_equal(out,[[1,1,1,0,3,3,3]])
        self.assertEqual(dist[0,2],2)
    def test_network_match_only_valid_grade_and_surface(self):
        areas=[{"geometry":mapping(box(0,0,4,4)),"properties":{"DescriptiveGroup":"Path"}},{"geometry":mapping(box(4,0,8,4)),"properties":{"DescriptiveGroup":"Path"}},{"geometry":mapping(box(8,0,12,4)),"properties":{"DescriptiveGroup":"Path"}}]
        ids=np.array([[1,2,3]],np.int32)
        f=lambda a,b,grade:{"geometry":mapping(LineString([(a,2),(b,2)])),"properties":{"surfacetype":"Made Unsealed","startgradeseparation":grade,"endgradeseparation":grade}}
        grid,pairs,r=polygon_constraints(areas,{"pathlink":[f(.3,7.7,0),f(4.3,11.7,1)]},ids)
        self.assertEqual(pairs,{(1,2)});np.testing.assert_array_equal(grid,[[2,2,0]])
        self.assertEqual(group("Made Unknown"),0);self.assertEqual(group("Unmade"),3)
    def test_incompatible_seed_preserved_not_spread(self):
        labels=np.array([[3,0,0]],np.uint8);ids=np.ones_like(labels);paths=ids>0
        out,*_=propagate(labels,ids,paths,~paths,np.full_like(labels,2),np.zeros_like(labels,float),set())
        np.testing.assert_array_equal(out,[[3,0,0]])
