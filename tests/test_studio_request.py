import unittest
from studio.server import validate_request

class TestStudioRequest(unittest.TestCase):
    def setUp(self):
        self.request = dict(park="alton-towers", edition="bedrock",
                            custom_bounds=False, default_layers=True, public_only=True)
    def test_supported_public_preset(self):
        self.assertEqual(validate_request(self.request), "alton-towers")
    def test_unsupported_choices_fail_closed(self):
        for key, value in (("park","arbitrary"), ("edition","java"),
                           ("custom_bounds",True), ("default_layers",False),
                           ("public_only",False)):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    validate_request({**self.request, key:value})
    def test_invalid_payload(self):
        for body in (None, [], {}, "text"):
            with self.assertRaises(ValueError):
                validate_request(body)

if __name__ == "__main__":
    unittest.main()
