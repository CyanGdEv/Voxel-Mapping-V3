import json,tempfile,unittest
from pathlib import Path
from voxel_mapper.studio.settings import load
class SettingsMigrationTests(unittest.TestCase):
    def test_explicit_limits_are_not_raised_by_backend_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'settings.json').write_text(json.dumps({'generation':3,'daily':5,'monthly':7}))
            values=load(root);self.assertEqual([values[k] for k in ('generation','daily','monthly')],[3,5,7])
    def test_existing_implicit_limits_are_preserved(self):
        from voxel_mapper.studio.acquisition import DEFAULTS
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'cache').mkdir();(root/'cache/usage.sqlite').touch()
            self.assertEqual(load(root),DEFAULTS)
    def test_new_install_budget_supports_the_mandatory_multi_provider_intake(self):
        with tempfile.TemporaryDirectory() as tmp:
            values=load(tmp);self.assertGreaterEqual(values['generation'],50)
            self.assertLessEqual(values['generation'],values['daily']);self.assertLessEqual(values['daily'],values['monthly'])

    def test_first_launch_limits_survive_requests_and_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);first=load(root);(root/'cache').mkdir();(root/'cache/usage.sqlite').touch()
            self.assertEqual(load(root),first)
