import unittest
import tempfile
import json
from pathlib import Path
import numpy as np
from voxel_mapper.studio.parity import compare,IDENTITY
from voxel_mapper.public_evidence import sha

class ParityTests(unittest.TestCase):
    def test_exact_and_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"a",Path(tmp)/"b";a.mkdir();b.mkdir()
            def write(p,changed):
                v=np.ones((16,16,16),np.uint16)
                if changed:v[0,0,0]=2
                np.savez(p/"park.npz",volume=v)
                m={k:0 for k in IDENTITY}
                m.update(shape=[16,16],ground_base_y=0,native_palette=["air","stone","grass"],payload_sha256=sha(p/"park.npz"))
                (p/"park.json").write_text(json.dumps(m))
            def compose(a,*args):return a["volume"],0
            write(a,False);write(b,False)
            self.assertTrue(compare(a,b,compose)["passed"])
            write(b,True);r=compare(a,b,compose)
            self.assertFalse(r["passed"]);self.assertEqual(r["different_voxels"],1)
            self.assertEqual(r["arrays"]["volume"]["different_cells"],1)
    def test_exact_stream(self):
        try:
            from voxel_mapper.studio.phase55_native import compare_records
        except ImportError as exc:self.skipTest(str(exc))
        rows=[(b"a",b"1"),(b"b",b"2")]
        self.assertEqual(compare_records(iter(rows),iter(rows)),2)
        for other in (rows[:1],rows+[(b"c",b"3")],[(b"a",b"0"),rows[1]]):
            with self.assertRaises(ValueError):compare_records(iter(rows),iter(other))
