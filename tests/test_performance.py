import tempfile,unittest
from pathlib import Path
import numpy as np
from voxel_mapper.performance import ordered_bounded,index_palette,ExpectedVolumes
from voxel_mapper.incremental_chunks import digest
class PerformanceTests(unittest.TestCase):
    def test_index_palette_exact_legacy(self):
        rng=np.random.default_rng(7310)
        for a in (np.zeros((16,16,16),np.uint16),rng.integers(0,93,(16,16,16),dtype=np.uint16),rng.integers(0,93,(16,32,16),dtype=np.uint16)[:,::2,:]):
            u,i=np.unique(a,return_inverse=True);v,j=index_palette(a,93)
            np.testing.assert_array_equal(u,v);np.testing.assert_array_equal(i.reshape(a.shape),j)
        with self.assertRaises(ValueError):index_palette(np.array([94],np.uint16),93)
    def test_bounded_parallel_order(self):
        self.assertEqual(list(ordered_bounded(lambda i:i*i,range(99),4)),[i*i for i in range(99)])
        self.assertEqual(list(ordered_bounded(lambda i:i*i,range(99),1)),[i*i for i in range(99)])
    def test_expected_spool_exact_and_tamper(self):
        v=np.arange(16*32*16,dtype=np.uint16).reshape(16,32,16);w=v.copy();w[2,3,4]=0
        with tempfile.TemporaryDirectory() as d:
            with ExpectedVolumes(Path(d)) as spool:
                spool.put(v,-32);spool.put(w,16);spool.rewind()
                a,s=spool.read(digest(v,-32));np.testing.assert_array_equal(a,v);self.assertEqual(s,-32)
                with self.assertRaisesRegex(ValueError,"hash mismatch"):spool.read(digest(v,16))
            with ExpectedVolumes(Path(d),max_bytes=8) as spool:
                with self.assertRaises(ValueError):spool.put(v,0)
