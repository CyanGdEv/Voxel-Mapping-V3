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
