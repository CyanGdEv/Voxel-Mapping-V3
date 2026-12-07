"""Optional native orchestration regression tests; no display or network required."""
import json
import os
import queue
import tempfile
import unittest
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
try:
    from PySide6.QtWidgets import QApplication
    from voxel_mapper.studio.desktop import Bridge
    HAS_QT=True
except ImportError:
    HAS_QT=False

class DeadProcess:
    pid=12345
    def is_alive(self):return False

@unittest.skipUnless(HAS_QT,'Install [studio] for Qt bridge checks')
class BridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def test_completed_worker_backlog_does_not_report_interruption(self):
        with tempfile.TemporaryDirectory() as d:
            bridge=Bridge(d)
            bridge.timer.stop()
            bridge.process=DeadProcess()
            bridge.events=queue.Queue()
            bridge.terminal=False
            observed=[]
            bridge.event.connect(lambda raw:observed.append(json.loads(raw)))
            for i in range(40):bridge.events.put({'type':'blocks','seq':i})
            bridge.events.put({'type':'complete'})
            for _ in range(8):bridge.drain()
            self.assertEqual(observed[-1]['type'],'complete')
            self.assertFalse(any(e['type']=='error' for e in observed))
            bridge.close()

    def test_crashed_current_job_appears_interrupted(self):
        with tempfile.TemporaryDirectory() as d:
            bridge=Bridge(d);bridge.timer.stop();bridge.process=DeadProcess()
            bridge.job_dir=bridge.output/'crashed';bridge.job_dir.mkdir()
            (bridge.job_dir/'job.json').write_text(json.dumps({'id':'crashed','status':'running'}))
            self.assertEqual(bridge.history()[0]['status'],'interrupted')
            bridge.close()
