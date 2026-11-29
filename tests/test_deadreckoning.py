import unittest
from geographiclib.geodesic import Geodesic
from calibration.deadreckoning import advance

GEOD = Geodesic(6378245, 1/298.3)


class AdvanceTests(unittest.TestCase):
    def test_matches_geodesic_direct_for_known_course_speed_time(self):
        lat, lon = advance(60.0, 27.0, 90.0, 10.0, 60.0)  # 10 kn due east for 60 s
        expected = GEOD.Direct(60.0, 27.0, 90.0, 10.0*0.514444*60.0)
        self.assertAlmostEqual(lat, expected['lat2'], places=9)
        self.assertAlmostEqual(lon, expected['lon2'], places=9)

    def test_zero_speed_does_not_move(self):
        self.assertEqual(advance(60.0, 27.0, 45.0, 0.0, 120.0), (60.0, 27.0))

    def test_zero_or_negative_time_does_not_move(self):
        self.assertEqual(advance(60.0, 27.0, 45.0, 10.0, 0.0), (60.0, 27.0))
        self.assertEqual(advance(60.0, 27.0, 45.0, 10.0, -5.0), (60.0, 27.0))

    def test_none_course_or_speed_does_not_move(self):
        self.assertEqual(advance(60.0, 27.0, None, 10.0, 60.0), (60.0, 27.0))
        self.assertEqual(advance(60.0, 27.0, 45.0, None, 60.0), (60.0, 27.0))
