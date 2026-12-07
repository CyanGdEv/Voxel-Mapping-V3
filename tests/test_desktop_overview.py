import tempfile
import unittest
from pathlib import Path
import numpy as np
from voxel_mapper.studio.preview_stream import OverviewWriter,overview_step,overview_cells,metadata,COMPACT
P=[{"id":1,"name":"air"},{"id":2,"name":"stone"},{"id":3,"name":"grass_block"}]

class OverviewTests(unittest.TestCase):
    def test_extent_budget(self):
        for h,w in [(16,16),(256,256),(1024,2048),(2000,2000),(16,250000)]:
            s=overview_step((h,w));self.assertLessEqual(h*w//s**2,65536);self.assertLessEqual(max(h,w)//s,32767)
    def test_actual_representative(self):
        v=np.zeros((16,32,16),np.uint16)
        v[1,7,1]=2;v[0,30,0]=1
        q=overview_cells(v,4,-16)
        self.assertEqual(q.tolist(),[[0,-9,0,3]])
        self.assertEqual(len(overview_cells(np.zeros_like(v),4,0)),0)
    def test_whole_extent(self):
        with tempfile.TemporaryDirectory() as tmp:
            v=np.ones((16,4,16),np.uint16);old=v.copy()
            w=OverviewWriter(tmp,P,(320,320))
            self.assertEqual(w.step,2)
            for z in range(20):
                for x in range(20):w.write_native(x,z,v,0)
            w.close();m=metadata(tmp)
            self.assertEqual(m["records"],25600)
            self.assertEqual(m["sample_extent_m"],[320,320])
            self.assertTrue(np.array_equal(v,old))
            with (Path(tmp)/"placements.bin").open("rb") as stream:
                self.assertEqual(COMPACT.unpack(stream.read(8)),(0,3,-1,2))
                stream.seek(-8,2)
                self.assertEqual(COMPACT.unpack(stream.read(8)),(159,3,-160,2))
