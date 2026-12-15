import unittest
from voxel_mapper.canopy_geometry_pilot import reconstruct_tree


class CanopyPilotTests(unittest.TestCase):
    def setUp(self):
        self.crown={(x,y,z) for x in range(-3,4)
                    for y in range(5,9) for z in range(-2,3)
                    if x*x+z*z<=10}
        self.root=(0,1,0)

    def test_preserve_measured_foliage_and_provenance(self):
        r=reconstruct_tree(self.crown,self.root)
        wood=r.logs|r.fences
        self.assertTrue(r.logs)
        self.assertTrue(r.fences)
        self.assertEqual(r.measured_foliage,self.crown)
        self.assertEqual(r.leaves|r.replaced_by_wood|r.withheld_foliage,self.crown)
        self.assertFalse(r.leaves & wood)
        self.assertFalse(r.logs & r.fences)
        self.assertIn(self.root,wood)

    def test_connected_skeleton(self):
        r=reconstruct_tree(self.crown,self.root)
        wood=r.logs|r.fences
        visited={self.root}
        frontier=[self.root]
        while frontier:
            x,y,z=frontier.pop()
            for p in ((x+1,y,z),(x-1,y,z),(x,y+1,z),(x,y-1,z),
                      (x,y,z+1),(x,y,z-1)):
                if p in wood and p not in visited:
                    visited.add(p)
                    frontier.append(p)
        self.assertEqual(visited,wood)

    def test_clearance_and_blocked_root(self):
        protected={(1,6,0),(0,2,0),(0,3,0)}
        r=reconstruct_tree(self.crown,self.root,protected)
        self.assertFalse((r.logs|r.fences|r.leaves)&protected)
        self.assertEqual(r.withheld_foliage,{(1,6,0)})
        self.assertEqual(r.status,"partial_review")
        r=reconstruct_tree(self.crown,self.root,{self.root})
        self.assertEqual(r.status,"empty_or_blocked_root")
        self.assertFalse(r.logs|r.fences)

    def test_disconnected_lobe_is_not_invented(self):
        remote={(30,7,0),(31,7,0)}
        r=reconstruct_tree(self.crown|remote,self.root)
        self.assertEqual(r.status,"partial_review")
        self.assertTrue(r.unserved_targets)
        self.assertTrue(remote<=r.leaves)
        self.assertFalse(any(p[0]>10 for p in r.logs|r.fences))

    def test_small_tree_uses_fences(self):
        r=reconstruct_tree({(0,3,0),(1,3,0),(0,4,0)},self.root)
        self.assertFalse(r.logs)
        self.assertIn(self.root,r.fences)

    def test_deterministic_for_unordered_input(self):
        a=reconstruct_tree(sorted(self.crown),self.root,seed="a")
        b=reconstruct_tree(sorted(self.crown,reverse=True),self.root,seed="a")
        self.assertEqual(a,b)

    def test_invalid_or_excessive_data(self):
        with self.assertRaises(ValueError):
            reconstruct_tree([(0,1.2,0)],self.root)
        with self.assertRaises(ValueError):
            reconstruct_tree(self.crown,self.root,max_cells=5)
        r=reconstruct_tree({(0,90,0)},self.root)
        self.assertEqual(r.status,"height_budget_review")


if __name__=="__main__":
    unittest.main()
