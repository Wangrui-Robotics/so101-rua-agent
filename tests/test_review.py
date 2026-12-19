import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
import review


class ReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        review.verify()
        cls.engine = review.engine()

    def setUp(self):
        self.v, self.a, self.s, self.live = review.records()

    def validate(self):
        return review.validate(*self.engine, self.v, self.a, self.s, self.live)

    def test_offline(self):
        with patch('socket.socket', side_effect=AssertionError('network')), \
             patch('subprocess.Popen', side_effect=AssertionError('subprocess')):
            data, tasks = review.check()
        self.assertEqual(set(tasks), {'left','middle','right'})
        self.assertEqual(review.select(data,1,'middle')['color'], 'green')
        self.assertEqual(review.select(data,2,'left')['commands'], ['observe'])

    def test_duplicate(self):
        self.a['history']['rows'][0] = self.a['history']['rows'][1]
        self.assertRaises(ValueError, self.validate)

    def test_outside_motion(self):
        self.a['history']['rows'][0]['commands'].append('hover')
        self.assertRaises(ValueError, self.validate)

    def test_wrong_color(self):
        self.a['history']['rows'][3]['color'] = 'red'
        self.assertRaises(ValueError, self.validate)

    def test_retry_count(self):
        self.a['history']['cameras']['retries'] += 1
        self.assertRaises(ValueError, self.validate)

    def test_placement_error(self):
        self.a['history']['rows'][4]['placement_error_mm'] += 1
        self.assertRaises(ValueError, self.validate)

    def test_calibration(self):
        self.v['calibration']['color']['green'][0] += 1
        self.assertRaises(ValueError, self.validate)

    def test_unexpected_api(self):
        self.s['api_calls'] = 1
        self.assertRaises(ValueError, self.validate)
