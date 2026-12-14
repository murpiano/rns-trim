import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from calibration.server import Application


class DemoTests(unittest.TestCase):
    def test_demo_is_isolated_reusable_and_analyzable(self):
        with TemporaryDirectory() as root:
            app=Application(Path(root))
            try:
                original=app.api('/api/works/create',{'name':'Existing'})['id']
                app.open_work(original)
                result=app.api('/api/works/demo',{})
                self.assertEqual(app.work['id'],original)
                key=result['id']
                self.assertEqual(app.api('/api/works/demo',{})['id'],key)
                app.open_work(key)
                doc=app.api('/api/map-workspace')
                self.assertEqual(len(doc['routes']),1)
                self.assertEqual(len(doc['points']),5)
                self.assertEqual(len(doc['paths']),1)
                record=doc['paths'][0]['session']
                analysis=app.api('/api/processing/track-analysis',{'recording':record,'model':'recorded'})
                self.assertEqual(len(analysis['rows']),361)
                self.assertGreater(analysis['summary']['distance']['mean'],0)
                self.assertAlmostEqual(analysis['summary']['delta1']['mean'],.12,delta=.01)
                self.assertTrue(all(row['demo'] for row in app.workflow.rows()))
                settings=app.works.client_settings(key)
                self.assertEqual(settings['rns.instrument.gnss.source'],'emulator')
                self.assertEqual(settings['rns.instrument.rns.source'],'emulator')
                with app.db() as db:
                    stored=json.loads(db.execute('SELECT body FROM recordings WHERE id=?',(record,)).fetchone()[0])
                self.assertTrue(app.workflow.file_path(stored).is_file())
                self.assertTrue(app.active_rns_id())
                self.assertEqual(app.capture.state['running'],False)
            finally:
                app.close()
