import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from voxel_mapper.studio.regional_budget import RegionalBudget,paid_endpoint,month,PROVIDER
from voxel_mapper.studio.acquisition import BudgetExceeded
from voxel_mapper.studio.regional_live import live_prepare

class RegionalBudgetTests(unittest.TestCase):
    def test_atomic_shared_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            job="regional:"+"a"*64
            b=RegionalBudget(tmp,{"generation":100,"daily":100,"monthly":100},job,baseline_pence=0,
                             ceiling_pence=20,job_cap_pence=100,buffer_pence=5000,account_month=month())
            def reserve(i):
                try:b.reserve(PROVIDER,job);return True
                except BudgetExceeded:return False
            with ThreadPoolExecutor(max_workers=8) as pool:results=list(pool.map(reserve,range(20)))
            self.assertEqual(sum(results),5)
            self.assertEqual(b.summary()["job_reserved_pence"],100)
            self.assertTrue(b.summary()["blocked"])
            with self.assertRaises(BudgetExceeded):b.reserve("ea",job)
    def test_monthly_counts_existing_app_requests(self):
        from voxel_mapper.studio.acquisition import Acquisition
        with tempfile.TemporaryDirectory() as tmp:
            a=Acquisition(tmp);a.reserve(PROVIDER,"prior")
            job="regional:"+"b"*64
            b=RegionalBudget(tmp,{"generation":20,"daily":100,"monthly":100},job,baseline_pence=99940,
                             ceiling_pence=20,job_cap_pence=100,buffer_pence=20,account_month=month())
            b.reserve(PROVIDER,job)
            with self.assertRaises(BudgetExceeded):b.reserve(PROVIDER,job)
            self.assertEqual(b.summary()["safe_remaining_pence"],0)
    def test_allowlist(self):
        base="https://api.os.uk/features"
        for path in ("/v1/wfs?request=GetCapabilities","/v1/wfs?request=GetFeature&count=100","/ngd/ofa/v1/collections","/ngd/ofa/v1/collections/trn-ntwk-pathlink-3/items?limit=100"):
            paid_endpoint(SimpleNamespace(method="GET",url=base+path))
        for path in ("/v1/wfs?request=GetFeature&count=101","/v1/wfs?request=GetFeature&count=1&COUNT=1000","/maps/v1","/ngd/ofa/v1/collections/trn-ntwk-pathlink-3/items"):
            with self.assertRaises(ValueError):paid_endpoint(SimpleNamespace(method="GET",url=base+path))
    def test_live_disabled_without_authorisation(self):
        with self.assertRaisesRegex(ValueError,"explicit opt-in"):
            live_prepare("absent","absent","absent",baseline_pence=0,ceiling_pence=20,job_cap_pence=100,buffer_pence=0,account_month=month())
