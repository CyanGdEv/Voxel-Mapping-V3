import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from studio import budget, credentials

class TestBudget(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p=patch.object(budget,"DATABASE",Path(self.tmp.name)/"usage.sqlite3")
        p.start();self.addCleanup(p.stop)
    def test_cap(self):
        budget.save_limits(dict(generation=2,daily=3,monthly=4))
        budget.begin_generation("a")
        for i in range(2):budget.reserve("OS Data Hub","a")
        with self.assertRaises(budget.BudgetExceeded):budget.reserve("OS Data Hub","a")
        self.assertEqual(budget.job_usage("a"),dict(cap=2,used=2,blocked=True))
        budget.reserve("OS Data Hub")
        with self.assertRaises(budget.BudgetExceeded):budget.reserve("Other HTTP")
        self.assertEqual(budget.snapshot()["today"],3)
    def test_concurrent(self):
        budget.save_limits(dict(generation=3,daily=3,monthly=3))
        budget.begin_generation("a")
        def attempt(i):
            try:budget.reserve("Other HTTP","a");return True
            except budget.BudgetExceeded:return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(attempt,range(12))),3)
        self.assertEqual(budget.snapshot()["today"],3)
    def test_limits(self):
        for d in ({"generation":True,"daily":2,"monthly":3},{"generation":3,"daily":2,"monthly":3},{}):
            with self.assertRaises(ValueError):budget.save_limits(d)
    def test_key_storage(self):
        from unittest.mock import Mock
        v=Mock()
        with patch.object(credentials,"vault",return_value=v):
            self.assertEqual(credentials.store("test-key-not-real"),{"stored":True})
            v.set_password.assert_called_once_with(credentials.SERVICE,credentials.ACCOUNT,"test-key-not-real")
            with self.assertRaises(ValueError):credentials.store("bad key")
    def test_provider_no_secret(self):
        self.assertEqual(budget.provider_for("https://api.os.uk/features/v1/wfs?key=secret"),"OS Data Hub")

    def test_transport_guard_blocks_before_send(self):
        import requests
        from unittest.mock import Mock
        budget.save_limits(dict(generation=1,daily=2,monthly=3))
        budget.begin_generation("worker")
        original=Mock(return_value="sent")
        with patch.object(requests.adapters.HTTPAdapter,"send",original):
            budget.install_worker_guard("worker")
            adapter=requests.adapters.HTTPAdapter()
            req=requests.Request("GET","https://api.openstreetmap.org/api/0.6/map").prepare()
            self.assertEqual(adapter.send(req),"sent")
            with self.assertRaises(budget.BudgetExceeded):adapter.send(req)
            self.assertEqual(original.call_count,1)
        self.assertEqual(budget.job_usage("worker")["used"],1)
    def test_active_cap_cannot_be_raised(self):
        budget.save_limits(dict(generation=1,daily=5,monthly=5))
        budget.begin_generation("worker")
        budget.save_limits(dict(generation=5,daily=5,monthly=5))
        budget.reserve("Other HTTP","worker")
        with self.assertRaises(budget.BudgetExceeded):budget.reserve("Other HTTP","worker")
    def test_credential_test_denial_is_metered(self):
        from unittest.mock import MagicMock
        response=MagicMock()
        response.__enter__.return_value.status_code=403
        session=MagicMock()
        session.__enter__.return_value.get.return_value=response
        with patch.object(credentials,"get_key",return_value="mock-secret"),patch("requests.Session",return_value=session):
            result=credentials.test_connection()
        self.assertEqual(result["status"],"denied")
        self.assertNotIn("mock-secret",str(result))
        self.assertEqual(budget.snapshot()["today"],1)
