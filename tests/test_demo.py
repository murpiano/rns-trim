import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from calibration.server import Application
from calibration.demo import ROUTE, station_model
from calibration.coordinates import Coordinates
from calibration.geometry import SK42_GEODESIC
from calibration.workflow import geometric_factor


class DemoTests(unittest.TestCase):
    def test_geometry_stays_well_conditioned_along_entire_route(self):
        model=station_model()
        coords=Coordinates(model)
        points=[coords.convert(*p,inverse=True) for p in ROUTE]
        factors=[]
        for a,b in zip(points,points[1:]):
            leg=SK42_GEODESIC.Inverse(a['lat'],a['lon'],b['lat'],b['lon'])
            for i in range(101):
                point=SK42_GEODESIC.Direct(a['lat'],a['lon'],leg['azi1'],leg['s12']*i/100)
                factor=geometric_factor(point['lat2'],point['lon2'],model)
                self.assertIsNotNone(factor)
                factors.append(factor)
        self.assertLess(max(factors),1.8)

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
                self.assertEqual(doc['paths'][0]['coordinate_datum'],'wgs84')
                record=doc['paths'][0]['session']
                analysis=app.api('/api/processing/track-analysis',{'recording':record,'model':'recorded'})
                self.assertEqual(len(analysis['rows']),361)
                self.assertGreater(analysis['summary']['distance']['mean'],0)
                self.assertAlmostEqual(analysis['summary']['delta1']['mean'],.12,delta=.01)
                self.assertTrue(all(row['demo'] for row in app.workflow.rows()))
                settings=app.works.client_settings(key)
                self.assertEqual(settings['rns.instrument.gnss.source'],'emulator')
                self.assertEqual(settings['rns.instrument.rns.source'],'emulator')
                self.assertEqual(settings['rns.emulator.rns.datum'],'wgs84')
                with app.db() as db:
                    stored=json.loads(db.execute('SELECT body FROM recordings WHERE id=?',(record,)).fetchone()[0])
                self.assertTrue(app.workflow.file_path(stored).is_file())
                self.assertTrue(app.active_rns_id())
                self.assertEqual(app.capture.state['running'],False)
            finally:
                app.close()
