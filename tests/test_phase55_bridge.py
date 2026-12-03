import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,Mock
import requests
from voxel_mapper.studio.backend_http import guard
from voxel_mapper.studio.acquisition import Acquisition,BudgetExceeded
from voxel_mapper.studio.phase55 import validate,FLAGS,SOURCE_COMMIT

class Phase55BridgeTests(unittest.TestCase):
    def test_transport_moves_upstream_keys_to_headers_and_counts_real_sends(self):
        with tempfile.TemporaryDirectory() as tmp:
            acquisition=Acquisition(tmp,{'generation':1});sent=[]
            def send(adapter,request,**kwargs):
                sent.append(request);response=requests.Response();response.status_code=200;response._content=b'{}';response.request=request;return response
            with patch.object(requests.adapters.HTTPAdapter,'send',send),guard(acquisition,'job','secret-test-value'):
                requests.get('https://api.os.uk/features/v1/wfs',params={'key':'secret-test-value','service':'WFS'})
                with self.assertRaises(BudgetExceeded):requests.get('https://api.os.uk/features/v1/wfs',params={'key':'secret-test-value'})
            self.assertEqual(len(sent),1);self.assertNotIn('secret-test-value',sent[0].url);self.assertEqual(sent[0].headers['key'],'secret-test-value')
            self.assertEqual(acquisition.usage('job'),{'os-features-ngd':1})
    def test_keys_cannot_be_forwarded_to_another_host(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(requests.adapters.HTTPAdapter,'send') as send,guard(Acquisition(tmp),'job','secret'):
            with self.assertRaisesRegex(ValueError,'unexpected service'):requests.get('https://example.org/',params={'key':'secret'})
            send.assert_not_called()
    def test_full_backend_never_accepts_unsupported_java_as_legacy(self):
        with self.assertRaisesRegex(ValueError,'no lower-quality backend'):validate({'bbox':[-1.81,53.348,-1.809,53.349],'edition':'java','export_format':'java-zip'})
    def test_preserved_source_files_match_the_pinned_backend(self):
        import hashlib
        root=Path(__file__).resolve().parents[1];manifest=json.loads((root/'packaging/phase55-source.json').read_text())
        self.assertEqual(manifest['commit'],SOURCE_COMMIT)
        for name,digest in manifest['files'].items():
            expected=manifest.get('portable_test_patches',{}).get(name,{}).get('sha256',digest)
            self.assertEqual(hashlib.sha256((root/name).read_bytes()).hexdigest(),expected,name)
        self.assertTrue(all(FLAGS.values()))
