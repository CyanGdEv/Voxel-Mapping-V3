import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from studio import budget,costs

class TestCosts(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p=patch.object(budget,"DATABASE",Path(self.tmp.name)/"usage.sqlite3")
        p.start();self.addCleanup(p.stop)
    def sync(self,pence):
        with budget.db() as c:costs.sync(c,{"month":costs.month(),"confirmed":True,"pence":pence})
    def test_unknown_and_public(self):
        with budget.db() as c:
            self.assertIsNone(costs.state(c)["remaining_pence"])
            self.assertEqual(costs.estimate(c,{"mode":"public"})["cost_pence"],0)
            self.assertIsNone(costs.estimate(c,{"mode":"premium_wfs","pages":100})["payable_pence"])
    def test_quote(self):
        self.sync(99000)
        with budget.db() as c:
            q=costs.estimate(c,{"mode":"premium_wfs","pages":100})
            self.assertEqual(q["cost_pence"],1900)
            self.assertEqual(q["payable_pence"],900)
            self.assertEqual(q["max_base_pence"],6840)
            self.assertFalse(q["within_money_limits"])
    def test_atomic_caps(self):
        self.sync(0)
        with budget.db() as c:costs.save_settings(c,{"cap":19,"buffer":5000})
        budget.begin_generation("a")
        budget.reserve("OS Data Hub","a",premium_pence=19)
        with self.assertRaises(budget.BudgetExceeded):budget.reserve("OS Data Hub","a",premium_pence=19)
        with budget.db() as c:
            self.assertEqual(costs.job_state(c,"a")["reserved_pence"],19)
            self.assertEqual(costs.state(c)["reserved_pence"],19)
        self.assertEqual(budget.snapshot()["today"],1)
    def test_monthly_buffer(self):
        self.sync(94990)
        budget.begin_generation("a")
        with self.assertRaises(budget.BudgetExceeded):budget.reserve("OS Data Hub","a",premium_pence=19)
        self.assertEqual(budget.snapshot()["today"],0)
    def test_rollover(self):
        self.sync(500)
        with patch.object(costs,"month",return_value="2099-01"):
            with budget.db() as c:self.assertIsNone(costs.state(c)["baseline_pence"])
    def test_classify(self):
        u="https://api.os.uk/features/v1/wfs?"
        self.assertEqual(costs.classify(u+"request=GetFeature&count=100"),19)
        self.assertEqual(costs.classify(u+"request=GetCapabilities"),0)
        for url in (u+"request=GetFeature&count=101","https://api.os.uk/places/v1"):
            with self.assertRaises(ValueError):costs.classify(url)
    def test_no_manual_balance_no_paid_reserve(self):
        budget.begin_generation("a")
        with self.assertRaises(budget.BudgetExceeded):budget.reserve("OS Data Hub","a",premium_pence=19)
        self.assertEqual(budget.snapshot()["today"],0)

    def test_public_worker_denies_os_before_send(self):
        import requests
        from unittest.mock import Mock
        budget.begin_generation("public")
        original=Mock()
        with patch.object(requests.adapters.HTTPAdapter,"send",original):
            budget.install_worker_guard("public")
            adapter=requests.adapters.HTTPAdapter()
            req=requests.Request("GET","https://api.os.uk/features/v1/wfs?request=GetFeature&count=100").prepare()
            with self.assertRaises(budget.BudgetExceeded):adapter.send(req)
            original.assert_not_called()
        self.assertTrue(budget.job_usage("public")["blocked"])
        self.assertEqual(budget.snapshot()["today"],0)
