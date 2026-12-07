import json,tempfile,unittest,importlib.util,os
from pathlib import Path
from unittest.mock import patch
from voxel_mapper.premium_os_cache import PremiumOSCache,authorised_environment,MASTER_FILES

@unittest.skipUnless(importlib.util.find_spec("cryptography"),"optional encryption runtime")
class PremiumCacheTests(unittest.TestCase):
    def test_repeat_park_refresh_corruption_and_separate_bounds(self):
        bounds=[0,0,16,16];calls=[]
        with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{"OS_DATA_HUB_API_KEY":"synthetic-test-key","GITHUB_ACTIONS":"false"}):
            root=Path(t);cache=root/"cache";pw="synthetic-cache-password-123"
            def run(n,*,refresh=False,extent=bounds):
                source=root/str(n);source.mkdir();dest=source/"os"
                def fetch():
                    calls.append(n);dest.mkdir()
                    layers=[]
                    for name in sorted(MASTER_FILES-{"acquisition-report.json"}):
                        kind=name[:-8];layers.append({"type":kind,"complete":True,"features":1})
                        (dest/name).write_text(json.dumps({"type":"FeatureCollection","crs":{"properties":{"name":"EPSG:27700"}},"features":[{"properties":{"TOID":"sample"}}]}))
                    (dest/"acquisition-report.json").write_text(json.dumps({"bbox_bng":extent,"layers":layers,"requests_made":12}))
                    (dest/"raw-page.json").write_text("never cache")
                c=PremiumOSCache(cache,"test",extent,pw,refresh=refresh)
                result=c.acquire(dest,"os",fetch)
                if result["status"]=="hit":self.assertFalse((dest/"raw-page.json").exists())
                return c,result
            c,r=run(1);self.assertTrue(r["saved"]);self.assertEqual(r["requests"],12)
            _,r=run(2);self.assertEqual(r["requests"],0);self.assertEqual(r["status"],"hit");self.assertEqual(calls,[1])
            _,r=run(3,refresh=True);self.assertEqual(r["status"],"miss")
            c.path("os").write_bytes(b"broken")
            _,r=run(4);self.assertEqual(r["status"],"miss")
            _,r=run(5,extent=[0,0,32,32]);self.assertEqual(r["status"],"miss")
            self.assertEqual(calls,[1,3,4,5])
    def test_hosted_and_public_runner_denied(self):
        self.assertFalse(authorised_environment({"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted"}))
        with tempfile.TemporaryDirectory() as t:
            event=Path(t)/"event.json";event.write_text('{"repository":{"private":false}}')
            env={"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"self-hosted","GITHUB_EVENT_PATH":str(event)}
            self.assertFalse(authorised_environment(env))
            event.write_text('{"repository":{"private":true}}');self.assertTrue(authorised_environment(env))
