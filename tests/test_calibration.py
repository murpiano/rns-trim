import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
from calibration.geometry import DEFAULT_MODEL, Reference, from_ranges
from calibration.core import Sample, analyze, route, parse_report, nmea_fields, nmea_fix
from calibration.live import Capture, sentence
from helper import opened


def sample(delta1=1.0, delta2=-2.0, stamp='12:00:00'):
    lat, lon = 59+1.740/60, 26+3.269/60
    a, b = Reference(DEFAULT_MODEL).calculate(lat, lon)
    return Sample(stamp, lat, lon, a-delta1, b-delta2)


def point(name, a, b, count=1):
    return {'id': name, 'name': name, 'stage': 'calibration', 'model': copy.deepcopy(DEFAULT_MODEL),
            'samples': [sample(a, b).__dict__ for _ in range(count)], 'demo': False}


class Calculations(unittest.TestCase):
    def test_reference_formula_with_synthetic_ranges(self):
        model = copy.deepcopy(DEFAULT_MODEL)
        model.update(speed=300, base1=1000, base2=1200, delay1=10, delay2=20)
        actual = from_ranges(300000, 330000, 360000, model)
        self.assertEqual(actual, (1110, 1420))

    def test_synthetic_reference_uses_geodesic_distances(self):
        ref = Reference(DEFAULT_MODEL)
        lat, lon = 60.0, 27.0
        distances = [ref.geodesic.Inverse(lat, lon, DEFAULT_MODEL[k]['lat'], DEFAULT_MODEL[k]['lon'])['s12'] for k in ('master', 'slave1', 'slave2')]
        expected = from_ranges(*distances, DEFAULT_MODEL)
        self.assertEqual(ref.calculate(lat, lon), expected)

    def test_inverse_rnp_roundtrip_uses_local_gnss_branch(self):
        ref = Reference(DEFAULT_MODEL)
        for lat, lon in [(59.029, 26.0545), (55.27, 18.53), (58.5, 21.2)]:
            lp1, lp2 = ref.calculate(lat, lon)
            position = ref.solve(lp1, lp2, lat+.001, lon-.002)
            distance = ref.geodesic.Inverse(lat, lon, position['lat'], position['lon'])['s12']
            self.assertLess(distance, .01)

    def test_coordinate_error_preserves_rnp_error(self):
        ref = Reference(DEFAULT_MODEL)
        a, b = ref.calculate(59.029, 26.0545)
        position = ref.solve(a-.4, b+.7, 59.029, 26.0545)
        recovered = ref.calculate(position['lat'], position['lon'])
        self.assertAlmostEqual(recovered[0], a-.4, places=6)
        self.assertAlmostEqual(recovered[1], b+.7, places=6)
        self.assertAlmostEqual(position['distance'], (position['north']**2+position['east']**2)**.5)
        self.assertGreater(position['distance'], 200)

    def test_inverse_rejects_impossible_rnp(self):
        with self.assertRaises(ValueError):
            Reference(DEFAULT_MODEL).solve(1e8, -1e8, 60, 27)

    def test_signed_reference_minus_rns(self):
        result = analyze([sample(1.25, -.75), sample(.75, -1.25)], DEFAULT_MODEL)
        self.assertAlmostEqual(result['lp1']['mean'], 1)
        self.assertAlmostEqual(result['lp2']['mean'], -1)
        self.assertAlmostEqual(result['lp1']['std'], .25)

    def test_equal_point_weights_and_local_residuals(self):
        result = route([point('A', 1, -2, 1), point('B', 3, -4, 100)])
        self.assertAlmostEqual(result['mean1'], 2)
        self.assertAlmostEqual(result['mean2'], -3)
        self.assertAlmostEqual(result['points'][0]['residual1'], -1)
        self.assertAlmostEqual(result['points'][1]['residual1'], 1)
        self.assertAlmostEqual(sum(p['residual2'] for p in result['points']), 0)

    def test_return_pass_does_not_change_station_correction(self):
        a, b = point('A', 1, 2), point('B', 100, 200)
        b['stage'] = 'verification'
        self.assertAlmostEqual(route([a, b])['mean1'], 1)

    def test_mixed_demo_or_models_have_no_common_correction(self):
        a, b = point('A', 1, 2), point('B', 2, 3)
        b['demo'] = True
        self.assertIsNone(route([a, b])['mean1'])
        self.assertTrue(route([a, b])['warning'])
        b['demo'] = False
        b['model']['delay1'] += 1
        self.assertIsNone(route([a, b])['mean1'])

    def test_interval_crosses_midnight(self):
        samples = [sample(stamp=s) for s in ['23:59:58', '00:00:01', '12:00:00']]
        self.assertEqual(analyze(samples, DEFAULT_MODEL, '23:59:50', '00:00:05')['count'], 2)
        self.assertEqual(analyze(samples, DEFAULT_MODEL, '13:00:00', '14:00:00')['count'], 0)

    def test_report_uses_gnss_coordinates_not_logged_lp(self):
        text = "12:00:00,KVITOK MAGA,60°00.000'N,027°00.000'E,688.30,2657.74,0,0\n,BRIZ,60°01.740'N,027°03.269'E,9999,9999,0,0\n,Popravki,0,0,0\n"
        records, warnings = parse_report(text)
        self.assertFalse(warnings)
        self.assertEqual(len(records), 1)
        self.assertAlmostEqual(records[0].lat, 60+1.740/60)
        result = analyze(records, DEFAULT_MODEL)
        self.assertLess(result['rows'][0]['ref1'], 1000)

    def test_bad_record_cannot_attach_to_previous_record(self):
        text = "12:00:00,KVITOK MAGA,0,0,1,2\nBAD,KVITOK MAGA,0,0,broken,2\n,BRIZ,60°01.740'N,027°03.269'E,0,0\n"
        rows, warnings = parse_report(text)
        self.assertEqual(rows, [])
        self.assertTrue(warnings)


class NMEA(unittest.TestCase):
    def test_gn_talker_and_invalid_fix(self):
        line = sentence('GNGGA,120000,5901.7400,N,02603.2690,E,1,10,0.9,5,M,0,M,,')
        fix = nmea_fix(nmea_fields(line))
        self.assertAlmostEqual(fix['lat'], 59+1.74/60)
        self.assertIsNone(nmea_fix(nmea_fields(sentence('GNGGA,120000,5901.7400,N,02603.2690,E,0,0,0,0,M,0,M,,'))))
        with self.assertRaises(ValueError):
            nmea_fields(line[:-2]+'XX')

    def test_pairing_rejects_bad_gnss_and_utc_mismatch(self):
        with TemporaryDirectory() as directory:
            capture = Capture(Path(directory))
            capture.config = {'model': copy.deepcopy(DEFAULT_MODEL), 'tolerance': 2,
                              'mapping': {'sentence': 'PRNS', 'lp1': 2, 'lp2': 3, 'time': 1}}
            good = sentence('GPGGA,235959,5901.7400,N,02603.2690,E,1,10,0.9,5,M,0,M,,')
            capture.consume('gnss', good)
            capture.consume('rns', sentence('PRNS,000000,689,2655'))
            self.assertIsNotNone(capture.snapshot()['last_pair'])
            capture.consume('rns', sentence('PRNS,120000,689,2655'))
            self.assertIsNone(capture.snapshot()['last_pair'])
            capture.consume('gnss', good[:-2]+'XX')
            capture.consume('rns', sentence('PRNS,000000,689,2655'))
            self.assertIsNone(capture.snapshot()['last_pair'])

    def test_gnss_reference_and_cloud_are_independent_of_rns(self):
        with TemporaryDirectory() as directory:
            c = Capture(Path(directory))
            c.config = {'model': copy.deepcopy(DEFAULT_MODEL), 'tolerance': 2}
            c.consume('gnss', sentence('GPGGA,120000,5901.7400,N,02603.2690,E,1,10,0.9,5,M,0,M,,'))
            snapshot = c.snapshot()
            self.assertEqual(len(snapshot['gnss_positions']), 1)
            self.assertEqual(snapshot['positions'], [])
            self.assertIn('ref1', snapshot['gnss']['fix'])
            self.assertIsNone(snapshot.get('last_pair'))

    def test_stale_gnss_does_not_produce_sample(self):
        with TemporaryDirectory() as directory:
            c = Capture(Path(directory))
            c.config = {'model': copy.deepcopy(DEFAULT_MODEL), 'tolerance': 1,
                        'mapping': {'sentence': 'PRNS', 'lp1': 1, 'lp2': 2}}
            c.latest = {'lat': 60, 'lon': 27, 'time': '12:00:00', 'received': time.monotonic()-10}
            c.consume('rns', sentence('PRNS,689,2655'))
            self.assertIsNone(c.snapshot()['last_pair'])


class Persistence(unittest.TestCase):
    def test_save_remove_undo_and_restart(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            app = opened(root)
            stored = app.save_point('14', 'calibration', [sample()], copy.deepcopy(DEFAULT_MODEL))
            self.assertAlmostEqual(app.api('/api/state')['route']['mean1'], 1)
            app.api('/api/remove', {'id': stored['id']})
            self.assertIsNone(app.api('/api/state')['route']['mean1'])
            restarted = opened(root)
            restarted.api('/api/undo', {'id': stored['id']})
            self.assertAlmostEqual(restarted.api('/api/state')['route']['mean1'], 1)
            with self.assertRaises(ValueError):
                restarted.save_point('14', 'calibration', [sample()], DEFAULT_MODEL)

    def test_mutations_cannot_be_called_as_get(self):
        with TemporaryDirectory() as directory:
            app = opened(Path(directory))
            with self.assertRaises(ValueError):
                app.api('/api/live/stop')

    def test_demo_capture_finishes_without_duplicate_station_correction(self):
        with TemporaryDirectory() as directory:
            app = opened(Path(directory))
            app.api('/api/live/start', {'demo': True})
            try:
                app.api('/api/record/start', {'name': 'demo', 'stage': 'calibration'})
                deadline = time.monotonic()+4
                while not app.capture.samples and time.monotonic()<deadline:
                    time.sleep(.05)
                p = app.api('/api/record/finish', {})
                self.assertTrue(p['demo'])
                self.assertGreater(p['stats']['count'], 0)
                self.assertAlmostEqual(p['stats']['lp1']['mean'], .4, delta=.05)
                self.assertFalse(app.capture.state['recording'])
            finally:
                app.capture.stop()


if __name__ == '__main__':
    unittest.main()
