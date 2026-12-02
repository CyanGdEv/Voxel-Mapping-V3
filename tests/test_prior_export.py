import io,json,tempfile,unittest,zipfile,hashlib,importlib.util
from pathlib import Path
from tools.os_export_crypto import encrypt
from tools.prior_export import unpack_prior

@unittest.skipUnless(importlib.util.find_spec("cryptography"),"optional encryption runtime")
class PriorExportTests(unittest.TestCase):
    def test_authenticated_bundle_and_inventory(self):
        pw="synthetic-prior-bundle-password";data=b"synthetic world";park="alton-towers"
        report={"archive_roundtrip_passed":True,"incremental_chunks":{"full_readback_retained":True},"output_sha256":hashlib.sha256(data).hexdigest()}
        def create(path,extra=None):
            b=io.BytesIO()
            with zipfile.ZipFile(b,"w") as z:
                z.writestr(park+"-os.mcworld",data);z.writestr("private-export-report.json",json.dumps(report))
                if extra:z.writestr(extra,b"bad")
            path.write_bytes(encrypt(b.getvalue(),pw))
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);bundle=root/"prior.enc";create(bundle)
            world,receipt=unpack_prior(bundle,root/"out",pw,park)
            self.assertEqual(world.read_bytes(),data);self.assertEqual(json.loads(receipt.read_text()),report)
            with self.assertRaises(ValueError):unpack_prior(bundle,root/"wrong","incorrect-password-0000",park)
            create(bundle,"../escape")
            with self.assertRaises(ValueError):unpack_prior(bundle,root/"bad",pw,park)
            self.assertFalse((root/"escape").exists())
