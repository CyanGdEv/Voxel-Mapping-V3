import unittest
from tools.trial_os_class_textures import class_default
class OSClassTextureTests(unittest.TestCase):
    def test_only_explicit_display_defaults(self):
        self.assertEqual(class_default({'Make':'Manmade','DescriptiveGroup':'Path'}),4)
        self.assertEqual(class_default({'Make':'Manmade','DescriptiveGroup':'Road Or Track'}),3)
        self.assertIsNone(class_default({'Make':'Natural','DescriptiveGroup':'Road Or Track','DescriptiveTerm':'Track'}))
    def test_steps_bridges_not_retextured(self):
        for term in ['Step','Footbridge','Bridge']:
            self.assertIsNone(class_default({'Make':'Manmade','DescriptiveGroup':'Path,Structure','DescriptiveTerm':term}))
