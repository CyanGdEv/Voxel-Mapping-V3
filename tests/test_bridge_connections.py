import unittest
from tools.connect_bridge_preview import connected
class BridgeConnections(unittest.TestCase):
    def test_diagonal_only_is_not_walkable(self):
        self.assertFalse(connected({(0,0),(1,1)},(0,0),(1,1)))
    def test_both_anchors_must_be_reachable(self):
        cells={(0,0),(1,0),(2,0)}
        self.assertTrue(connected(cells,(0,0),(2,0)))
        self.assertFalse(connected(cells,(0,0),(3,0)))
