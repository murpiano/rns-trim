import io
import json
from http.server import ThreadingHTTPServer
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import threading
import unittest
import unittest.mock
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from calibration import scenarios
from calibration.geometry import DEFAULT_MODEL
from calibration.server import Application, handler_for
from calibration.workflow import Works


def legacy_storage(root):
    """A data folder written by the version that created a scenario automatically."""
    data = root/'data'; data.mkdir()
    with sqlite3.connect(data/'works.sqlite3') as db:
        db.execute('CREATE TABLE works(id TEXT PRIMARY KEY, body TEXT NOT NULL)')
        for key, name, extra in (('legacy', 'Существующая работа', {}), ('a'*32, 'Тест', {}), ('b'*32, 'Старый', {'archived': True})):
            db.execute('INSERT INTO works VALUES (?,?)', (key, json.dumps({'id': key, 'crs': 'EPSG:4284', 'name': name, 'area': '', 'lat': 59.029, 'lon': 27.05, 'radius': 50000, 'created': '2026-11-10T10:00:00+00:00'} | extra)))
    return data


class ScenarioTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(); self.root = Path(self.temp.name); self.app = Application(self.root)

    def tearDown(self):
        self.app.close(); self.temp.cleanup()

    def create(self, name):
        return self.app.api('/api/works/create', {'name': name})['id']

    def names(self):
        return [w['name'] for w in self.app.api('/api/works')['works']]

    def filled(self, name='Исходный'):
        key = self.create(name); self.app.api('/api/works/open', {'id': key})
        recording = self.app.workflow.start({'name': 'Проход', 'point': '14'}, DEFAULT_MODEL)
        self.app.workflow.write({'utc': '2026-11-10T12:00:00Z', 'source_time': '12:00:00', 'gnss_lat': 59.029, 'gnss_lon': 26.05448}, clock=0)
        self.app.workflow.write_raw_message('gnss','$GNGGA,example*00','2026-11-10T12:00:00Z',False)
        self.app.workflow.command('stop')
        self.app.api('/api/map-workspace', self.document())
        return key, recording

    @staticmethod
    def document():
        from calibration.navworkspace import DEFAULT_DISPLAY
        point = {'id': 'p1', 'name': 'Точка', 'lat': 60.0, 'lon': 27.0, 'route': 'r1', 'symbol': 'circle', 'order': 1, 'manager_order': 1}
        return {'revision': 0, 'routes': [{'id': 'r1', 'name': 'Маршрут 1'}], 'points': [point], 'layers': [], 'paths': [], 'display': DEFAULT_DISPLAY}

    # --- start without a scenario -------------------------------------------------

    def test_starts_empty_and_blocks_work_until_a_scenario_is_chosen(self):
        self.assertIsNone(self.app.work)
        self.assertEqual(self.app.api('/api/runtime'),{'api_version':2,'storage':str((self.root/'data').resolve())})
        overview = self.app.api('/api/works')
        self.assertEqual((overview['works'], overview['deleted'], overview['current'], overview['recent']), ([], [], None, None))
        live = self.app.api('/api/live')
        self.assertFalse(live['running']); self.assertFalse(live['recording']); self.assertIsNone(live['work']); self.assertEqual(live['logger']['status'], 'stopped')
        self.assertFalse(self.app.api('/api/live/stop', {})['running'])
        for path, data in (('/api/state', None), ('/api/workflow', None), ('/api/emulator', None), ('/api/live/start', {'demo': True}), ('/api/logger/start', {}), ('/api/map-workspace', None)):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, 'Сначала выберите сценарий'):
                self.app.api(path, data)

    def test_default_scenario_is_moved_to_deleted_once_and_can_be_restored(self):
        with TemporaryDirectory() as folder:
            root = Path(folder); data = legacy_storage(root)
            (data/'project.sqlite3').write_bytes(b'')
            app = Application(root)
            overview = app.api('/api/works')
            self.assertEqual([w['name'] for w in overview['works']], ['Тест'])
            self.assertEqual([w['id'] for w in overview['deleted']], ['legacy', 'b'*32])
            self.assertTrue(overview['deleted'][0]['deleted']); self.assertNotIn('deleted', overview['deleted'][1])
            self.assertTrue((data/'project.sqlite3').exists())
            app.api('/api/works/restore', {'id': 'legacy'})
            again = Application(root)
            self.assertEqual([w['name'] for w in again.api('/api/works')['works']], ['Тест', 'Существующая работа'])
            again.api('/api/works/open', {'id': 'legacy'}); self.assertEqual(again.data, data)
            again.api('/api/works/archive', {'id': 'legacy'}); self.assertIsNone(again.work)

    # --- table --------------------------------------------------------------------

    def test_state_of_current_and_recent(self):
        a, b, c = (self.create(n) for n in 'абв')
        self.assertIsNone(self.app.api('/api/works')['recent'])
        self.app.api('/api/works/open', {'id': a}); self.app.api('/api/works/open', {'id': b})
        overview = self.app.api('/api/works'); self.assertEqual((overview['current']['id'], overview['recent']), (b, a))
        restarted = Application(self.root).api('/api/works')
        self.assertEqual((restarted['current'], restarted['recent']), (None, b))
        self.app.api('/api/works/archive', {'id': a}); self.assertIsNone(self.app.api('/api/works')['recent'])

    def test_order_is_saved_and_validated(self):
        a, b, c = (self.create(n) for n in 'абв')
        self.assertEqual(self.names(), ['а', 'б', 'в'])
        self.app.api('/api/works/order', {'ids': [c, a, b]}); self.assertEqual(self.names(), ['в', 'а', 'б'])
        self.assertEqual([w['name'] for w in Works(self.root/'data').list()], ['в', 'а', 'б'])
        for ids in ([a, b], [a, a, b], [a, b, 'x'], None, [a, b, c, c]):
            with self.assertRaises(ValueError): self.app.api('/api/works/order', {'ids': ids})
        self.assertEqual(self.names(), ['в', 'а', 'б'])

    def test_create_validates_name(self):
        self.create('Рейд')
        for name in ('', '   ', 'х'*81, 'рейд'):
            with self.subTest(name=name), self.assertRaises(ValueError): self.create(name)
        self.assertEqual(self.names(), ['Рейд'])

    def test_delete_lists_newest_first_and_restore_resolves_names(self):
        a, b = self.create('Рейд'), self.create('Порт')
        self.app.api('/api/works/archive', {'id': a}); self.app.api('/api/works/archive', {'id': b})
        deleted = self.app.api('/api/works')['deleted']
        self.assertEqual([w['id'] for w in deleted], [b, a]); self.assertGreater(deleted[0]['deleted'], deleted[1]['deleted'])
        self.create('рейд'); self.app.api('/api/works/restore', {'id': a})
        self.assertEqual(self.names(), ['рейд', 'Рейд 2'])
        with self.assertRaises(ValueError): self.app.api('/api/works/open', {'id': b})

    def test_deleting_the_open_scenario_closes_it(self):
        key, _ = self.filled(); self.app.api('/api/works/archive', {'id': key})
        self.assertIsNone(self.app.work); self.assertEqual(self.app.api('/api/works')['current'], None)
        with self.assertRaises(ValueError): self.app.api('/api/state')
        self.app.api('/api/works/restore', {'id': key}); self.app.api('/api/works/open', {'id': key})
        self.assertEqual(len(self.app.workflow.rows()), 1)

    def test_damaged_scenario_does_not_open_halfway(self):
        key = self.create('Целый'); bad = self.create('Битый'); self.app.api('/api/works/open', {'id': key})
        (self.app.works.directory(bad)/'project.sqlite3').write_bytes(b'not a database'*100)
        with self.assertRaises(sqlite3.Error): self.app.api('/api/works/open', {'id': bad})
        self.assertIsNone(self.app.work); self.assertFalse(self.app.api('/api/live')['running'])
        self.app.api('/api/works/open', {'id': key}); self.assertEqual(self.app.work['id'], key)

    # --- duplicate ----------------------------------------------------------------

    def test_duplicate_is_complete_and_independent(self):
        key, recording = self.filled(); source = self.app.workflow.file_path(recording)
        copy = self.app.api('/api/works/duplicate', {'id': key})['id']
        self.app.api('/api/works/duplicate', {'id': key})
        self.assertEqual(self.names(), ['Исходный', 'Исходный копия', 'Исходный копия 2'])
        self.app.api('/api/works/open', {'id': copy})
        self.assertEqual(len(self.app.workflow.rows()), 1)
        self.assertEqual(self.app.api('/api/map-workspace')['routes'][0]['name'], 'Маршрут 1')
        copied = self.app.workflow.file_path(self.app.workflow.recordings()[0])
        self.assertNotEqual(copied, source); self.assertTrue(copied.is_relative_to(self.app.data)); self.assertEqual(copied.read_bytes(), source.read_bytes())
        with self.app.workflow.db() as db: db.execute('DELETE FROM readings')
        self.app.api('/api/works/open', {'id': key}); self.assertEqual(len(self.app.workflow.rows()), 1)

    def test_duplicate_of_the_former_default_leaves_shared_files_out(self):
        with TemporaryDirectory() as folder:
            root = Path(folder); legacy_storage(root); app = Application(root)
            app.api('/api/works/restore', {'id': 'legacy'}); app.api('/api/works/open', {'id': 'legacy'})
            copy = app.api('/api/works/duplicate', {'id': 'legacy'})['id']
            self.assertEqual(sorted(p.name for p in app.works.directory(copy).iterdir()), ['project.sqlite3', 'recordings'])
            app.api('/api/works/open', {'id': copy})

    # --- export and import --------------------------------------------------------

    def test_scenario_description_can_be_edited_and_transferred(self):
        key = self.create('Описание')
        self.app.api('/api/works/update', {'id': key, 'name': 'Описание', 'description': 'Важные сведения'})
        _, data = self.app.works.export(key)
        imported = self.app.works.import_file(io.BytesIO(data))
        self.assertEqual(imported['description'], 'Важные сведения')

    def test_export_rejects_missing_recording_instead_of_omitting_it(self):
        key, recording = self.filled()
        self.app.workflow.file_path(recording).unlink()
        with self.assertRaisesRegex(ValueError, 'Файл записи'):
            self.app.works.export(key)

    def test_client_settings_api_is_scenario_scoped(self):
        first, second = self.create('Первый'), self.create('Второй')
        self.app.api('/api/works/client-settings', {'id':first,'settings':{'rns.instrument.rns.name':'Старый'}})
        self.assertEqual(self.app.api('/api/works/client-settings', query={'id':[first]})['settings'], {'rns.instrument.rns.name':'Старый'})
        self.assertEqual(self.app.api('/api/works/client-settings', query={'id':[second]})['settings'], {})

    def test_active_rns_selection_is_preserved(self):
        key, _ = self.filled()
        with self.app.workflow.db() as db:
            db.execute('INSERT INTO settings VALUES(3,?)', (json.dumps({'id':'system1'}),))
            db.execute('INSERT INTO rns_systems VALUES(?,?)', ('system1', json.dumps(DEFAULT_MODEL)))
        imported = self.app.works.import_file(io.BytesIO(self.app.works.export(key)[1]))
        self.app.api('/api/works/open', {'id': imported['id']})
        self.assertEqual(self.app.active_rns_id(), 'system1')

    def test_export_and_import_keep_the_content(self):
        key, recording = self.filled()
        self.app.works.client_settings(key, {'rns.connection':'{"tolerance":2}', 'rns.instrument.rns.name':'Квиток', 'rns.emulator.route':'[{"lat":60,"lon":27}]'})
        self.app.works.save(self.app.works.get(key)|{'centre_history':[{'lat':58,'lon':26,'last_phase':1}]})
        with self.app.workflow.db() as db: db.execute('INSERT INTO work_options VALUES(?,?)', ('logs', json.dumps({'folder': str(self.root), 'name': ''})))
        with self.app.workflow.db() as db: db.execute('INSERT INTO rns_systems VALUES(?,?)', ('system1', json.dumps(DEFAULT_MODEL)))
        table={'id':'table1','name':'Балтика','file':'corrections.xlsx','delay1':5.5,'delay2':9.8,'imported':'2026-01-01T00:00:00Z','cells':[{'cell':'5730N02000E','lp1':1.2,'lp2':2.3}]}
        with self.app.workflow.db() as db:
            db.execute('INSERT INTO grid_tables VALUES(?,?)',('table1',json.dumps(table)))
            db.execute('INSERT INTO work_options VALUES(?,?)',('grid_table',json.dumps('table1')))
        captures = self.app.data/'captures'; captures.mkdir(exist_ok=True)
        (captures/'20260101T010101Z-1234abcd.jsonl').write_text('capture data', encoding='utf-8')
        work, body = self.app.works.export(key)
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            self.assertEqual(sorted(archive.namelist()), ['captures/20260101T010101Z-1234abcd.jsonl', 'client-settings.json', 'navigation.json', 'project.sqlite3', 'recordings/'+recording['filename'], 'scenario.json'])
            self.assertNotIn(str(self.root).encode(), b''.join(archive.read(n) for n in archive.namelist()))
        with TemporaryDirectory() as folder:
            other = Application(Path(folder)); imported = other.works.import_file(io.BytesIO(body))
            self.assertEqual(imported['name'], 'Исходный'); other.api('/api/works/open', {'id': imported['id']})
            self.assertEqual(imported['centre_history'], [{'lat':58,'lon':26,'last_phase':1}])
            self.assertEqual(other.works.client_settings(imported['id'])['rns.instrument.rns.name'], 'Квиток')
            self.assertEqual(other.works.client_settings(imported['id'])['rns.emulator.route'], '[{"lat":60,"lon":27}]')
            self.assertEqual((other.data/'captures'/'20260101T010101Z-1234abcd.jsonl').read_text(), 'capture data')
            self.assertEqual(len(other.workflow.rows()), 1); self.assertEqual(other.workflow.log_settings()['folder'], '')
            with other.workflow.db() as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM track_raw').fetchone()[0],1)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM track_messages').fetchone()[0],1)
            self.assertEqual(other.api('/api/map-workspace')['points'][0]['name'], 'Точка')
            self.assertEqual([item['id'] for item in other.api('/api/rns-systems')['systems']], ['system1'])
            self.assertEqual(other.workflow.tables()['active'],'table1')
            self.assertEqual(other.workflow.table()['cells'],table['cells'])
            self.assertTrue(other.workflow.file_path(other.workflow.recordings()[0]).read_bytes())
            self.assertEqual(other.works.import_file(io.BytesIO(body))['name'], 'Исходный 2')

    def test_scenario_that_was_never_opened_can_be_copied_and_exported(self):
        key = self.create('Новый')
        copy = self.app.api('/api/works/duplicate', {'id': key})['id']
        imported = self.app.works.import_file(io.BytesIO(self.app.works.export(key)[1]))['id']
        self.assertEqual(self.names(), ['Новый', 'Новый копия', 'Новый 2'])
        fresh = self.app.api('/api/works/open', {'id': key})
        for other in (copy, imported):
            opened = self.app.api('/api/works/open', {'id': other})
            self.assertEqual(opened['model'], fresh['model'])
            self.assertEqual(len(self.app.workflow.phases()), 1)

    def test_import_rejects_foreign_and_damaged_files(self):
        key, recording = self.filled(); good = self.app.works.export(key)[1]
        with zipfile.ZipFile(io.BytesIO(good)) as archive: members = {n: archive.read(n) for n in archive.namelist()}

        def pack(changes=None, drop=()):
            out = io.BytesIO()
            with zipfile.ZipFile(out, 'w') as archive:
                for name, body in (members | (changes or {})).items():
                    if name not in drop: archive.writestr(name, body)
            return out.getvalue()

        def database(sql, *args):
            with TemporaryDirectory() as folder:
                path = Path(folder)/'x.sqlite3'; path.write_bytes(members['project.sqlite3'])
                db = sqlite3.connect(path); db.execute(sql, args); db.commit(); db.close()
                return path.read_bytes()

        manifest = json.loads(members['scenario.json'])
        cases = {
            'not zip': b'plain text', 'empty': b'', 'truncated': good[:len(good)//2],
            'no manifest': pack(drop=('scenario.json',)), 'no database': pack(drop=('project.sqlite3',)),
            'other format': pack({'scenario.json': json.dumps(manifest | {'format': 'x'})}), 'list manifest': pack({'scenario.json': '[]'}),
            'bad centre': pack({'scenario.json': json.dumps(manifest | {'lat': 1000})}), 'nan centre': pack({'scenario.json': json.dumps(manifest).replace('59.029', 'NaN')}),
            'traversal': pack({'../evil.csv': 'x'}), 'absolute': pack({'/evil.csv': 'x'}), 'nested traversal': pack({'recordings/../../evil.csv': 'x'}),
            'unknown member': pack({'run.exe': 'x'}), 'bad recording name': pack({'recordings/..csv/x': 'x'}),
            'broken database': pack({'project.sqlite3': b'garbage'*500}),
            'bad row': pack({'project.sqlite3': database('UPDATE readings SET body=?', '[1]')}),
            'nan row': pack({'project.sqlite3': database('UPDATE readings SET body=?', '{"lp1":NaN}')}),
            'bad recording': pack({'project.sqlite3': database('UPDATE recordings SET body=?', json.dumps({'id': 'x', 'filename': '../../x.csv'}))}),
            'bad model': pack({'project.sqlite3': database('INSERT INTO settings VALUES(1,?)', '{"speed":"x"}')}),
            'bad navigation': pack({'navigation.json': '{"routes":1}'}),
        }
        before = self.names(), sorted(p.name for p in (self.root/'data'/'works').iterdir())
        for name, body in cases.items():
            with self.subTest(name), self.assertRaisesRegex(scenarios.ScenarioFileError, 'Файл сценария'): self.app.works.import_file(io.BytesIO(body))
        self.assertEqual((self.names(), sorted(p.name for p in (self.root/'data'/'works').iterdir())), before)
        self.assertFalse(list(self.root.rglob('evil*')))
        # A stored path from another computer must never be read.
        secret = self.root/'secret.csv'; secret.write_text('secret')
        row = json.dumps(json.loads(sqlite3_row(members['project.sqlite3'])) | {'path': str(secret)})
        imported = self.app.works.import_file(io.BytesIO(pack({'project.sqlite3': database('UPDATE recordings SET body=?', row)})))
        self.app.api('/api/works/open', {'id': imported['id']})
        self.assertNotIn('secret', self.app.workflow.file_path(self.app.workflow.recordings()[0]).read_text('utf-8-sig'))

    def test_import_limits(self):
        key, _ = self.filled(); body = self.app.works.export(key)[1]
        with unittest.mock.patch.object(scenarios, 'MAX_UNPACKED', 10), self.assertRaisesRegex(ValueError, 'слишком большой'): self.app.works.import_file(io.BytesIO(body))
        with unittest.mock.patch.object(scenarios, 'MAX_MEMBERS', 1), self.assertRaisesRegex(ValueError, 'слишком большой'): self.app.works.import_file(io.BytesIO(body))

    # --- HTTP ---------------------------------------------------------------------

    def test_http_flow(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler_for(self.app)); thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        base = f'http://127.0.0.1:{server.server_port}'

        def request(path, data=None, kind='application/json', headers=None):
            body = data if isinstance(data, bytes) or data is None else json.dumps(data).encode()
            req = urllib.request.Request(base+path, body, headers={'Origin': base, 'Content-Type': kind} | (headers or {}))
            try:
                with urllib.request.urlopen(req, timeout=10) as response: return response.status, response.read(), response.headers
            except urllib.error.HTTPError as error: return error.code, error.read(), error.headers
        try:
            self.assertEqual(request('/api/state')[0], 400); self.assertEqual(request('/api/recording/download?id=x')[0], 400)
            self.assertEqual(request('/api/chart/x/1/1/1')[0], 400); self.assertEqual(request('/api/charts/import', b'x', 'application/octet-stream')[0], 400)
            self.assertEqual(request('/api/live/stop', {})[0], 200)
            self.assertEqual(request('/api/workflow', headers={'X-Work-Id': 'x'})[0], 409)
            key, _ = self.filled('Рейд «Северный»')
            status, body, headers = request('/api/works/export?id='+key)
            self.assertEqual((status, headers['Content-Type']), (200, 'application/zip')); self.assertIn(urllib.parse.quote('Рейд «Северный».zip', safe=''), headers['Content-Disposition'])
            self.assertEqual(request('/api/works/export?id=missing')[0], 400)
            status, reply, _ = request('/api/works/import?name=x', body, 'application/octet-stream', {'X-Work-Id': 'old'}); self.assertEqual(status, 200)
            overview = json.loads(reply); self.assertEqual([w['name'] for w in overview['works']], ['Рейд «Северный»', 'Рейд «Северный» 2']); self.assertEqual(overview['id'], overview['works'][1]['id'])
            status, reply, _ = request('/api/works/import', b'garbage', 'application/octet-stream'); self.assertEqual(status, 400); self.assertIn('Файл сценария', json.loads(reply)['error'])
            self.assertEqual(request('/api/works/import', body)[0], 400)
            self.assertEqual(request('/api/works/import', body, 'application/octet-stream', {'Origin': 'https://example.invalid'})[0], 403)
        finally:
            server.shutdown(); server.server_close(); thread.join()


def sqlite3_row(body):
    with TemporaryDirectory() as folder:
        path = Path(folder)/'x.sqlite3'; path.write_bytes(body)
        db = sqlite3.connect(path); row = db.execute('SELECT body FROM recordings').fetchone()[0]; db.close()
        return row


if __name__ == '__main__':
    unittest.main()
