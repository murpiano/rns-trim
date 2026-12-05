from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from calibration.server import Application


class EmulatorRecordingTest(unittest.TestCase):
    def test_failed_emulator_start_does_not_leave_recording_active(self):
        with TemporaryDirectory() as folder:
            app = Application(Path(folder))
            app.open_work(app.works.create({'name': 'Тест'})['id'])
            app.api('/api/rns-systems/save', {'model':app.model()})
            try:
                app.api('/api/emulator/prepare', {'route': [{'lat': 60, 'lon': 27}], 'gnss_sigma': 0, 'rns_quantum': 0})
                with patch.object(app, 'start_track_emulator', side_effect=ValueError('Ошибка эмулятора')):
                    with self.assertRaisesRegex(ValueError, 'Ошибка эмулятора'):
                        app.api('/api/logger/start', {'name': 'Трек', 'auto_emulator': True})
                self.assertEqual(app.workflow.status()['status'], 'stopped')
            finally:
                app.close()

    def test_record_starts_emulator_and_emulator_controls_recording(self):
        with TemporaryDirectory() as folder:
            app = Application(Path(folder))
            app.open_work(app.works.create({'name': 'Тест'})['id'])
            app.api('/api/rns-systems/save', {'model':app.model()})
            try:
                app.api('/api/emulator/prepare', {'route': [{'lat': 60, 'lon': 27}, {'lat': 60.5, 'lon': 27}], 'speed_knots': 10, 'time_scale': 20, 'gnss_sigma': 0, 'rns_quantum': 0})
                started = app.api('/api/logger/start', {'name': 'Трек', 'interval': 1, 'auto_emulator': True})
                self.assertEqual(app.emulator.snapshot()['status'], 'running')
                deadline = time.monotonic() + 5
                while app.workflow.status()['count'] == 0 and time.monotonic() < deadline:
                    time.sleep(.05)
                self.assertGreater(app.workflow.status()['count'], 0)
                app.api('/api/logger/pause', {})
                self.assertEqual(app.emulator.snapshot()['status'], 'running')
                app.api('/api/logger/resume', {})
                self.assertEqual(app.emulator.snapshot()['status'], 'running')
                app.api('/api/logger/stop', {})
                self.assertEqual(app.emulator.snapshot()['status'], 'running')
                app.api('/api/logger/start', {'name':'Второй трек','auto_emulator':True})
                app.api('/api/emulator/pause', {})
                self.assertEqual(app.workflow.status()['status'], 'paused')
                app.api('/api/logger/resume', {'auto_emulator': True})
                self.assertEqual(app.emulator.snapshot()['status'], 'paused')
                self.assertEqual(app.workflow.status()['status'], 'recording')
                app.api('/api/emulator/resume', {})
                app.api('/api/emulator/pause', {})
                app.api('/api/emulator/resume', {})
                self.assertEqual(app.workflow.status()['status'], 'paused')
                app.api('/api/logger/resume', {'auto_emulator': True})
                self.assertEqual(app.workflow.status()['status'], 'recording')
                app.api('/api/emulator/stop', {})
                self.assertEqual(app.workflow.status()['status'], 'stopped')
                self.assertEqual(app.emulator.snapshot()['status'], 'ready')
                self.assertGreater(next(r for r in app.workflow.recordings() if r['id'] == started['id'])['count'], 0)
            finally:
                app.close()
