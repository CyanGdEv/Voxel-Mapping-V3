import json,tempfile,unittest,struct,importlib.util
from pathlib import Path
import numpy as np
from voxel_mapper.park_source_cache import create,restore,REQUIRED
from voxel_mapper.incremental_chunks import digest,reusable
class CacheTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec('cryptography'),'optional encryption runtime; required in dedicated encrypted workflow')
    def test_encrypted_source_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/"source";source.mkdir()
            for name in REQUIRED:
                path=source/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b"synthetic fixture")
            (source/"do-not-cache.txt").write_text("secret fixture")
            p=root/"cache.enc";pw="synthetic-cache-password-0001"
            create(source,p,pw,"test",[0,0,16,16])
            with self.assertRaises(ValueError):restore(p,root/"wrong",pw,"other",[0,0,16,16])
            r=restore(p,root/"restored",pw,"test",[0,0,16,16])
            self.assertEqual(r["mapping_requests"],0);self.assertFalse((root/"restored/do-not-cache.txt").exists())
            self.assertEqual((root/"restored/ea-dtm.tif").read_bytes(),b"synthetic fixture")
    def test_chunk_content_changes(self):
        v=np.ones((16,16,16),np.uint16);p=struct.pack("<ii",0,0);h=digest(v,0)
        records={p+b"\x2f\x00":b"data",p+b"\x2b":b"h",p+b"\x2c":b"v",p+b"\x36":b"f"}
        self.assertEqual(reusable(records,p,v,0,h,h),records)
        v[0,0,0]=2;self.assertIsNone(reusable(records,p,v,0,h,digest(v,0)))
        self.assertNotEqual(digest(v,0),digest(v,16))
        self.assertIsNone(reusable({},p,v,0,h,h))
