"""Loopback adapter for the browser prototype; reusable by a desktop shell."""
import argparse
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
from pathlib import Path
import sqlite3
import threading
import time
from tempfile import TemporaryFile
from urllib.parse import quote, urlsplit, parse_qs
import uuid
import webbrowser
from .core import Sample, parse_report, analyze, route
from .geometry import SK42_GEODESIC, DEFAULT_MODEL, validate_model
from .live import Capture
from .coordinates import Coordinates, CRS
from . import scenarios, processing
from .workflow import vector, now
from .navigation import Navigation
from .navworkspace import MapWorkspace
from .workflow import Works, Workflow, Grid, fingerprint
from .emulator import Emulator

ROOT = Path(__file__).resolve().parent.parent
# Requests that make sense before a scenario is chosen.
WITHOUT_WORK = {'/api/works/demo', '/api/runtime', '/api/works', '/api/works/create', '/api/works/update', '/api/works/open', '/api/works/archive', '/api/works/restore', '/api/works/order', '/api/works/duplicate', '/api/works/client-settings', '/api/live', '/api/live/stop', '/api/ports'}
NO_WORK = 'Сначала выберите сценарий.'


class Application:
    def __init__(self, root=ROOT, default_log_folder=None):
        self.root = root
        self.default_log_folder = Path(default_log_folder) if default_log_folder else None
        self.storage = root/'data'
        self.storage.mkdir(exist_ok=True)
        self.works = Works(self.storage)
        self.lock = threading.RLock()
        self._idle()

    def _idle(self):
        """No scenario is open: nothing can be received or recorded."""
        self.work = self.data = self.navigation = self.workflow = self.emulator = None
        self.datasets = {}
        self.capture = Capture(self.storage/'captures')

    def _load(self, work):
        self.work = work
        self.data = self.works.directory(work['id'])
        self.datasets = {}
        self.navigation = Navigation(self.data, self.storage)
        self.capture = Capture(self.data/'captures')
        with self.db() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('CREATE TABLE IF NOT EXISTS points (id TEXT PRIMARY KEY, body TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, body TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS rns_systems (id TEXT PRIMARY KEY, body TEXT NOT NULL)')
        self.workflow = Workflow(self.data, self.work, self.model(), self.default_log_folder)
        self.configure_capture()
        self.emulator = Emulator(self.capture, self.model)
        for point in self.points():self.workflow.import_point(point,historical=True)

    def recording(self):
        return bool(self.workflow and self.workflow.active) or bool(self.capture.state['recording'])

    def start_track_emulator(self):
        """Start or resume an already connected emulator without changing real receivers."""
        if not self.capture.state.get('emulator'):
            return
        status = self.emulator.snapshot()['status']
        if status == 'running':
            return
        if status == 'paused':
            self.emulator.command('resume')
        elif status in ('ready', 'finished', 'error') and hasattr(self.emulator, 'config'):
            self.emulator.start(self.emulator.config)
        else:
            raise ValueError('Подключите эмулятор перед записью трека.')

    def stop_reception(self):
        if self.emulator: self.emulator.stop()
        self.capture.stop()

    def close(self):
        """Finish everything before the process ends."""
        self.stop_reception()
        if self.workflow:
            if self.workflow.grid_capture:self.workflow.end_grid_capture()
            elif self.workflow.active:self.workflow.command('stop')

    def configure_capture(self):
        self.capture.on_sample = self.measurement
        self.capture.on_raw = lambda role,line,received,valid: self.workflow.write_raw_message(role,line,received,valid)
        self.capture.corrector = lambda row: self.workflow.correct(row, self.capture.config['model'])
        self.capture.autonomous = lambda a,b,near=None: self.workflow.autonomous(a,b,self.capture.config['model'],near)
        self.capture.raw_active = lambda: False

    def measurement(self, row):
        with self.workflow.lock:
            logger=self.workflow.status()
            saved=self.workflow.write(row,model=self.capture.config.get('model')) if not self.workflow.grid_capture or row.get('delta1') is not None else False
            if saved and self.workflow.grid_capture:
                try:self.workflow.observe_grid(row,self.model())
                except ValueError as error:self.workflow.grid_status=str(error)
        if saved and row.get('gnss_lat') is not None:
            self.navigation.fix({'lat':row['gnss_lat'],'lon':row['gnss_lon'],'time':row['source_time']}, logger.get('id',''),row.get('demo',False),'gnss',logger.get('segment',1))
        if saved and row.get('receiver_lat') is not None and row.get('receiver_lon') is not None:
            self.navigation.fix({'lat':row['receiver_lat'],'lon':row['receiver_lon'],'time':row['source_time']}, logger.get('id',''),row.get('demo',False),'rns',logger.get('segment',1))

    def _recording_fallback_loop(self, workflow, capture, recording):
        """Keep real-time logging on cadence when paired receiver events stop."""
        started=time.monotonic()
        while self.workflow is workflow:
            with workflow.lock:
                active=workflow.active
                if not active or active['id']!=recording:return
                status=active['status'];interval=active['interval'];last=workflow.last_write
            if status=='paused':
                started=time.monotonic();time.sleep(.1);continue
            due=(last if last is not None else started)+interval+.2
            if status=='recording' and time.monotonic()>=due:
                try:
                    row=capture.recording_fallback()
                    with workflow.lock:
                        active=workflow.active
                        if active and active['id']==recording and active['status']=='recording' and (workflow.last_write is None or time.monotonic()-workflow.last_write>=interval):
                            self.measurement(row)
                except Exception:
                    logging.exception('Не удалось записать очередную точку трека')
                    started=time.monotonic()
            time.sleep(.1)

    def open_work(self, key):
        work=self.works.get(key)
        if work.get('archived'):raise ValueError('Сценарий удалён. Восстановите его в списке удалённых.')
        if self.work and key==self.work['id']:return self.api('/api/state')
        if self.recording():raise ValueError('Остановите запись перед сменой сценария.')
        self.stop_reception()
        try:
            self._load(work)
            if work.get('demo_template'):
                from .demo import add_correction_grid
                add_correction_grid(self)
            result=self.api('/api/state')
        except Exception:
            # A damaged scenario must not leave half of its state behind.
            self._idle();raise
        self.work=self.works.opened(key);self.workflow.work=self.work
        return result|{'work':self.work}

    def db(self):
        return sqlite3.connect(self.data/'project.sqlite3')

    def model(self):
        with self.db() as db:
            row = db.execute('SELECT body FROM settings WHERE id=1').fetchone()
        stored=json.loads(row[0]) if row else {}
        return json.loads(json.dumps(DEFAULT_MODEL))|stored|{'crs':CRS,'ellipsoid':'krasovsky'}

    def active_rns_id(self):
        with self.db() as db:
            row=db.execute('SELECT body FROM settings WHERE id=3').fetchone()
            if row:return json.loads(row[0]).get('id')
            return 'current' if db.execute("SELECT 1 FROM rns_systems WHERE id='current'").fetchone() else None

    def require_rns(self):
        key = self.active_rns_id()
        with self.db() as db:
            exists = key and db.execute('SELECT 1 FROM rns_systems WHERE id=?', (key,)).fetchone()
        if not exists:
            raise ValueError('Выберите текущую РНС в Настройках → РНС.')

    def activate_rns(self, key):
        if self.capture.state['running'] or self.capture.state['recording'] or self.workflow.active:
            raise ValueError('Остановите запись и приём перед сменой расчётной РНС.')
        with self.db() as db:
            row=db.execute('SELECT body FROM rns_systems WHERE id=?',(key,)).fetchone()
        if not row:raise ValueError('Система РНС не найдена.')
        previous=self.active_rns_id()
        if previous==key:return {'id':key,'model':self.model()}
        if previous:
            with self.db() as db:
                old=db.execute('SELECT body FROM rns_systems WHERE id=?',(previous,)).fetchone()
                if old:
                    meta={k:v for k,v in json.loads(old[0]).items() if k.startswith('_')}
                    db.execute('UPDATE rns_systems SET body=? WHERE id=?',(json.dumps(self.model()|meta,ensure_ascii=False),previous))
        model={k:v for k,v in json.loads(row[0]).items() if not k.startswith('_')}
        current=self.model()
        for field in ('gnss_datum','rns_datum','rns2_datum'):
            if field in current:model[field]=current[field]
        self.api('/api/model',{'model':model})
        with self.db() as db:
            db.execute('INSERT INTO settings VALUES (3,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',(json.dumps({'id':key}),))
        return {'id':key,'model':self.model()}

    def points(self, include_deleted=False):
        with self.db() as db:
            rows = [json.loads(row[0]) for row in db.execute('SELECT body FROM points ORDER BY rowid')]
        return rows if include_deleted else [p for p in rows if not p.get('deleted')]

    def store(self, point):
        with self.db() as db:
            db.execute('INSERT INTO points VALUES (?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',
                       (point['id'], json.dumps(point, ensure_ascii=False, allow_nan=False)))

    def save_point(self, name, stage, samples, model, demo=False, source='COM'):
        name = str(name).strip()
        if not name:
            raise ValueError('Укажите название точки.')
        if stage not in ('calibration', 'verification'):
            raise ValueError('Выберите этап прохода.')
        if any(p['name'] == name and p['stage'] == stage for p in self.points()):
            raise ValueError('Точка с таким названием уже есть на этом этапе. Укажите другое название.')
        stats = analyze(samples, model)
        if not stats['count']:
            raise ValueError('В интервале нет совместных измерений ГНСС и РНС.')
        point = {'id': uuid.uuid4().hex, 'name': name, 'stage': stage, 'model': model,
                 'samples': [asdict(s) for s in samples], 'stats': {k: v for k, v in stats.items() if k != 'rows'},
                 'demo': demo, 'source': source}
        self.store(point)
        self.workflow.import_point(point)
        return self.brief(point)

    @staticmethod
    def brief(point):
        return {k: v for k, v in point.items() if k != 'samples'}

    def api(self, path, data=None, query=None):
        query = query or {}
        readable = {'/api/runtime', '/api/map-workspace', '/api/state', '/api/files', '/api/point', '/api/export', '/api/ports', '/api/live', '/api/live/config', '/api/navigation', '/api/works', '/api/works/client-settings', '/api/workflow', '/api/readings', '/api/track/rows', '/api/grid', '/api/grid/fit', '/api/grid/tables', '/api/recordings', '/api/log/settings', '/api/emulator', '/api/rns-systems'} | processing.READABLE
        if data is None and path not in readable:
            raise ValueError('Для этой операции нужен POST-запрос.')
        if self.work is None and path not in WITHOUT_WORK:
            raise ValueError(NO_WORK)
        if path in ('/api/logger/start', '/api/record/start', '/api/emulator/prepare', '/api/emulator/start') or (path == '/api/grid/mode' and data.get('mode') == 'calculate'):
            self.require_rns()
        if path == '/api/runtime':
            return {'api_version':2,'storage':str(self.storage.resolve())}
        if path == '/api/works':
            return self.works.overview(self.work)
        if path == '/api/works/client-settings':
            key=str(data.get('id') if data is not None else query.get('id',[''])[0])
            return {'settings':self.works.client_settings(key,data.get('settings') if data is not None else None)}
        if path == '/api/works/demo':
            from .demo import create
            with self.lock:
                key=create(self)
            return self.works.overview(self.work)|{'id':key}
        if path == '/api/works/create':
            key=self.works.create(data)['id']
            return self.works.overview(self.work)|{'id':key}
        if path == '/api/works/update':
            work=self.works.get(str(data['id'])); name=str(data.get('name','')).strip(); description=str(data.get('description',''))
            if not name or len(name)>80 or len(description)>2000:raise ValueError('Проверьте название и описание сценария.')
            if self.works.free_name(name,work['id'])!=name:raise ValueError('Сценарий с таким названием уже существует.')
            work=self.works.save(work|{'name':name,'description':description})
            if self.work and self.work['id']==work['id']:self.work=work
            return self.works.overview(self.work)|{'id':work['id']}
        if path == '/api/works/duplicate':
            key=self.works.duplicate(str(data['id']))['id']
            return self.works.overview(self.work)|{'id':key}
        if path == '/api/works/order':
            self.works.reorder(data.get('ids'))
            return self.works.overview(self.work)
        if path == '/api/works/open':
            return self.open_work(str(data['id']))
        if path == '/api/works/archive':
            key=str(data['id'])
            if self.work and key==self.work['id']:
                if self.recording():raise ValueError('Остановите запись перед удалением сценария.')
                self.stop_reception()
                self.works.archive(key)
                self._idle()
            else:self.works.archive(key)
            return self.works.overview(self.work)
        if path == '/api/works/restore':
            key=self.works.archive(str(data['id']),False)['id']
            return self.works.overview(self.work)|{'id':key}
        if path == '/api/work/centre':
            if self.capture.state['running'] or self.workflow.active or self.capture.state['recording']:raise ValueError('Остановите запись и приём перед изменением центра сетки.')
            before={k:self.work.get(k) for k in ('lat','lon','lat_step','lon_step','radius','crs')}
            self.work=self.works.set_centre(self.work['id'],data|{'_previous_phase':self.workflow.phase()['id']})
            self.workflow.work=self.work;self.workflow.grid=Grid(self.work)
            after={k:self.work.get(k) for k in ('lat','lon','lat_step','lon_step','radius','crs')}
            # Squares of the previous geometry stay readable under their own phase; a new
            # phase starts an empty layer so sizes are never mixed inside one layer.
            moved=before['lat']!=after['lat'] or before['lon']!=after['lon'] or before['crs']!=after['crs']
            resized=before['lat_step']!=after['lat_step'] or before['lon_step']!=after['lon_step'] or before['radius']!=after['radius']
            if moved or resized:
                # The phase is named after what actually changed: both can change at once,
                # and the step is what renames every square in the layer.
                changes=[]
                if moved:changes.append(f"центр {after['lat']:g} / {after['lon']:g}")
                if resized:changes.append(f"квадрат {after['lat_step']*60:g}' на {after['lon_step']*60:g}', радиус {after['radius']/1000:g} км")
                self.workflow.phase_create(self.workflow.phase()|{'name':'Район сетки: '+', '.join(changes)},self.model())
            return self.api('/api/state')
        if path == '/api/workflow':
            return {'work':self.work,'logger':self.workflow.status(),'recordings':self.workflow.recordings(),'phases':self.workflow.phases(),'options':self.workflow.options()}
        if path == '/api/log/settings':
            if data is not None and self.workflow.active:raise ValueError('Остановите запись перед сменой папки логов.')
            settings=self.workflow.log_settings(data)
            root=Path(settings['folder']) if settings['folder'] else self.workflow.default_log_folder
            return settings|{'effective_folder':str(root/settings['name'] if settings['name'] else root)}
        if path == '/api/recordings':
            return {'recordings':self.workflow.recordings()}
        if path == '/api/logger/start':
            if self.capture.state['recording']:raise ValueError('Завершите отдельную калибровочную точку перед записью файла.')
            if not self.capture.state['running']:raise ValueError('Сначала подключите приёмник или включите деморежим.')
            connection=dict(self.capture.config)
            if self.capture.state.get('emulator'):connection['emulator_parameters']=self.emulator.snapshot()
            result = self.workflow.start(data|{'connection':connection,'raw_only':True},self.model(),self.capture.state['demo'])
            if data.get('auto_emulator'):
                try:
                    self.start_track_emulator()
                except Exception:
                    self.workflow.command('stop')
                    raise
            if not self.capture.state.get('gnss_emulated') and not self.capture.state.get('demo'):
                threading.Thread(target=self._recording_fallback_loop,args=(self.workflow,self.capture,result['id']),daemon=True).start()
            return result
        if path in ('/api/logger/pause','/api/logger/resume','/api/logger/stop'):
            if self.workflow.grid_capture:
                if path!='/api/logger/stop':raise ValueError('Во время расчёта квадратов используйте переключатель режима.')
                return self.workflow.end_grid_capture()
            action = path.rsplit('/',1)[-1]
            result = self.workflow.command(action)
            return result
        if path == '/api/logger/interval':
            return self.workflow.set_interval(data.get('interval'))
        if path == '/api/track/settings':
            return self.workflow.track_settings(data)
        if path == '/api/track/import':
            from .track_excel import parse_track
            metadata,rows=parse_track(data.get('content',''))
            name=str(data.get('name','Импортированный трек')).strip()[:80] or 'Импортированный трек'
            supplied=metadata.get('model')
            if supplied is not None and not isinstance(supplied,dict):raise ValueError('Некорректная модель РНС в файле.')
            model=validate_model(supplied) if supplied else self.model()
            if 'wgs84' in (metadata.get('datum'),metadata.get('gnss_datum'),metadata.get('rns_datum')):
                converter=Coordinates(model)
                for row in rows:
                    for prefix in ('gnss','receiver','rns2'):
                        datum=metadata.get('gnss_datum' if prefix=='gnss' else 'rns_datum',metadata.get('datum','sk42'))
                        if datum!='wgs84':continue
                        lat,lon=row.get(prefix+'_lat'),row.get(prefix+'_lon')
                        if (lat is None)!=(lon is None):raise ValueError('Для преобразования WGS-84 нужны обе координаты точки.')
                        if lat is not None and lon is not None:
                            point=converter.convert(lat,lon,inverse=True);row[prefix+'_lat']=point['lat'];row[prefix+'_lon']=point['lon']
            with self.lock:
                record=self.workflow.import_track(name,rows,model,not bool(supplied))
                try:
                    store=MapWorkspace(self.data);document=store.read();path_id=uuid.uuid4().hex
                    document['paths'].append({'id':path_id,'session':record['id'],'name':name,'description':metadata.get('description',''),'layer':'base','visible':True,'deleted':False})
                    store.save(document)
                except BaseException:
                    with self.workflow.db() as db:
                        for table in ('track_raw','readings','recordings'):db.execute('DELETE FROM '+table+' WHERE '+('id' if table=='recordings' else 'recording')+'=?',(record['id'],))
                    self.workflow.file_path(record).unlink(missing_ok=True)
                    raise
            return {'id':path_id,'session':record['id'],'count':len(rows),'model_missing':not bool(supplied)}
        if path == '/api/track/rows':
            return self.workflow.track_rows(query.get('session',[''])[0],max(0,int(query.get('after',['0'])[0])),datum=query.get('datum',['sk42'])[0])
        if path == '/api/readings':
            rows=self.workflow.rows({'recordings':query.get('recording',[]),'points':query.get('point',[]),'start':query.get('start',[''])[0],'end':query.get('end',[''])[0]})
            page=max(0,int(query.get('page',['0'])[0]));size=100
            return {'rows':rows[page*size:(page+1)*size],'total':len(rows),'page':page}
        if path.startswith('/api/processing/'):
            return processing.api(self, path, data)
        if path == '/api/analysis':
            return self.workflow.summary(data)
        if path == '/api/phase':
            with self.capture.lock:
                if self.capture.state['recording']:raise ValueError('Завершите измерительную точку.')
                return self.workflow.phase_create(data,self.model())
        if path == '/api/geometry/uncertainty':
            from .uncertainty import calculate
            self.require_rns()
            return calculate(self.model(),data['lat'],data['lon'],data.get('sigma',.1))
        if path == '/api/grid/cell':
            key=data.get('cell')
            if not key:
                point=Coordinates(self.model()).convert(data['lat'],data['lon'],inverse=True) if data.get('map_coordinates') else data
                key=self.workflow.grid.key(point['lat'],point['lon'])
            return self.workflow.cell_preview(str(key))
        if path == '/api/grid/cell/save':
            return self.workflow.cell_save(data)
        if path == '/api/grid':
            with self.workflow.lock:
                return {'cells':self.workflow.cells(),'work':self.work,'phase':self.workflow.phase(),
                        'options':self.workflow.options(),'model_delays':[self.model()['delay1'],self.model()['delay2']]}|self.workflow.tables()
        if path == '/api/grid/tables':
            return self.workflow.tables(active=(data or {}).get('active') if data and 'active' in data else None)
        if path == '/api/grid/import':
            return self.workflow.table_import(data)
        if path == '/api/grid/remove':
            return self.workflow.table_remove(data)
        if path == '/api/grid/export':
            delays=[data['delay1'],data['delay2']] if data.get('delay1') is not None and data.get('delay2') is not None else None
            name,content=self.workflow.table_export(data.get('name'),delays,effective=bool(data.get('effective')))
            return {'name':name,'content':content}
        if path == '/api/grid/fit':
            return self.workflow.fit_area()
        if path == '/api/grid/build':
            if self.workflow.grid_capture:raise ValueError('Остановите расчёт квадратов перед обработкой прежних записей.')
            return self.workflow.build(data,self.model())
        if path == '/api/grid/approve':
            if self.workflow.grid_capture:raise ValueError('Остановите расчёт квадратов перед изменением утверждённых значений.')
            return {'cells':self.workflow.approve(data)}
        if path == '/api/grid/options':
            return self.workflow.options(data)
        if path == '/api/grid/mode':
            mode=data.get('mode')
            if mode not in ('off','calculate','apply'):raise ValueError('Выберите режим поправок.')
            if mode!='calculate':self.workflow.end_grid_capture()
            if mode=='calculate':
                if not self.capture.state['running'] or (not self.capture.state['demo'] and not all(self.capture.state.get('ports',{}).get(k) for k in ('gnss','rns'))):raise ValueError('Для расчёта квадратов подключите ГНСС и РНС.')
                self.workflow.grid.xy(self.work['lat'],self.work['lon'])
                if not self.workflow.grid_capture:self.workflow.begin_grid_capture(self.model(),self.capture.state['demo'])
            else:self.workflow.options({'apply':mode=='apply','position_source':data.get('position_source','gnss')})
            return {'options':self.workflow.options(),'logger':self.workflow.status()}
        if path == '/api/map/convert':
            coords=Coordinates(self.model())
            if data.get('vector'):
                a,b=data['vector']
                if data.get('map_coordinates'):a,b=[coords.convert(p['lat'],p['lon'],inverse=True) for p in (a,b)]
                return vector(a['lat'],a['lon'],b['lat'],b['lon'])
            if len(data.get('points',[]))>10000:raise ValueError('Слишком много координат.')
            return {'points':[coords.convert(p['lat'],p['lon'],inverse=data.get('direction')=='to-sk42') for p in data.get('points',[])]}
        if path == '/api/grid/view':
            coords=Coordinates(self.model())
            pos=coords.convert(data['lat'],data['lon'],inverse=True) if data.get('map_coordinates') else data
            lat,lon=float(pos['lat']),float(pos['lon'])
            grid=self.workflow.grid;half=min(10,max(1,int(data.get("half",5))))
            from .grid_editor import sea_mask
            mask=sea_mask(str(ROOT/'web'/'world-land-10m.geojson'))
            cells=self.workflow.cells();layer=self.workflow.edit_layer();result=[]
            table_selected=self.workflow.table() is not None
            keys=[cell['cell'] for cell in cells] if table_selected else grid.window(lat,lon,half)
            for key in keys:
                centre=grid.centre(key)
                if not table_selected and SK42_GEODESIC.Inverse(self.work['lat'],self.work['lon'],*centre)['s12']>grid.radius+grid.span(key)/2:continue
                polygon=[[p['lat'],p['lon']] for p in (coords.convert(*v) for v in grid.polygon(key))]
                if not table_selected and not mask.has_water(min(p[1] for p in polygon),min(p[0] for p in polygon),max(p[1] for p in polygon),max(p[0] for p in polygon)):continue
                preview=self.workflow.cell_preview(key,cells=cells,layer=layer)
                if all(value is None for value in preview['values'].values()):continue
                result.append(preview|{'polygon':polygon})
            return {'cells':result,'lat_step':grid.lat_step,'lon_step':grid.lon_step,
                    'radius':grid.radius,'current':grid.label((grid.indices(lat,lon)[0]+1)*grid.lat_step,grid.indices(lat,lon)[1]*grid.lon_step)}
        if path == '/api/state':
            points = self.points()
            return {'work':self.work,'model': self.model(), 'active_rns_id': self.active_rns_id(), 'points': [self.brief(p) for p in points], 'route': route(points)}
        if path == '/api/rns-systems':
            with self.db() as db:
                rows = db.execute('SELECT id, body FROM rns_systems ORDER BY rowid').fetchall()
            systems = []
            for index, (key, body) in enumerate(rows):
                stored = json.loads(body)
                systems.append({'id': key, 'model': self.model() if self.active_rns_id() == key else {k: v for k, v in stored.items() if not k.startswith('_')},
                                'active': key == self.active_rns_id(),
                                'visible': stored.get('_visible', True), 'layer': stored.get('_layer', 'base'),
                                'order': stored.get('_order', index)})
            return {'systems': sorted(systems, key=lambda item: item['order'])}
        if path == '/api/rns-systems/activate':
            return self.activate_rns(str(data.get('id') or ''))
        if path == '/api/rns-systems/display':
            items = data.get('systems')
            if not isinstance(items, list):
                raise ValueError('Неверный список систем РНС.')
            with self.db() as db:
                for index, item in enumerate(items):
                    row = db.execute('SELECT body FROM rns_systems WHERE id=?', (item['id'],)).fetchone()
                    if not row: raise ValueError('Система РНС не найдена.')
                    model = json.loads(row[0])
                    model.update({'_visible': bool(item.get('visible', True)), '_layer': str(item.get('layer', 'base')), '_order': index})
                    db.execute('UPDATE rns_systems SET body=? WHERE id=?', (json.dumps(model, ensure_ascii=False, allow_nan=False), item['id']))
            return {'ok': True}
        if path == '/api/rns-systems/save':
            key = str(data.get('id') or uuid.uuid4().hex)
            model = validate_model(data['model'])
            Coordinates(model)
            active=self.active_rns_id()
            if not active and (self.capture.state['running'] or self.workflow.active):raise ValueError('Остановите запись и приём перед выбором расчётной РНС.')
            if key == active:
                current=self.model()
                for field in ('gnss_datum','rns_datum','rns2_datum'):
                    if field in current:model[field]=current[field]
                self.api('/api/model', {'model': model})
            with self.db() as db:
                row = db.execute('SELECT body FROM rns_systems WHERE id=?', (key,)).fetchone()
                if row:
                    previous = json.loads(row[0])
                    model.update({k: previous[k] for k in ('_visible', '_layer', '_order') if k in previous})
                db.execute('INSERT INTO rns_systems VALUES (?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body', (key, json.dumps(model, ensure_ascii=False, allow_nan=False)))
            if not active:self.activate_rns(key)
            return {'id': key, 'model': model, 'active': self.active_rns_id()==key}
        if path == '/api/rns-systems/delete':
            key = str(data['id'])
            if key==self.active_rns_id() and (self.capture.state['running'] or self.workflow.active):raise ValueError('Остановите запись и приём перед удалением расчётной РНС.')
            active=key==self.active_rns_id()
            with self.db() as db:
                db.execute('DELETE FROM rns_systems WHERE id=?', (key,))
                if active:db.execute('INSERT INTO settings VALUES (3,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',(json.dumps({'id':None}),))
            return {'ok': True}
        if path == '/api/model':
            model = validate_model(data['model'])
            Coordinates(model)
            previous=self.model()
            if model==previous:return {'model':model}
            if self.capture.state['running'] or self.capture.state['recording'] or self.workflow.active:
                raise ValueError('Остановите запись и приём перед изменением расчётных настроек.')
            with self.db() as db:
                db.execute('INSERT INTO settings VALUES (1,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',
                           (json.dumps(model, allow_nan=False),))
            if fingerprint(model)!=fingerprint(previous):
                current=self.workflow.phase()
                self.workflow.phase_create({**current,'delay1':model['delay1'],'delay2':model['delay2'],'common1':0.,'common2':0.,'name':'Новая расчётная модель'},model)
            return {'model': model}
        if path == '/api/files':
            return {'files': sorted(str(p.relative_to(self.root/'raw')) for p in (self.root/'raw').rglob('*')
                                    if p.suffix.lower() in ('.txt', '.log'))}
        if path == '/api/import':
            if data.get('path'):
                base = (self.root/'raw').resolve(); target = (base/data['path']).resolve()
                if not target.is_relative_to(base) or target.suffix.lower() not in ('.txt', '.log'):
                    raise ValueError('Выберите текстовый лог внутри raw.')
                if target.stat().st_size > 30*1024*1024:
                    raise ValueError('Выберите лог размером до 30 МБ.')
                content = target.read_bytes()
                try:
                    text = content.decode('utf-8-sig')
                except UnicodeDecodeError:
                    text = content.decode('cp1251')
                source = data['path']
            else:
                text, source = data.get('text', ''), data.get('name', 'Лог')
            samples, warnings = parse_report(text)
            if not samples:
                raise ValueError('Совместные измерения не найдены. Нужен отчёт со строками KVITOK и BRIZ.')
            key = uuid.uuid4().hex
            model = self.model()
            self.datasets[key] = (samples, source, model)
            return {'id': key, 'source': source, 'result': analyze(samples, model), 'warnings': warnings[:10]}
        if path == '/api/interval':
            samples, _, model = self.datasets[data['id']]
            return analyze(samples, model, data.get('start', ''), data.get('end', ''))
        if path == '/api/save-import':
            samples, source, model = self.datasets[data['id']]
            result = analyze(samples, model, data.get('start', ''), data.get('end', ''))
            selected = [Sample(**{k: row[k] for k in ('time', 'lat', 'lon', 'lp1', 'lp2')}) for row in result['rows']]
            return self.save_point(data['name'], data['stage'], selected, model, source=source)
        if path == '/api/point':
            point = next((p for p in self.points() if p['id'] == query.get('id', [''])[0]), None)
            if point is None:
                raise ValueError('Точка не найдена.')
            return {'point': self.brief(point),
                    'result': analyze([Sample(**s) for s in point['samples']], point['model'])}
        if path in ('/api/remove', '/api/undo'):
            point = next((p for p in self.points(True) if p['id'] == data['id']), None)
            if point is None:
                raise ValueError('Точка не найдена.')
            point['deleted'] = path == '/api/remove'
            self.store(point)
            return {'id': point['id']}
        if path == '/api/export':
            return {'version': 1, 'model': self.model(), 'points': self.points()}
        if path == '/api/ports':
            from .serial_transport import available_ports
            return available_ports()
        if path == '/api/emulator':
            return self.emulator.snapshot()
        if path == '/api/emulator/prepare':
            if self.workflow.active or self.capture.state.get('recording'):
                raise ValueError('Остановите запись перед подключением эмулятора.')
            return self.emulator.prepare(data)
        if path == '/api/emulator/start':
            if self.workflow.active or self.capture.state.get('recording'):
                raise ValueError('Остановите запись перед запуском эмулятора.')
            return self.emulator.start(data)
        if path == '/api/emulator/config':
            result=self.emulator.update(data)
            if self.workflow.active:self.workflow.write_raw_message('emulator',json.dumps(data,ensure_ascii=False),now(),True)
            return result
        if path == '/api/emulator/route':
            return self.emulator.update_route(data.get('route') or [])
        if path in ('/api/emulator/pause','/api/emulator/resume','/api/emulator/stop'):
            action = path.rsplit('/',1)[-1]
            status = self.emulator.snapshot()['status']
            if action == 'stop' and status in ('running', 'paused', 'finished', 'error') and self.capture.state.get('emulator') and self.workflow.active and not self.workflow.grid_capture:
                self.workflow.command('stop')
            result = self.emulator.command(action)
            if action == 'pause' and self.capture.state.get('emulator') and self.workflow.active and not self.workflow.grid_capture and self.workflow.active['status'] == 'recording':
                self.workflow.command('pause')
            return result
        if path == '/api/emulator/disconnect':
            if self.workflow.active or self.capture.state.get('recording'):
                raise ValueError('Сначала остановите запись измерений.')
            self.emulator.stop()
            return self.emulator.snapshot()
        if path == '/api/map-workspace':
            store=MapWorkspace(self.data)
            return store.read() if data is None else store.save(data)
        if path == '/api/navigation':
            result=self.navigation.snapshot(max(0, int(query.get('after', ['0'])[0])))
            coords=Coordinates(self.model())
            for p in result['waypoints']+result['track']:
                p['map_position']=coords.map_position(p) if p.get('crs')==CRS else None
            result['legacy_coordinates']=sum(p.get('crs')!=CRS for p in result['waypoints']+result['track'])
            return result
        if path == '/api/waypoint':
            return self.navigation.waypoint(data)
        if path == '/api/live':
            return self.capture.snapshot() | {'logger':self.workflow.status() if self.workflow else {'status':'stopped','count':0},'work':self.work}
        if path == '/api/live/config':
            return {'connection':{key:self.capture.config.get(key) for key in ('gnss','rns','rns2','mapping','tolerance','demo') if key in self.capture.config}}
        if path == '/api/live/start':
            if data.get('rns') or data.get('rns2') or data.get('demo'):self.require_rns()
            if self.workflow.active and bool(data.get('demo'))!=self.workflow.active['demo']:
                raise ValueError('Нельзя менять демо/реальный источник внутри одного файла записи.')
            if self.capture.state['recording']:
                raise ValueError('Сначала завершите записываемую точку.')
            if self.workflow.phase()['model_version']!=fingerprint(self.model()):
                self.workflow.phase_create(self.workflow.phase()|{'name':'Переход на СК-42'},self.model())
            self.capture.start(data | {'model': self.model()})
            return self.capture.snapshot()
        if path == '/api/live/stop':
            if self.workflow and self.workflow.active:raise ValueError('Сначала остановите запись файла.')
            self.capture.stop()
            return self.capture.snapshot()
        if path == '/api/record/start':
            if self.workflow.active:raise ValueError('Остановите запись файла перед отдельной калибровочной точкой.')
            if any(p['name'] == str(data['name']).strip() and p['stage'] == data['stage'] for p in self.points()):
                raise ValueError('Такая точка уже записана. Укажите другое название.')
            if data['stage'] not in ('calibration', 'verification'):
                raise ValueError('Выберите этап прохода.')
            self.capture.begin(data['name'], data['stage'])
            return self.capture.snapshot()
        if path == '/api/record/finish':
            # Save before changing recording state, so a persistence failure can be retried.
            capture = self.capture
            with capture.lock:
                if not capture.state['recording'] or not capture.samples:
                    raise ValueError('Нет совместных измерений. Проверьте ГНСС и формат ЛП.')
                result = self.save_point(capture.record['name'], capture.record['stage'], list(capture.samples),
                                         capture.config['model'], capture.state['demo'])
                capture.state['recording'] = False
                return result
        raise ValueError('Неизвестная операция.')


def handler_for(app):
    class Handler(BaseHTTPRequestHandler):
        def json(self, value, status=200):
            body = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers(); self.wfile.write(body)

        def allowed(self):
            if self.headers.get('Host') not in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'):
                self.json({'error': 'Недопустимый адрес сервера.'}, 403); return False
            return True

        def work_allowed(self,path):
            work=self.headers.get('X-Work-Id')
            if path=='/api/works' or path.startswith('/api/works/') or path in ('/api/state','/api/live','/api/charts/import'):return True
            if work and (not app.work or work!=app.work['id']):
                self.json({'error':'В другой вкладке открыт другой сценарий. Выберите сценарий заново.' if app.work else NO_WORK},409);return False
            return True

        def do_GET(self):
            if not self.allowed():
                return
            url = urlsplit(self.path)
            if not self.work_allowed(url.path):return
            try:
                if url.path == '/api/works/export':
                    work,body=app.works.export(parse_qs(url.query).get('id',[''])[0])
                    self.send_response(200);self.send_header('Content-Type','application/zip')
                    self.send_header('Content-Disposition',"attachment; filename=\"scenario.zip\"; filename*=UTF-8''"+quote(work['name']+'.zip',safe=''))
                    self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body);return
                if app.work is None and (url.path == '/api/recording/download' or url.path.startswith('/api/chart/')):
                    raise ValueError(NO_WORK)
                if url.path == '/api/recording/download':
                    key=parse_qs(url.query).get('id',[''])[0]
                    recording=next((r for r in app.workflow.recordings() if r['id']==key),None)
                    if not recording:raise ValueError('Запись не найдена.')
                    body=app.workflow.file_path(recording).read_bytes()
                    self.send_response(200);self.send_header('Content-Type','text/csv; charset=utf-8')
                    self.send_header('Content-Disposition','attachment; filename="'+recording['filename']+'"')
                    self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
                if url.path.startswith('/api/chart/'):
                    _, _, _, chart_id, z, x, y = url.path.split('/')
                    body, content_type = app.navigation.tile(chart_id, int(z), int(x), int(y))
                    self.send_response(200 if body else 204)
                    self.send_header('Content-Type', content_type)
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers(); self.wfile.write(body); return
                if url.path.startswith('/api/'):
                    with app.lock:
                        result = app.api(url.path, query=parse_qs(url.query))
                    self.json(result); return
                if url.path == '/favicon.ico':
                    self.send_response(204); self.end_headers(); return
                name = {'/': 'index.html', '/app.js': 'app.js', '/style.css': 'style.css'}.get(url.path)
                assets = {'/app-logo.png': ('web/app-logo.png', 'image/png'), **{('/'+name): ('web/'+name, 'text/css' if name.endswith('.css') else 'text/javascript') for name in ('content-layout.js','content-layout.css','chart-labels.js','preferences.js','preferences.css','authorship.js','authorship.css')}, '/map-controls.css': ('web/map-controls.css', 'text/css'), '/processing.css': ('web/processing.css', 'text/css'), '/processing-core.js': ('web/processing-core.js', 'text/javascript'), '/processing-plot.js': ('web/processing-plot.js', 'text/javascript'), '/processing.js': ('web/processing.js', 'text/javascript'), '/geodesic': ('dist/geodesic.html', 'text/html; charset=utf-8'), '/chart-base.js': ('web/chart-base.js', 'text/javascript'), '/world-land.geojson': ('web/world-land.geojson', 'application/geo+json'),'/world-land-flat.png': ('web/world-land-flat.png', 'image/png'), '/world-land-10m.geojson': ('web/world-land-10m.geojson', 'application/geo+json'), '/baltic-coast-full.geojson': ('web/baltic-coast-full.geojson', 'application/geo+json'), '/world-relief.png': ('web/world-relief.png', 'image/png'), '/baltic-relief.png': ('web/baltic-relief.png', 'image/png'), '/calculator': ('dist/geofactor.html', 'text/html; charset=utf-8'), '/leaflet.js': ('vendor/leaflet/leaflet.js', 'text/javascript'), '/leaflet.css': ('vendor/leaflet/leaflet.css', 'text/css'), '/baltic.geojson': ('web/baltic.geojson', 'application/geo+json'), '/map-display.js': ('web/map-display.js', 'text/javascript'), '/map.js': ('web/map.js', 'text/javascript'), '/corrections-map.js': ('web/corrections-map.js', 'text/javascript'), '/workflow.js': ('web/workflow.js', 'text/javascript'), '/scenarios.js': ('web/scenarios.js', 'text/javascript'), '/emulator.js': ('web/emulator.js', 'text/javascript')}
                if url.path in assets:
                    filename, content_type = assets[url.path]
                    body = (app.root/filename).read_bytes()
                    self.send_response(200); self.send_header('Content-Type', content_type)
                    self.send_header('Content-Length', str(len(body))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(body); return
                if not name:
                    self.send_error(404); return
                body = (app.root/'web'/name).read_bytes()
                self.send_response(200)
                content_type = {'html': 'text/html', 'js': 'text/javascript', 'css': 'text/css'}[name.split('.')[-1]]
                self.send_header('Content-Type', content_type+'; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
                self.send_header('Cache-Control', 'no-store')
                self.end_headers(); self.wfile.write(body)
            except (ValueError, KeyError, TypeError, OSError, ImportError, sqlite3.Error) as exc:
                self.json({'error': str(exc)}, 400)

        def do_POST(self):
            if not self.allowed():
                return
            if self.headers.get('Origin') != 'http://'+self.headers.get('Host', ''):
                self.json({'error': 'Запрос должен исходить из приложения.'}, 403); return
            if not self.work_allowed(urlsplit(self.path).path):return
            try:
                length = int(self.headers.get('Content-Length', 0))
                url = urlsplit(self.path)
                limit = {'/api/charts/import': 2*1024**3, '/api/works/import': scenarios.MAX_FILE}.get(url.path, 50*1024**2)
                if length <= 0 or (url.path != '/api/track/import' and length > limit):
                    raise ValueError(f'Размер запроса должен быть до {limit//1024**2} МБ.')
                if url.path == '/api/works/import':
                    if self.headers.get('Content-Type') != 'application/octet-stream':
                        raise ValueError('Выберите файл сценария.')
                    name = parse_qs(url.query).get('name', [''])[0]
                    with TemporaryFile() as file:
                        left = length
                        while left:
                            chunk = self.rfile.read(min(left, 1024**2))
                            if not chunk:
                                raise ValueError('Загрузка прервана. Выберите файл заново.')
                            file.write(chunk); left -= len(chunk)
                        with app.lock:
                            key = app.works.import_file(file, name)['id']
                            self.json(app.works.overview(app.work) | {'id': key}); return
                if url.path == '/api/charts/import':
                    if app.navigation is None:
                        raise ValueError(NO_WORK)
                    if self.headers.get('Content-Type') != 'application/octet-stream':
                        raise ValueError('Выберите файл MBTiles.')
                    self.json(app.navigation.import_chart(self.rfile, length, 'MBTiles')); return
                if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                    raise ValueError('Ожидается JSON.')
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    raise ValueError('Ожидается объект JSON.')
                with app.lock:
                    result = app.api(urlsplit(self.path).path, data)
                self.json(result)
            except (ValueError, KeyError, TypeError, OSError, ImportError, sqlite3.Error) as exc:
                self.json({'error': str(exc)}, 400)

        def log_message(self, *_):
            pass
    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--open', action='store_true')
    args = parser.parse_args()
    app = Application()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), handler_for(app))
    url = f'http://127.0.0.1:{server.server_port}'
    print(f'Калибровка: {url}', flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.close()
        server.server_close()


if __name__ == '__main__':
    main()
