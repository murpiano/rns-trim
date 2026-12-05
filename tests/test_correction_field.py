import unittest
from calibration.correction_field import build_field


class CorrectionFieldTests(unittest.TestCase):
    def sample(self, second, device, delta, lp=1, **extra):
        return {'segment': 6, 'utc': f'2026-11-27T19:03:{second:02d}+00:00',
                'device': device, 'lp': lp, 'delta': delta, 'lat': 59.9, 'lon': 26.1} | extra

    def test_receivers_share_one_vote_per_moment_not_per_track(self):
        samples = [self.sample(0, 1, -2), self.sample(0, 2, -4), self.sample(1, 2, -4)]
        result = build_field(samples, lambda lat, lon: 'cell')
        self.assertAlmostEqual(result['cells'][0]['lp1'], -.9)
        self.assertEqual(result['cells'][0]['count1'], 2)
        self.assertEqual(result['paired_moments'], 1)

    def test_duplicate_exports_and_timezone_spelling_do_not_add_weight(self):
        a = self.sample(0, 1, -2)
        b = a | {'utc': '2026-11-27T22:03:00+03:00'}
        result = build_field([a, b, self.sample(1, 1, -4)], lambda lat, lon: 'cell')
        self.assertAlmostEqual(result['cells'][0]['lp1'], -.4)
        self.assertEqual(result['duplicate_values'], 1)
        self.assertEqual(result['cells'][0]['count1'], 2)

    def test_lp_acceptance_is_independent_and_missing_is_not_zero(self):
        result = build_field([self.sample(0, 2, -2), self.sample(1, 2, .5, lp=2)], lambda lat, lon: str(lon))
        self.assertAlmostEqual(result['cells'][0]['lp1'], .6)
        self.assertEqual(result['cells'][0]['lp2'], .5)
        result = build_field([self.sample(0, 2, .5, lp=2)], lambda lat, lon: 'cell')
        self.assertIsNone(result['cells'][0]['lp1'])
        self.assertEqual(result['cells'][0]['count1'], 0)

    def test_each_time_is_assigned_by_its_actual_gnss_position(self):
        samples = [self.sample(0, 1, -2, lon=25), self.sample(1, 1, -4, lon=26)]
        result = build_field(samples, lambda lat, lon: str(lon))
        self.assertEqual(len(result['cells']), 2)

    def test_same_clock_with_different_gnss_fixes_is_not_paired(self):
        result = build_field([self.sample(0, 1, -2), self.sample(0, 2, -3, lat=60)], lambda lat, lon: 'cell')
        self.assertEqual(result['paired_moments'], 0)
        self.assertEqual(result['cells'][0]['count1'], 2)

    def test_empty_and_invalid_inputs(self):
        self.assertEqual(build_field([], lambda lat, lon: 'cell')['cells'], [])
        for extra in [{'delta': float('nan')}, {'device': 3}, {'utc': '2026-11-27T19:03:00'}]:
            with self.assertRaises(ValueError):
                build_field([self.sample(0, 1, -2) | extra], lambda lat, lon: 'cell')
