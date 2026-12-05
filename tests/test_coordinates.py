"""Synthetic geodetic controls; no connected receiver observations."""
import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from pyproj import Transformer, network
from calibration.coordinates import Coordinates, CRS
from calibration.geometry import DEFAULT_MODEL, Reference
from calibration.live import Capture, sentence
from helper import opened
from calibration.workflow import vector


class CoordinateTests(unittest.TestCase):
    def setUp(self):self.model=copy.deepcopy(DEFAULT_MODEL);self.c=Coordinates(self.model)
    def test_epsg_registry_operation_axis_order_and_control(self):
        # Direct operation from installed EPSG database includes latitude-first axes.
        registry=Transformer.from_pipeline('urn:ogc:def:coordinateOperation:EPSG::5044')
        lat,lon=registry.transform(54.5,20.,errcheck=True)
        p=self.c.convert(54.5,20.)
        self.assertAlmostEqual(lat,54.49970615082546,places=10)
        self.assertAlmostEqual(lon,19.998004363732008,places=10)
        self.assertAlmostEqual(p['lat'],lat,places=11);self.assertAlmostEqual(p['lon'],lon,places=11)
        back=self.c.convert(**p,inverse=True)
        self.assertLess(vector(54.5,20.,back['lat'],back['lon'])['distance'],.01)
        self.assertFalse(network.is_network_enabled())
    def test_source_sk42_is_identity_without_second_shift(self):
        self.model['gnss_datum']='sk42'
        p=Coordinates(self.model).receiver({'lat':54.5,'lon':20.},'gnss')
        self.assertEqual(p['lat'],54.5);self.assertEqual(p['lon'],20.);self.assertEqual(p['datum_operation'],'identity')
    def test_gnss_converted_before_lp_calculation_raw_preserved(self):
        with TemporaryDirectory() as tmp:
            c=Capture(Path(tmp));c.config={'model':self.model};c.state|={'running':True,'ports':{'gnss':'test'}}
            c.consume('gnss',sentence('GNGGA,120000,5430.000,N,02000.000,E,1,08,1.0,0,M,0,M,,'))
            fix=c.latest;p=self.c.convert(54.5,20.,inverse=True)
            self.assertAlmostEqual(fix['lat'],p['lat'],places=10)
            expected=Reference(self.model).calculate(p['lat'],p['lon'])
            self.assertEqual((fix['ref1'],fix['ref2']),expected)
            row=c.snapshot()['measurement'];self.assertEqual(row['gnss_raw_lat'],54.5);self.assertEqual(row['crs'],CRS)
            map_fix=c.snapshot()['gnss']['fix']['map_position']
            self.assertLess(vector(54.5,20.,map_fix['lat'],map_fix['lon'])['distance'],.01)
    def test_unknown_datum_cannot_make_reference_lp(self):
        self.model['gnss_datum']='unknown'
        with TemporaryDirectory() as tmp:
            c=Capture(Path(tmp));c.config={'model':self.model}
            c.consume('gnss',sentence('GNGGA,120000,5430.000,N,02000.000,E,1,08,1.0,0,M,0,M,,'))
            self.assertIsNone(c.latest);self.assertIsNone(c.state['gnss'].get('fix'));self.assertIn('систему координат',c.state['gnss']['error'])
    def test_custom_parameters_and_validation(self):
        self.model|={'datum_operation':'custom','datum_name':'Контроль','datum_parameters':dict(x=0,y=0,z=0,rx=0,ry=0,rz=0,s=0)}
        p=Coordinates(self.model).convert(54.5,20.)
        self.assertAlmostEqual(p['lon'],20.,places=10)
        self.assertNotAlmostEqual(p['lat'],54.5,places=7) # Ellipsoid change still matters.
        self.model['datum_parameters']['s']=float('nan')
        with self.assertRaises(ValueError):Coordinates(self.model)
    def test_map_click_grid_and_legacy_metadata(self):
        with TemporaryDirectory() as tmp:
            app=opened(Path(tmp));model=app.model();centre=app.work
            mapped=app.api('/api/map/convert',{'points':[centre]})['points'][0]
            back=app.api('/api/map/convert',{'points':[mapped],'direction':'to-sk42'})['points'][0]
            self.assertLess(vector(centre['lat'],centre['lon'],back['lat'],back['lon'])['distance'],.01)
            self.assertEqual(app.api('/api/grid/view',mapped|{'half':1,'map_coordinates':True})['cells'],[])
            draft=app.workflow.cell_preview(app.workflow.grid.key(centre['lat'],centre['lon']))
            app.workflow.cell_save(draft|{'lp1':1,'lp2':2,'reliable':True})
            cells=app.api('/api/grid/view',mapped|{'half':1,'map_coordinates':True})['cells']
            self.assertGreater(len(cells),0)
            self.assertLessEqual(len(cells),9)
            self.assertTrue(all('values' in cell and 'reliable' in cell for cell in cells))
            self.assertEqual(len({cell['cell'] for cell in cells}),len(cells))
            # Unknown old coordinates are kept byte-for-byte; never drawn as SK-42.
            with app.navigation.db() as db:db.execute('INSERT INTO waypoints VALUES (?,?)',('old','{"id":"old","lat":54.5,"lon":20}'))
            nav=app.api('/api/navigation');self.assertIsNone(nav['waypoints'][0]['map_position'])
            self.assertEqual(nav['legacy_coordinates'],1)
            self.assertEqual(nav['waypoints'][0]['lat'],54.5)
            with self.assertRaises(ValueError):app.api('/api/model',{'model':model|{'ellipsoid':'wgs84'}})

    def test_station_names_persist_without_new_calculation_phase(self):
        with TemporaryDirectory() as tmp:
            app=opened(Path(tmp));phase=app.workflow.phase()['id'];model=app.model()
            model['station_names']={'master':'Главная','slave1':'Северная','slave2':'Южная'}
            app.api('/api/model',{'model':model})
            self.assertEqual(app.api('/api/state')['model']['station_names'],model['station_names'])
            self.assertEqual(app.workflow.phase()['id'],phase)
            app.close()
            reopened=opened(Path(tmp))
            self.assertEqual(reopened.model()['station_names'],model['station_names'])
            reopened.close()

    def test_centre_change_keeps_history_and_disables_old_corrections(self):
        with TemporaryDirectory() as tmp:
            app=opened(Path(tmp));old=dict(app.work);phase=app.workflow.phase()['id']
            app.api('/api/work/centre',{'lat':54.5,'lon':20.})
            self.assertEqual(app.work['crs'],CRS);self.assertEqual(app.workflow.grid.key(54.5,20.),'5500N02000E')
            self.assertEqual(app.work['centre_history'][0]['lat'],old['lat'])
            self.assertEqual(app.work['centre_history'][0]['last_phase'],phase)
            self.assertEqual(app.workflow.phase()['id'],phase+1)
            self.assertFalse(app.workflow.options()['apply'])
            app.capture.state['running']=True
            with self.assertRaises(ValueError):app.api('/api/work/centre',{'lat':55.,'lon':20.})
            app.capture.state['running']=False
    def test_csv_records_datum_and_original_gnss(self):
        with TemporaryDirectory() as tmp:
            app=opened(Path(tmp));c=app.capture;c.config={'model':app.model()}
            c.state|={'running':True,'ports':{'gnss':'test'}}
            app.workflow.start({},app.model())
            c.consume('gnss',sentence('GNGGA,120000,5430.000,N,02000.000,E,1,08,1.0,0,M,0,M,,'))
            rows=app.workflow.rows();self.assertEqual(rows[0]['gnss_raw_lat'],54.5)
            self.assertEqual(rows[0]['gnss_input_datum'],'wgs84');self.assertEqual(rows[0]['crs'],CRS)
            app.workflow.command('stop');c.stop()
