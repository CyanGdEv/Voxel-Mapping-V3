import importlib.util,unittest
from tools.os_export_crypto import encrypt,decrypt
@unittest.skipUnless(importlib.util.find_spec("cryptography"),"optional encryption runtime")
class OSExportCryptoTests(unittest.TestCase):
    def test_roundtrip_wrong_password_tamper_and_randomness(self):
        pw="synthetic-test-passphrase-001"
        data=b"synthetic world bundle, not premium data"
        a=encrypt(data,pw);b=encrypt(data,pw)
        self.assertNotEqual(a,b);self.assertNotIn(data,a)
        self.assertEqual(decrypt(a,pw),data)
        with self.assertRaises(ValueError):decrypt(a,"different-test-passphrase-002")
        with self.assertRaises(ValueError):decrypt(a[:-1]+bytes([a[-1]^1]),pw)
        with self.assertRaises(ValueError):encrypt(data,"short")
