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

    def test_automatic_area_context_retains_existing_park_evidence(self):
        from voxel_mapper.studio.phase55 import context_profile
        profiles={'alton-towers':{'bounds_bng':[406912,342896,408992,344016]},'chessington':{'bounds_bng':[516480,161664,518144,163200]}}
        self.assertEqual(context_profile([407200,343200,407232,343232],profiles),'alton-towers')
        self.assertEqual(context_profile([530000,180000,530032,180032],profiles),'studio-area')
        self.assertEqual(context_profile([407200,343200,407232,343232],profiles,'studio-area'),'studio-area')

    def test_only_validated_world_is_copied_to_selected_export_location(self):
        from voxel_mapper.studio.phase55 import publish_world
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);private=root/'private';private.mkdir();dest=root/'exports';dest.mkdir()
            (private/'premium-source.json').write_text('private geometry')
            archive=private/'world.mcworld';archive.write_bytes(b'validated fixture bytes')
            receipt={'archive_roundtrip_passed':True,'output_sha256':hashlib.sha256(archive.read_bytes()).hexdigest()}
            output=publish_world(archive,dest/'world.mcworld',receipt)
            self.assertEqual(list(dest.iterdir()),[output]);self.assertEqual(output.read_bytes(),archive.read_bytes())
            with self.assertRaisesRegex(ValueError,'receipt'):publish_world(archive,dest/'invalid.mcworld',{})
            self.assertFalse((dest/'invalid.mcworld').exists())

    def test_budget_stop_survives_upstream_optional_source_error_handling(self):
        with tempfile.TemporaryDirectory() as tmp:
            acquisition=Acquisition(tmp,{'generation':0})
            with patch.object(requests.adapters.HTTPAdapter,'send') as send,guard(acquisition,'job','secret') as state:
                try:requests.get('https://example.org/public-source')
                except ValueError:pass # Existing optional-source handlers can catch this.
                with self.assertRaises(BudgetExceeded):state.check()
                send.assert_not_called()
