import json
import unittest
from io import BytesIO
from unittest.mock import patch

from tools.uk_provider_discovery import discover, public_url


class UKProviderDiscoveryTests(unittest.TestCase):
    def test_preserves_public_file_identity_without_secrets(self):
        url = ('https://environment.data.gov.uk/api/file/download?fileDataSetId=123'
               '&fileName=tiles.zip&key=secret')
        self.assertEqual(public_url(url),
                         'https://environment.data.gov.uk/api/file/download?fileDataSetId=123&fileName=tiles.zip')
        self.assertIsNone(public_url('https://user:secret@example.com/data'))

    def test_catalogue_candidates_are_not_reported_as_verified(self):
        payload = {'success': True, 'result': {'count': 1, 'results': [{
            'id': '123', 'title': 'Dataset', 'license_id': None,
            'resources': [{'url': 'https://example.com/data?token=secret', 'format': 'ZIP'}],
        }]}}
        with patch('tools.uk_provider_discovery.urlopen',
                   return_value=BytesIO(json.dumps(payload).encode())):
            result = discover('dataset')
        self.assertEqual(result['candidates'][0]['licence_id'], None)
        self.assertEqual(result['candidates'][0]['resources'][0]['url'], 'https://example.com/data')

    def test_invalid_catalogue_response_fails(self):
        with patch('tools.uk_provider_discovery.urlopen',
                   return_value=BytesIO(b'{"success": false}')):
            with self.assertRaisesRegex(ValueError, 'Invalid catalogue response'):
                discover('dataset')
