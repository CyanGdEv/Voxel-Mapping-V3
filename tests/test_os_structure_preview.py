import unittest
from tools.export_os_structure_preview import role
class OSStructureTests(unittest.TestCase):
    def test_generic_boundary_is_not_wall(self):
        self.assertIsNone(role({'DescriptiveGroup':'General Feature','PhysicalPresence':'Edge / Limit'},'line'))
        self.assertEqual(role({'PhysicalPresence':'Obstructing'},'line'),'obstructing_boundary')
    def test_bridge_and_archway_not_ground_buildings(self):
        self.assertIsNone(role({'DescriptiveGroup':'Building','DescriptiveTerm':'Archway'},'area'))
        self.assertIsNone(role({'DescriptiveGroup':'Path','DescriptiveTerm':'Footbridge'},'area'))
    def test_explicit_steps_and_building(self):
        self.assertEqual(role({'DescriptiveGroup':'Path','DescriptiveTerm':'Step'},'area'),'steps')
        self.assertEqual(role({'DescriptiveGroup':'Building'},'area'),'building_outline')
