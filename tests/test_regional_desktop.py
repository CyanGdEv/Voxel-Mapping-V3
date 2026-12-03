import unittest
from voxel_mapper.studio.large_world import partition
from voxel_mapper.studio.regional_desktop import validate_plan

class RegionalDesktopTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        # Resource policy is separately tested with deterministic injected values.
        preflight=patch("voxel_mapper.studio.regional_desktop.require_resources",return_value={"ready":True})
        preflight.start();self.addCleanup(preflight.stop)
    def test_initial_validated_envelope(self):
        self.assertEqual(validate_plan(partition([400000,340000,402000,342000]))["chunks"],15625)
        self.assertEqual(validate_plan(partition([400000,340000,405008,345008]))["chunks"],97969)
        with self.assertRaisesRegex(ValueError,"25.08"):
            validate_plan(partition([400000,340000,406000,346000]))
        with self.assertRaisesRegex(ValueError,"overlap"):
            validate_plan(partition([400000,340000,400064,340064],32,0))

    def test_live_worker_orchestration_and_budget_stop_without_network(self):
        import json
        import queue
        import tempfile
        import threading
        from pathlib import Path
        from unittest.mock import patch
        from voxel_mapper.studio.regional_desktop import worker
        from voxel_mapper.studio.regional_budget import month
        from voxel_mapper.studio.acquisition import BudgetExceeded
        from voxel_mapper.public_evidence import sha
        plan=partition([400000,340000,402000,342000])
        approval={"baseline_pence":0,"ceiling_pence":20,"job_cap_pence":1000,
                  "buffer_pence":5000,"account_month":month(),"authorised":True}
        budget={"job_attempts":10,"job_reserved_pence":200,"job_cap_pence":1000,"safe_remaining_pence":94800}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);events=queue.Queue()
            def acquire(plan_path,app_root,packs,**kwargs):
                self.assertEqual(json.loads(Path(plan_path).read_text()),plan)
                self.assertTrue(kwargs["authorised"])
                self.assertEqual(kwargs["job_cap_pence"],1000)
                kwargs["checkpoint"]()
                kwargs["progress"]({"prepared":1,"cache_hits":0,"total":4,"budget":budget})
                Path(packs).mkdir()
                return {"budget":budget,"regions":4}
            def assembly(plan_path,packs,staging,artifact,**kwargs):
                self.assertTrue(Path(packs).is_dir())
                kwargs["checkpoint"]()
                import numpy as np
                from tools.generate_surveyed_park import ID
                v=np.full((16,1,16),ID["stone"],np.uint16)
                kwargs["on_verified_chunk"](0,0,v,0)
                kwargs["progress"]({"index":4,"total":4,"stage":"region_verified"})
                Path(artifact).write_bytes(b"mocked archive bytes")
                return {"archive_roundtrip_passed":True,"output_sha256":sha(artifact),"chunks":15625,"blocks":100}
            with patch("voxel_mapper.studio.regional_approval.live_enabled",return_value=True),patch("voxel_mapper.studio.regional_live.live_prepare",side_effect=acquire),patch("voxel_mapper.studio.regional_desktop.assemble",side_effect=assembly):
                worker(root,root/"success",plan,None,"Synthetic orchestration",events,threading.Event(),threading.Event(),approval)
            self.assertEqual(json.loads((root/"success/job.json").read_text())["status"],"completed")
            self.assertTrue((root/"success/regional.mcworld").is_file())
            self.assertIn("regional_budget",[e["type"] for e in list(events.queue)])
            self.assertTrue(json.loads((root/"success/job.json").read_text())["regional_preview_complete"])
            from voxel_mapper.studio.preview_stream import metadata
            self.assertEqual(metadata(root/"success")["records"],4)
            self.assertIn("palette",[e["type"] for e in list(events.queue)])
            with patch("voxel_mapper.studio.regional_approval.live_enabled",return_value=True),patch("voxel_mapper.studio.regional_live.live_prepare",side_effect=BudgetExceeded("test budget stop")),patch("voxel_mapper.studio.regional_desktop.assemble") as never:
                worker(root,root/"failed",plan,None,"Synthetic budget stop",queue.Queue(),threading.Event(),threading.Event(),approval)
                never.assert_not_called()
            self.assertFalse((root/"failed/regional.mcworld").exists())
            self.assertEqual(json.loads((root/"failed/job.json").read_text())["status"],"failed")

    def test_offline_desktop_recovery_preserves_job_and_rebuilds_preview(self):
        import json,queue,tempfile,threading
        from pathlib import Path
        from unittest.mock import patch
        from voxel_mapper.studio.regional_desktop import worker
        from voxel_mapper.studio.regional_recovery import descriptor,job_lease,recoverable
        from voxel_mapper.studio.jobs import Cancelled
        from voxel_mapper.public_evidence import sha
        from voxel_mapper.studio.preview_stream import metadata
        import numpy as np
        from tools.generate_surveyed_park import ID
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);job=root/"worlds"/"123456abcdef";packs=root/"packs";packs.mkdir()
            plan=partition([400000,340000,400064,340032],32,16)
            plan_path=root/"plan.json";plan_path.write_text(json.dumps(plan))
            def partial(plan_path,packs,staging,artifact,**kwargs):
                v=np.full((16,1,16),ID["stone"],np.uint16)
                kwargs["on_verified_chunk"](0,0,v,0)
                kwargs["progress"]({"index":1,"total":2,"stage":"region_verified"})
                raise Cancelled()
            def finish(plan_path,pack_path,staging,artifact,**kwargs):
                self.assertEqual(Path(pack_path).resolve(),packs.resolve())
                self.assertEqual(json.loads(Path(plan_path).read_text()),plan)
                v=np.full((16,1,16),ID["stone"],np.uint16)
                kwargs["on_verified_chunk"](0,0,v,0)
                kwargs["progress"]({"index":1,"total":2,"stage":"resumed"})
                kwargs["on_verified_chunk"](1,0,v,0)
                kwargs["progress"]({"index":2,"total":2,"stage":"region_verified"})
                Path(artifact).write_bytes(b"synthetic mocked archive")
                return {"archive_roundtrip_passed":True,"output_sha256":sha(artifact),"chunks":8,"blocks":512}
            with patch("voxel_mapper.studio.regional_desktop.assemble",side_effect=partial):
                worker(root,job,plan_path,packs,"Original",queue.Queue(),threading.Event(),threading.Event())
            self.assertTrue(recoverable(root,job))
            self.assertEqual(metadata(job)["records"],256)
            private,d,_,old=descriptor(root,job)
            with job_lease(private):
                with self.assertRaisesRegex(ValueError,"owns"):
                    with job_lease(private):pass
            (private/"assembly").mkdir()
            lock=private/"assembly"/"assembly.lock";lock.touch()
            self.assertFalse(recoverable(root,job))
            lock.unlink()
            with patch("voxel_mapper.studio.regional_desktop.assemble",side_effect=finish),patch("voxel_mapper.studio.regional_live.live_prepare") as network:
                worker(root,job,plan_path,packs,"Ignored",queue.Queue(),threading.Event(),threading.Event(),recovery=True)
                network.assert_not_called()
            m=json.loads((job/"job.json").read_text())
            self.assertEqual(m["status"],"completed");self.assertEqual(m["name"],"Original")
            self.assertEqual(m["created"],old["created"]);self.assertEqual(m["recovery_count"],1)
            self.assertEqual(metadata(job)["records"],512)
            self.assertFalse(recoverable(root,job))
