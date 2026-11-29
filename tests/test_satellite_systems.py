import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from calibration.live import Capture, sentence

class SatelliteSystemsTests(unittest.TestCase):
    def test_gsv_counts_are_separate_fresh_and_not_inferred_from_mixed_talker(self):
        with TemporaryDirectory() as directory:
            capture = Capture(Path(directory))
            capture.state.update(running=True, gnss={}, rns={})
            capture.consume('gnss', sentence('GPGSV,2,1,08,01,30,100,45'))
            capture.consume('gnss', sentence('GLGSV,1,1,05,65,35,200,40'))
            capture.consume('gnss', sentence('GNGSV,1,1,30,01,30,100,45'))
            self.assertEqual(capture.snapshot()['gnss']['satellite_systems'], {'GPS': 8, 'ГЛОНАСС': 5})
            capture.satellite_systems['GPS']['received'] = time.monotonic() - 16
            self.assertEqual(capture.snapshot()['gnss']['satellite_systems'], {'ГЛОНАСС': 5})
            capture.state['running'] = False
            self.assertEqual(capture.snapshot()['gnss']['satellite_systems'], {})

    def test_invalid_gsv_does_not_create_or_replace_counts(self):
        with TemporaryDirectory() as directory:
            capture = Capture(Path(directory))
            capture.state.update(running=True, gnss={}, rns={})
            capture.consume('gnss', sentence('GAGSV,1,1,04,01,30,100,45'))
            capture.consume('gnss', sentence('GAGSV,1,2,09,01,30,100,45'))
            capture.consume('gnss', sentence('GAGSV,1,1,invalid,01,30,100,45'))
            self.assertEqual(capture.snapshot()['gnss']['satellite_systems'], {'Galileo': 4})
