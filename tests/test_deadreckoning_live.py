import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from calibration.geometry import DEFAULT_MODEL
from calibration.live import sentence
from helper import opened

VALID_GGA='GNGGA,120000,5901.7400,N,02603.2690,E,1,08,1.0,0,M,0,M,,'
INVALID_GGA='GNGGA,120000,,,,,0,00,99.99,,,,,,'


class DeadReckoningLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.app=opened(Path(self.temp.name));self.c=self.app.capture
        self.c.config={'model':copy.deepcopy(DEFAULT_MODEL),'mapping':{},'tolerance':2}
        self.c.state|={'running':True,'gnss':{},'rns':{},'ports':{'gnss':'COM5','rns':'COM2'}}
    def tearDown(self):self.app.capture.stop();self.temp.cleanup()
    def test_no_dr_before_any_valid_fix(self):
        self.c.consume('gnss',sentence(INVALID_GGA))
        self.assertIsNone(self.c.dr)
    def test_dr_starts_from_last_valid_fix_after_loss(self):
        self.c.consume('gnss',sentence(VALID_GGA))
        self.c.consume('gnss',sentence(INVALID_GGA))
        self.assertIsNotNone(self.c.dr)
        self.assertAlmostEqual(self.c.dr['lat'],59+1.74/60,places=3)  # datum conversion (wgs84->sk42) shifts this by ~1e-4 deg
        self.assertEqual(self.c.dr['source'],'frozen_gnss')
    def test_dr_clears_when_gnss_returns(self):
        self.c.consume('gnss',sentence(VALID_GGA))
        self.c.consume('gnss',sentence(INVALID_GGA))
        self.c.consume('gnss',sentence(VALID_GGA))
        self.assertIsNone(self.c.dr)
    def test_dr_ticks_forward_using_frozen_course_speed(self):
        self.c.consume('gnss',sentence('GNRMC,120000.00,A,6001.740,N,02703.269,E,10.0,090.0,101126,,,A'))
        self.c.consume('gnss',sentence(INVALID_GGA))
        start=dict(self.c.dr)
        self.c.consume('rns',sentence('PRNS,120001,689.100,2655.500'))
        self.assertGreater(self.c.dr['updated'],start['updated'])
        self.assertNotEqual((self.c.dr['lat'],self.c.dr['lon']),(start['lat'],start['lon']))
        self.assertEqual(self.c.dr['source'],'frozen_gnss')
    def test_dr_prefers_fresh_receiver_course_speed_over_frozen_gnss(self):
        self.c.consume('gnss',sentence('GNRMC,120000.00,A,6001.740,N,02703.269,E,10.0,090.0,101126,,,A'))
        self.c.consume('gnss',sentence(INVALID_GGA))
        self.c.consume('rns',sentence('MRRMA,A,5901.7400,N,02603.2690,E,00689.100,02655.500,05.0,180.0,,,A'))
        self.assertEqual(self.c.dr['source'],'rns_receiver')
        self.assertEqual(self.c.dr['cog'],180.0);self.assertEqual(self.c.dr['sog'],5.0)
    def test_dr_falls_back_to_originally_frozen_gnss_course_when_receiver_goes_stale(self):
        self.c.consume('gnss',sentence('GNRMC,120000.00,A,6001.740,N,02703.269,E,10.0,090.0,101126,,,A'))
        self.c.consume('gnss',sentence(INVALID_GGA))
        self.c.consume('rns',sentence('MRRMA,A,5901.7400,N,02603.2690,E,00689.100,02655.500,05.0,180.0,,,A'))
        self.assertEqual(self.c.dr['source'],'rns_receiver')
        self.c.state['rns']['reported_received']-=1000  # receiver course/speed now stale
        self.c.consume('rns',sentence('PRNS,120001,689.100,2655.500'))
        self.assertEqual(self.c.dr['source'],'frozen_gnss')
        self.assertEqual(self.c.dr['cog'],90.0);self.assertEqual(self.c.dr['sog'],10.0)
    def test_emitted_row_carries_dr_fields_when_active(self):
        self.c.consume('gnss',sentence('GNRMC,120000.00,A,6001.740,N,02703.269,E,10.0,090.0,101126,,,A'))
        self.c.consume('gnss',sentence(INVALID_GGA))
        self.c.consume('rns',sentence('MRRMA,A,6005.7400,N,02603.2690,E,00689.100,02655.500,00.0,000.0,,,A'))
        m=self.c.state['measurement']
        self.assertIsNotNone(m)
        self.assertIn('dr_lat',m);self.assertIn('dr_lon',m);self.assertGreaterEqual(m['dr_age'],0)
    def test_snapshot_exposes_dead_reckoning_with_map_position(self):
        self.c.consume('gnss',sentence('GNRMC,120000.00,A,6001.740,N,02703.269,E,10.0,090.0,101126,,,A'))
        self.c.consume('gnss',sentence(INVALID_GGA))
        s=self.c.snapshot()
        self.assertIsNotNone(s['dead_reckoning'])
        self.assertIn('map_position',s['dead_reckoning'])
        self.assertEqual(s['dead_reckoning']['cog'],90.0);self.assertEqual(s['dead_reckoning']['sog'],10.0)
    def test_snapshot_dead_reckoning_clears_after_stop(self):
        self.c.consume('gnss',sentence('GNRMC,120000.00,A,6001.740,N,02703.269,E,10.0,090.0,101126,,,A'))
        self.c.consume('gnss',sentence(INVALID_GGA))
        self.assertIsNotNone(self.c.snapshot()['dead_reckoning'])
        self.c.stop()
        self.assertIsNone(self.c.snapshot()['dead_reckoning'])
    def test_snapshot_dead_reckoning_is_none_without_loss(self):
        self.c.consume('gnss',sentence('GNGGA,120000,5901.7400,N,02603.2690,E,1,08,1.0,0,M,0,M,,'))
        self.assertIsNone(self.c.snapshot()['dead_reckoning'])
