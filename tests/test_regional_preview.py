import tempfile
import unittest
from pathlib import Path
import numpy as np
from voxel_mapper.studio.regional_preview import RegionalOverview,grid
from voxel_mapper.studio.preview_stream import metadata,COMPACT
P=[{"id":1,"name":"air"},{"id":2,"name":"stone"},{"id":3,"name":"grass_block"}]

class RegionalPreviewTests(unittest.TestCase):
    def test_grid_limits(self):
        self.assertEqual(grid((5008,5008)),(32,157,157))
        self.assertEqual(grid((2000,2000)),(8,250,250))
        step,x,z=grid((16,1200000));self.assertLessEqual(x*z,65536)
        self.assertLessEqual(max(x,z),32767)
    def test_actual_clipped_sample_and_uncommitted_region(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=RegionalOverview(tmp,P,(5008,5008))
            v=np.zeros((16,32,16),np.uint16);v[7,15,7]=2
            w.write_native(1,0,v,-16) # not selected centre chunk
            w.write_native(0,0,v,-16)
            w.write_native(312,312,v,-16) # clipped last tile
            self.assertEqual(metadata(tmp)["records"],0)
            w.commit_region()
            self.assertEqual(metadata(tmp)["records"],2)
            self.assertEqual(list(COMPACT.iter_unpack((Path(tmp)/"placements.bin").read_bytes())),[(0,-1,-1,3),(156,-1,-157,3)])
            w.write_native(2,0,v,-16)
            w.close()
            self.assertEqual(metadata(tmp)["records"],2)
    def test_dense_small_grid(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=RegionalOverview(tmp,P,(32,32));v=np.ones((16,1,16),np.uint16)
            for z in range(2):
                for x in range(2):w.write_native(x,z,v,0)
            w.commit_region();w.close()
            self.assertEqual(metadata(tmp)["records"],1024)
