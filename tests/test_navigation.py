import base64
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from calibration.geometry import DEFAULT_MODEL
from calibration.live import Capture, sentence
from calibration.navigation import Navigation

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l9sAAAAASUVORK5CYII=')


class NavigationTests(unittest.TestCase):
    def test_waypoint_validation_and_edit_remove_undo_persist(self):
        with TemporaryDirectory() as tmp:
            n=Navigation(Path(tmp))
            p=n.waypoint({'name':'14','lat':'54,5','lon':20})
            edited=n.waypoint(p|{'name':'14 исправлена','lat':55})
            self.assertEqual(edited['id'],p['id'])
            n.waypoint({'id':p['id'],'action':'remove'})
            self.assertTrue(n.snapshot()['waypoints'][0]['deleted'])
            n.waypoint({'id':p['id'],'action':'undo'})
            self.assertEqual(Navigation(Path(tmp)).snapshot()['waypoints'][0],edited)
            for lat in ('NaN',91,''):
                with self.assertRaises(ValueError):n.waypoint({'name':'bad','lat':lat,'lon':20})

    def test_saved_tracks_keep_receiver_identity(self):
        with TemporaryDirectory() as tmp:
            n=Navigation(Path(tmp))
            n.fix({'lat':60.,'lon':30.,'time':'12:00:00'},'session',False)
            n.fix({'lat':60.0001,'lon':30.0001,'time':'12:00:00'},'session',False,'rns')
            self.assertEqual([p['role'] for p in Navigation(Path(tmp)).snapshot()['track']],['gnss','rns'])
            with self.assertRaisesRegex(ValueError,'источник'):n.fix({'lat':60.,'lon':30.,'time':'12:00:00'},'session',False,'other')

    def test_mbtiles_tms_flip_and_validation(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);n=Navigation(root);src=root/'fixture.mbtiles'
            with sqlite3.connect(src) as db:
                db.execute('CREATE TABLE metadata(name,value)');db.execute('INSERT INTO metadata VALUES (?,?)',('bounds','9,53,31,66'))
                db.execute('CREATE TABLE tiles(zoom_level,tile_column,tile_row,tile_data)')
                db.execute('INSERT INTO tiles VALUES(1,1,0,?)',(PNG,))
            data=src.read_bytes();c=n.import_chart(BytesIO(data),len(data),'Test')
            self.assertEqual(n.tile(c['id'],1,1,1),(PNG,'image/png'))
            self.assertEqual(n.tile(c['id'],1,1,0)[0],b'')
            with self.assertRaises(ValueError):n.tile('../fixture',1,1,1)
            with self.assertRaises(ValueError):n.import_chart(BytesIO(b'bad'),3,'bad')
            self.assertEqual(len(n.snapshot()['charts']),1)
            self.assertEqual(len(list(n.charts.glob('*.mbtiles'))),1)
            with self.assertRaises(ValueError):n.image_type(b'vector pbf')

    def test_gnss_only_capture_persists_track_without_rns(self):
        class Port:
            in_waiting=0;is_open=True
            def read(self,_):return b''
            def close(self):self.is_open=False
        with TemporaryDirectory() as tmp:
            root=Path(tmp);n=Navigation(root);c=Capture(root/'captures',n.fix)
            with patch('calibration.serial_transport.open_port',return_value=Port()):
                c.start({'model':DEFAULT_MODEL,'gnss':{'port':'COM1','baud':4800},'rns':{'port':''}})
                try:
                    c.consume('gnss',sentence('GNGGA,120000,5430.000,N,02000.000,E,1,08,1.0,0,M,0,M,,'))
                    self.assertEqual(c.snapshot()['ports'],{'gnss':'COM1'})
                    self.assertEqual(len(n.snapshot()['track']),1)
                    # A WGS84 observation is stored/displayed in SK-42, not relabelled.
                    self.assertAlmostEqual(n.snapshot()['track'][0]['lat'],54.50029380914853,places=9)
                    self.assertEqual(n.snapshot()['track'][0]['crs'],'EPSG:4284')
                    with self.assertRaisesRegex(ValueError,'оба приёмника'):c.begin('14','calibration')
                finally:c.stop()
            self.assertEqual(len(Navigation(root).snapshot()['track']),1)
            self.assertEqual(n.snapshot(after=n.snapshot()['track'][0]['id'])['track'],[])

    def test_recorded_measurement_persists_both_device_paths(self):
        from helper import opened
        with TemporaryDirectory() as tmp:
            app=opened(Path(tmp))
            with patch.object(app.workflow,'write',return_value=True), patch.object(app.workflow,'status',return_value={'id':'run'}):
                app.measurement({'gnss_lat':60.,'gnss_lon':30.,'receiver_lat':60.0001,'receiver_lon':30.0001,'source_time':'12:00:00','demo':False})
            self.assertEqual([p['role'] for p in app.navigation.snapshot()['track']],['gnss','rns'])

    def test_chart_catalog_is_shared_between_work_directories(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);other=root/'other';other.mkdir()
            first=Navigation(root);second=Navigation(other,root)
            with first.catalog_db() as db:db.execute('INSERT INTO charts VALUES(?,?)',('a'*32,json.dumps({'id':'a'*32,'name':'Shared'})))
            self.assertEqual(second.snapshot()['charts'][0]['name'],'Shared')
            self.assertEqual(first.charts,second.charts)
