import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
from studio import costs,budget

class TestPremium(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p=patch.object(budget,"DATABASE",Path(self.tmp.name)/"usage.sqlite3")
        p.start();self.addCleanup(p.stop)
        p=patch.object(costs,"enabled",return_value=True)
        p.start();self.addCleanup(p.stop)
        with budget.db() as c:
            costs.sync(c,{"month":costs.month(),"confirmed":True,"pence":0})
    def test_quote_bound(self):
        with budget.db() as c:
            q=costs.premium_quote(c,30)
            self.assertEqual(q["maximum_reserve_pence"],15675)
            self.assertEqual(q["approved_limit_pence"],570)
    def test_ngd_page_rules(self):
        u="https://api.os.uk/features/ngd/ofa/v1/collections/trn-ntwk-pathlink-1/items?"
        self.assertEqual(costs.classify(u+"limit=100"),19)
        for suffix in ("limit=101","limit=1&limit=100","limit=1&LIMIT=100"):
            with self.assertRaises(ValueError):costs.classify(u+suffix)
    def test_guard_reserves_before_transport(self):
        import requests
        budget.begin_generation("job",38)
        original=Mock(return_value="sent")
        with patch.object(requests.adapters.HTTPAdapter,"send",original):
            budget.install_worker_guard("job",premium=True)
            adapter=requests.adapters.HTTPAdapter()
            u="https://api.os.uk/features/v1/wfs?request=GetFeature&count=100"
            req=requests.Request("GET",u).prepare()
            self.assertEqual(adapter.send(req),"sent")
            self.assertEqual(adapter.send(req),"sent")
            with self.assertRaises(budget.BudgetExceeded):adapter.send(req)
            self.assertEqual(original.call_count,2)
        with budget.db() as c:self.assertEqual(costs.job_state(c,"job")["reserved_pence"],38)
    def test_unknown_operation_blocks_before_send(self):
        import requests
        budget.begin_generation("job",100)
        original=Mock()
        with patch.object(requests.adapters.HTTPAdapter,"send",original):
            budget.install_worker_guard("job",premium=True)
            adapter=requests.adapters.HTTPAdapter()
            req=requests.Request("GET","https://api.os.uk/places/v1").prepare()
            with self.assertRaises(budget.BudgetExceeded):adapter.send(req)
            original.assert_not_called()
        self.assertTrue(budget.job_usage("job")["blocked"])
    def test_explicit_local_gate(self):
        with patch.object(costs,"enabled",return_value=False):
            with self.assertRaises(ValueError):budget.begin_generation("disabled",19)
    def test_approval_cannot_exceed_settings(self):
        with self.assertRaises(ValueError):budget.begin_generation("over",2501)

    def test_premium_start_requires_acknowledgement(self):
        from studio.server import start_job
        body={"premium":True,"park":"alton-towers","edition":"bedrock","default_layers":True,
              "public_only":False,"custom_bounds":False,"approved_pence":19}
        with self.assertRaisesRegex(ValueError,"Confirm private licence"):
            start_job(body)
