import unittest
from unittest.mock import patch
from studio.custom_area import resolve_plan, choose_spawn
from studio.server import start_job

class TestCustomArea(unittest.TestCase):
    def test_plan_matches(self):
        p={"status":"planned","bounds_bng":[0,0,32,32],"chunks":4}
        with patch("studio.custom_area.plan",return_value=p):
            self.assertEqual(resolve_plan([0,0,1,1],[0,0,32,32]),p)
            for grid in ([0,0,16,32],[0.0,0,32,32],None):
                with self.assertRaises(ValueError):
                    resolve_plan([0,0,1,1],grid)
    def test_rejected_plan(self):
        with patch("studio.custom_area.plan",return_value={"status":"rejected","reason":"too large"}):
            with self.assertRaises(ValueError):
                resolve_plan([],[])
    def test_no_unacknowledged_custom_jobs(self):
        with self.assertRaises(ValueError):
            start_job(dict(custom_bounds=True,edition="bedrock",default_layers=True,public_only=True))
    def test_spawn_on_small_grid(self):
        import numpy as np
        ground=np.full((16,16),70,dtype=np.int16)
        clear=np.zeros_like(ground,dtype=bool)
        sentinel=np.full_like(ground,-32768)
        self.assertEqual(choose_spawn(ground,clear,clear,clear,sentinel,sentinel,sentinel),[7,73,7])
        paths=clear.copy();paths[2,3]=True
        self.assertEqual(choose_spawn(ground,paths,clear,clear,sentinel,sentinel,sentinel),[3,73,2])
        with self.assertRaises(ValueError):
            choose_spawn(ground,clear,~clear,clear,sentinel,sentinel,sentinel)

    def test_worker_reports_only_actual_stage(self):
        import tempfile
        from pathlib import Path
        from studio.custom_area import run
        with tempfile.TemporaryDirectory() as tmp:
            with patch('studio.custom_area.plan',return_value={'status':'rejected','reason':'no grid'}):
                with self.assertRaises(ValueError):
                    run(Path(tmp)/'world',[],[])
            self.assertFalse((Path(tmp)/'world').exists())
