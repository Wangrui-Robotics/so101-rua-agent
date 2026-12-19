"""Recorded run checks and synthetic two-frame unit tests of the actual controller."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
import pair
import review


class PairTests(unittest.TestCase):
    def setUp(self):
        self.doc = review.load(review.EVIDENCE/'demo_summary.json')
        self.base = review.load(review.EVIDENCE/'project_summary.json')

    def validate(self):
        return pair.validate(self.doc, self.base['live'], self.base['history'])

    def test_recorded_pair(self):
        self.assertAlmostEqual(self.validate()[0]['error'], 0.797, places=3)

    def test_outside_approach(self):
        self.doc['pair'][1]['commands'].append('hover')
        self.assertRaises(ValueError, self.validate)

    def test_wrong_frame_order(self):
        self.doc['pair'][1]['order'].reverse()
        self.assertRaises(ValueError, self.validate)

    def test_missing_lift(self):
        self.doc['pair'][0]['commands'].remove('lift')
        self.assertRaises(ValueError, self.validate)

    def test_reused_source(self):
        self.doc['pair'][1]['run'] = self.doc['pair'][0]['run']
        self.assertRaises(ValueError, self.validate)


class GateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e = review.engine()[1]

    def frames(self, scene):
        # Synthetic detector outputs for testing branches, never added to experiment totals.
        return [dict(objects={c:dict(valid=True, center_px=[160+110*i,280],
                        center_mm=[*self.e.LAYOUTS[scene-1][c],15])
                        for i,c in enumerate(self.e.ORDERS[scene])}) for _ in range(2)]

    def gate(self, frames):
        return self.e.color_gate(frames, {'kind':'position','value':'middle'})

    def test_position_changes_color(self):
        a, b = [self.gate(self.frames(n)) for n in (1,2)]
        self.assertEqual((a['color'],a['decision']), ('green','allow'))
        self.assertEqual((b['color'],b['eligible'],b['decision']), ('red','purple','outside'))

    def test_order_disagreement(self):
        frames = self.frames(1)
        frames[1]['objects']['green']['center_px'][0] = 410
        self.assertRaises(RuntimeError, self.gate, frames)

    def test_boundary_disagreement(self):
        frames = self.frames(1)
        for frame,x in zip(frames,(237.0,237.5)):
            frame['objects']['green']['center_mm'][0] = x
        self.assertRaises(RuntimeError, self.gate, frames)

    def test_multiple_eligible(self):
        frames = self.frames(1)
        for frame in frames:
            frame['objects']['red']['center_mm'] = [249,33,15]
        self.assertRaises(RuntimeError, self.gate, frames)
