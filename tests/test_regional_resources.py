import unittest
from voxel_mapper.studio.large_world import partition
from voxel_mapper.studio.regional_resources import requirements,evaluate,GIB

class ResourcePolicyTests(unittest.TestCase):
    def setUp(self):
        self.plan=partition([400000,340000,405008,345008])
    def test_shared_disk_not_double_counted_as_two_independent_volumes(self):
        r=requirements(self.plan)
        required=r["staging_required_bytes"]+r["output_required_bytes"]
        self.assertTrue(evaluate(self.plan,memory=16*GIB,staging_free=required,output_free=required,shared_volume=True)["ready"])
        self.assertFalse(evaluate(self.plan,memory=16*GIB,staging_free=required-1,output_free=required-1,shared_volume=True)["ready"])
        self.assertTrue(evaluate(self.plan,memory=16*GIB,staging_free=r["staging_required_bytes"],output_free=r["output_required_bytes"],shared_volume=False)["ready"])
        self.assertFalse(evaluate(self.plan,memory=16*GIB,staging_free=r["staging_required_bytes"],output_free=0,shared_volume=False)["ready"])
    def test_ram_and_unvalidated_envelope(self):
        for memory in (None,1*GIB):
            self.assertFalse(evaluate(self.plan,memory=memory,staging_free=100*GIB,output_free=100*GIB,shared_volume=True)["ready"])
        bigger=partition([400000,340000,410000,350000])
        self.assertFalse(evaluate(bigger,memory=64*GIB,staging_free=100*GIB,output_free=100*GIB,shared_volume=True)["ready"])
        self.assertFalse(evaluate(self.plan,live=True,memory=64*GIB,staging_free=100*GIB,output_free=100*GIB,shared_volume=True)["ready"])
    def test_live_accounts_for_context_overlap(self):
        p=partition([400000,340000,402000,342000])
        a=requirements(p);b=requirements(p,live=True)
        self.assertGreater(b["source_estimated_bytes"],4_000_000*128)
        self.assertGreater(b["staging_required_bytes"],a["staging_required_bytes"])
        self.assertGreaterEqual(b["available_ram_required_bytes"],5*GIB)
