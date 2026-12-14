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
                grid=app.api('/api/grid')
                self.assertEqual(len(grid['tables']),1)
                self.assertIn('synthetic',grid['tables'][0]['name'])
                cells=app.workflow.table()['cells']
                self.assertGreaterEqual(len(cells),3)
                self.assertEqual(sum(cell['count'] for cell in cells),361)
                self.assertTrue(all(.08<=c['lp1']<=.16 and -.11<=c['lp2']<=-.05 for c in cells))
                view=app.api('/api/grid/view',{'lat':57.05,'lon':11.60,'map_coordinates':True})
                self.assertEqual(len(view['cells']),len(cells))
                self.assertTrue(all(c['reliable'] for c in view['cells']))
                # Simulate the previous demo version: retain its recording and
                # settings, remove only the newly added example grid and marker.
                table=grid['tables'][0]['id']
                app.workflow.table_remove({'id':table})
                with app.workflow.db() as db:
                    db.execute("DELETE FROM work_options WHERE key='kattegat-demo-grid-v1'")
                app.open_work(original)
                app.open_work(key)
                self.assertEqual(len(app.workflow.tables()['tables']),1)
                self.assertEqual(len(app.workflow.rows()),361)
                self.assertEqual(app.works.client_settings(key),settings)
                # Once seeded, deleting the demo table is a lasting user choice.
                app.workflow.table_remove({'id':app.workflow.tables()['tables'][0]['id']})
                app.open_work(original)
                app.open_work(key)
                self.assertEqual(app.workflow.tables()['tables'],[])

            finally:
                app.close()
