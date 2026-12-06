import tempfile
import unittest
from unittest.mock import patch
from voxel_mapper.studio.large_world import partition
from voxel_mapper.studio.regional_approval import approve
from voxel_mapper.studio.regional_budget import month,PROVIDER
from voxel_mapper.studio.acquisition import Acquisition

class ApprovalTests(unittest.TestCase):
    def test_conservative_preflight(self):
        with tempfile.TemporaryDirectory() as tmp,patch("voxel_mapper.studio.regional_approval.live_enabled",return_value=True):
            settings={"generation":100,"daily":100,"monthly":100}
            plan=partition([400000,340000,402000,342000])
            Acquisition(tmp,settings).reserve(PROVIDER,"prior")
            args={"baseline_pence":90000,"ceiling_pence":20,"job_cap_pence":1000,
                  "buffer_pence":5000,"account_month":month(),"authorised":True}
            result=approve(tmp,plan,settings,**args)
            self.assertEqual(result["safe_remaining_before_job_pence"],4980)
            self.assertEqual(result["paid_attempts_upper_bound"],50)
            self.assertEqual(result["local_attempts_remaining_upper_bound"],99)
            for changes in ({"job_cap_pence":5000},{"ceiling_pence":0},{"authorised":False},{"account_month":"1900-01"},{"baseline_pence":True}):
                with self.assertRaises(ValueError):approve(tmp,plan,settings,**{**args,**changes})
            with self.assertRaisesRegex(ValueError,"4 km"):
                approve(tmp,partition([400000,340000,405008,345008]),settings,**args)
    def test_disabled_by_default(self):
        with tempfile.TemporaryDirectory() as tmp,patch("voxel_mapper.studio.regional_approval.live_enabled",return_value=False):
            with self.assertRaisesRegex(ValueError,"opt-in"):
                approve(tmp,partition([400000,340000,402000,342000]),{},baseline_pence=0,
                        ceiling_pence=20,job_cap_pence=100,buffer_pence=50,account_month=month(),authorised=True)
