import unittest
from tools.repair_step_preview import step_shape
class StepRepairTests(unittest.TestCase):
    def test_single_rise_uses_uphill_stair(self):
        self.assertEqual(step_shape([2]),('stone_stairs',2))
    def test_two_direction_low_landing_uses_slab(self):
        self.assertEqual(step_shape([0,1]),('normal_stone_slab',None))
