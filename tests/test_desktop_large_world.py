import unittest
from voxel_mapper.studio.large_world import partition

class LargeWorldTests(unittest.TestCase):
    def test_large_grid_and_seams(self):
        p=partition([400000,340000,405008,345008])
        self.assertEqual(p["area_m2"],5008**2)
        self.assertEqual(p["region_count"],25)
        self.assertEqual(p["chunks"],313**2)
        seen=set()
        for r in p["regions"]:
            w,s,e,n=r["core_bounds_bng"]
            x,z=r["chunk_offset"]
            self.assertEqual((x,z),((w-400000)//16,(345008-n)//16))
            owned={(a,b) for a in range(x,x+(e-w)//16) for b in range(z,z+(n-s)//16)}
            self.assertFalse(seen&owned);seen.update(owned)
            self.assertLessEqual((r["context_bounds_bng"][2]-r["context_bounds_bng"][0])*(r["context_bounds_bng"][3]-r["context_bounds_bng"][1]),4000000)
        self.assertEqual(len(seen),p["chunks"])
        self.assertFalse(p["generation_enabled"])
        self.assertEqual(p,partition([400000,340000,405008,345008]))
    def test_invalid(self):
        for b in ([0,0,17,16],[0,0,0,16],[0,0,700000,1300000]):
            with self.assertRaises(ValueError):partition(b)
        with self.assertRaises(ValueError):partition([0,0,16,16],core=2048)
    def test_north_to_south(self):
        p=partition([0,0,2048,2048])
        self.assertEqual(p["regions"][0]["core_bounds_bng"],[0,1024,1024,2048])
        self.assertEqual(p["regions"][-1]["chunk_offset"],[64,64])
