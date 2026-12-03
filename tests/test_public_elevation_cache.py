import json,tempfile,unittest,importlib.util
from pathlib import Path
import numpy as np
from voxel_mapper.public_elevation_cache import acquire_cached

@unittest.skipUnless(importlib.util.find_spec("rasterio"),"GIS dependency")
class PublicElevationCacheTests(unittest.TestCase):
    def test_hit_corruption_expiry_and_isolation(self):
        import rasterio
        from rasterio.transform import from_bounds
        calls=[];bounds=[0,0,16,16]
        def fetch(b,root,surface):
            calls.append(surface);name="ea-dsm.tif" if surface else "ea-dtm.tif"
            with rasterio.open(root/name,"w",driver="GTiff",width=16,height=16,count=1,dtype="float32",crs="EPSG:27700",transform=from_bounds(*b,16,16)) as f:f.write(np.ones((16,16),np.float32),1)
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);cache=root/"cache"
            def run(n,surface=False):
                src=root/str(n);src.mkdir();return acquire_cached(cache,src,bounds,surface,fetch)
            self.assertEqual(run(1)["status"],"miss")
            self.assertEqual(run(2)["status"],"hit");self.assertEqual(len(calls),1)
            self.assertEqual(run(3,True)["status"],"miss")
            (cache/"ea-dtm.tif").write_bytes(b"broken")
            self.assertEqual(run(4)["status"],"miss")
            receipt=cache/"ea-dtm.tif.json";m=json.loads(receipt.read_text());m["created"]="2000-01-01T00:00:00+00:00";receipt.write_text(json.dumps(m))
            self.assertEqual(run(5)["status"],"miss")
            self.assertEqual(set(p.name for p in cache.iterdir()),{"ea-dtm.tif","ea-dtm.tif.json","ea-dsm.tif","ea-dsm.tif.json"})
            with self.assertRaisesRegex(ValueError,"isolated"):acquire_cached(root,root/"5",bounds,False,fetch)
