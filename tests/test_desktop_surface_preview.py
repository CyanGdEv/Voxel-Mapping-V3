import base64
import tempfile
import unittest
import zlib
from pathlib import Path
import numpy as np
from voxel_mapper.studio.preview_stream import SurfaceWriter,surface_cells,metadata,read_page,COMPACT,PlacementWriter,RECORD

PALETTE=[{"id":1,"kind":"air","name":"air","priority":0},{"id":2,"kind":"stone","name":"stone","priority":0}]

class SurfacePreviewTests(unittest.TestCase):
    def test_flat_top_no_buried(self):
        v=np.ones((16,64,16),np.uint16)
        q=surface_cells(v)
        self.assertEqual(len(q),256)
        self.assertTrue(np.all(q[:,1]==63))
    def test_surface_cap_and_top(self):
        v=np.zeros((16,384,16),np.uint16);v[::2,:,::2]=1
        q=surface_cells(v)
        self.assertEqual(len(q),2048)
        self.assertTrue(np.all(v[tuple(q.T)]==1))
        self.assertEqual(len({tuple(x) for x in q}),len(q))
        self.assertEqual(np.count_nonzero(q[:,1]==383),64)
    def test_compact_absolute_coordinates_and_compression(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);v=np.ones((16,32,16),np.uint16)
            before=v.copy();w=SurfaceWriter(folder,PALETTE,[160,160])
            w.write_native(0,0,v,0);self.assertEqual(w.count,0)
            w.write_native(2,2,v,0);w.close()
            self.assertTrue(np.array_equal(v,before))
            m=metadata(folder);self.assertEqual(m["records"],256)
            self.assertEqual(m["origin"],[32,0,-33])
            self.assertEqual((folder/"placements.bin").stat().st_size,256*8)
            p=read_page(folder,0,256,True);raw=base64.b64decode(p["data"])
            self.assertEqual(p["compression"],"deflate")
            self.assertEqual(zlib.decompress(raw),(folder/"placements.bin").read_bytes())
            x,y,z,material=COMPACT.unpack_from(zlib.decompress(raw))
            self.assertEqual((x+32,y,z-33,material),(32,31,-33,2))
    def test_legacy_pages_still_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=PlacementWriter(tmp,PALETTE);w.write_native(0,0,np.ones((16,1,16),np.uint16),0);w.close()
            p=read_page(tmp,0,1,True)
            self.assertEqual(RECORD.unpack(base64.b64decode(p["data"])),(0,0,-1,2))
            self.assertNotIn("encoding",p)
