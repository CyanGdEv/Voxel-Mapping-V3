import tempfile
import unittest
from pathlib import Path
from voxel_mapper.studio.large_world import partition
from voxel_mapper.studio.regional_stress import verify_case,size_bytes

class StressTests(unittest.TestCase):
    def test_100km_plan_and_verification_contract(self):
        p=partition([400000,340000,410000,350000])
        self.assertEqual((p["region_count"],p["chunks"]),(100,390625))
        good={"chunks":390625,"regions":100,"full_volume_voxels_checked":38_400_000_000,
              "archive_roundtrip_passed":True,"native_record_sha256":"a"*64,"blocks":1,"native_records":2}
        self.assertIs(verify_case(good,p),good)
        for change in ({"chunks":390624},{"full_volume_voxels_checked":38_399_999_999},
                       {"archive_roundtrip_passed":False},{"native_record_sha256":"invalid"},{"blocks":0}):
            with self.assertRaises(ValueError):verify_case({**good,**change},p)
        with self.assertRaisesRegex(ValueError,"output differs"):
            verify_case({**good,"native_record_sha256":"b"*64},p,good)
    def test_storage_counts_retained_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"folder").mkdir();(root/"folder/data").write_bytes(b"1234");(root/"other").write_bytes(b"56")
            self.assertEqual(size_bytes(root),6)
