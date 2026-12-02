"""Windows regression: transaction exit must release the actual SQLite handle."""
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from voxel_mapper.studio.acquisition import Acquisition, BudgetExceeded

class AcquisitionHandleTests(unittest.TestCase):
    def test_handles_close_after_success_and_budget_failure(self):
        connections=[]
        real_connect=sqlite3.connect
        def tracked(*args,**kwargs):
            connection=real_connect(*args,**kwargs)
            connections.append(connection)
            return connection
        with tempfile.TemporaryDirectory() as root:
            with patch('voxel_mapper.studio.acquisition.sqlite3.connect',side_effect=tracked):
                acquisition=Acquisition(root,{'generation':1})
                acquisition.reserve('osm','job')
                self.assertEqual(acquisition.usage(),{'osm':1})
                with self.assertRaises(BudgetExceeded):acquisition.reserve('osm','job')
            for connection in connections:
                with self.assertRaises(sqlite3.ProgrammingError):connection.execute('SELECT 1')
