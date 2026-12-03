import unittest
import numpy as np
from voxel_mapper.boundary_repair import repair,EMPTY
class BoundaryRepairTests(unittest.TestCase):
    def test_aligned_three_cell_gap_and_heights(self):
        g=np.full((16,16),60,np.int16);top=np.full_like(g,EMPTY);p=np.zeros_like(g,bool)
        top[5,1:4]=62;top[5,7:10]=64
        a,r=repair(top,g,p)
        self.assertTrue(np.all(a[5,4:7]!=EMPTY))
        self.assertEqual(a[5,4],62);self.assertEqual(a[5,6],64)
        self.assertEqual(r["added_columns"],3)
    def test_protected_gap_remains_open(self):
        g=np.full((16,16),60,np.int16);top=np.full_like(g,EMPTY);p=np.zeros_like(g,bool)
        top[5,1:4]=62;top[5,7:10]=62;p[5,5]=True
        a,r=repair(top,g,p);self.assertTrue(np.array_equal(a,top))
    def test_parallel_not_joined_and_no_wrap(self):
        g=np.full((16,16),60,np.int16);top=np.full_like(g,EMPTY);p=np.zeros_like(g,bool)
        top[2:12,3]=62;top[2:12,6]=62;top[0,0:3]=62;top[0,14:16]=62
        a,r=repair(top,g,p);self.assertTrue(np.all(a[3:11,4:6]==EMPTY));self.assertTrue(np.all(a[0,3:14]==EMPTY))
    def test_diagonal_corner_and_protected_corner(self):
        g=np.full((16,16),60,np.int16);top=np.full_like(g,EMPTY);p=np.zeros_like(g,bool)
        top[4,4]=62;top[5,5]=62;p[4,5]=True
        a,r=repair(top,g,p);self.assertEqual(a[5,4],62);self.assertEqual(a[4,5],EMPTY)
        self.assertEqual(r["diagonal_join_columns"],1)
    def test_large_gap_not_guessed(self):
        g=np.full((16,16),60,np.int16);top=np.full_like(g,EMPTY);p=np.zeros_like(g,bool)
        top[4,1:3]=62;top[4,8:10]=62
        a,r=repair(top,g,p);self.assertTrue(np.array_equal(a,top))
