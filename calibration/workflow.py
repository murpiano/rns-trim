"""Work-scoped recording, reproducible analysis and approved spatial corrections."""
import base64
from collections import defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sqlite3
import statistics
import threading
import time
import uuid
from geographiclib.geodesic import Geodesic
from . import scenarios
from . import grid_table
from .geometry import Reference, number, SK42_GEODESIC
from .coordinates import Coordinates


INTERVALS = (1, 3, 5, 10, 30, 60, 180, 300, 600)
COLUMNS = ('crs','datum_operation','gnss_raw_lat','gnss_raw_lon','gnss_input_datum','receiver_raw_lat','receiver_raw_lon','rns_input_datum','utc','segment','point','phase','demo','gnss_lat','gnss_lon','rns_lat','rns_lon','ref1','ref2','lp1','lp2','delta1','delta2','rns2_lat','rns2_lon','rns2_raw_lat','rns2_raw_lon','rns2_input_datum','rns2_lp1','rns2_lp2','rns2_delta1','rns2_delta2','rns2_north','rns2_east','rns2_bearing','rns2_distance','rns2_quality','north','east','bearing','distance','cog','sog','cell','correction1','correction2','corrected_lp1','corrected_lp2','corrected_lat','corrected_lon','corrected_north','corrected_east','corrected_bearing','corrected_distance','correction_status','grid_version','model_version','source_time','receiver_lat','receiver_lon','position_seed','time_source','receiver_cog','receiver_sog')
CSV_FIELDS = ('utc','point','gnss_lat','gnss_lon','lp1','lp2','rns_lat','rns_lon','bearing','distance')
CSV_HEADERS = ('Время UTC','Точка','ГНСС широта СК-42, °','ГНСС долгота СК-42, °','РНС ЛП1, мкс','РНС ЛП2, мкс','РНС широта СК-42, °','РНС долгота СК-42, °','Курс ГНСС → РНС, °','Расстояние, м')
TRACK_DELTA_FIELDS = ('delta_lat','delta_lon','delta1','delta2','receiver_bearing','receiver_distance')
TRACK_DELTA_HEADERS = ('Δ широты ГНСС − РНС, °','Δ долготы ГНСС − РНС, °','Δ ЛП1 эталон − РНС, мкс','Δ ЛП2 эталон − РНС, мкс','Направление ГНСС → РНС, °','Расстояние ГНСС → РНС, м')
RAW_FIELDS = ('utc','source_time','gnss_source_time','gnss_lat','gnss_lon','gnss_raw_lat','gnss_raw_lon','gnss_input_datum','receiver_lat','receiver_lon','receiver_raw_lat','receiver_raw_lon','rns_input_datum','lp1','lp2','rns2_lat','rns2_lon','rns2_raw_lat','rns2_raw_lon','rns2_input_datum','rns2_lp1','rns2_lp2','rns2_delta1','rns2_delta2','rns2_north','rns2_east','rns2_bearing','rns2_distance','rns2_quality','cog','sog','receiver_cog','receiver_sog','segment','time_source','gnss_quality','rns_quality')
RAW_CSV_FIELDS = ('utc','gnss_lat','gnss_lon','receiver_lat','receiver_lon','lp1','lp2','cog','sog','gnss_quality','rns_quality')
RAW_CSV_HEADERS = ('Время UTC','ГНСС широта, °','ГНСС долгота, °','РНС широта, °','РНС долгота, °','РНС ЛП1, мкс','РНС ЛП2, мкс','Курс ГНСС, °','Скорость ГНСС, уз','Достоверность ГНСС','Достоверность РНС')


def now(): return datetime.now(timezone.utc).isoformat()
def dumps(value): return json.dumps(value, ensure_ascii=False, allow_nan=False)
# Names, lane widths and the second receiver's own input datum do not enter the
# reference line of position, so changing them must not make past measurements
# incomparable with the current model. Lines of position are read in microseconds,
# and rns2_datum only converts the position that receiver reports about itself:
# leaving it in meant that merely connecting a second receiver opened a new phase
# and reset the layer of squares.
NOT_IN_FINGERPRINT = ('station_names', 'lane1', 'lane2', 'rns2_datum')
def fingerprint(model): return hashlib.sha256(json.dumps({key:value for key,value in model.items() if key not in NOT_IN_FINGERPRINT}, sort_keys=True).encode()).hexdigest()[:16]


def vector(lat, lon, target_lat, target_lon):
    r=SK42_GEODESIC.Inverse(lat,lon,target_lat,target_lon)
    angle=math.radians(r['azi1'])
    return {'north':r['s12']*math.cos(angle), 'east':r['s12']*math.sin(angle), 'distance':r['s12'], 'bearing':r['azi1']%360 if r['s12']>1e-4 else None}

def geometric_factor(lat, lon, model):
    """Geometric factor at an SK-42 GNSS fix; None for undefined geometry."""
    try:
        azimuths=[]
        for key in ('master','slave1','slave2'):
            station=model[key]
            inverse=SK42_GEODESIC.Inverse(lat,lon,station['lat'],station['lon'])
            if inverse['s12']<.001:return None
            azimuths.append(math.radians(inverse['azi1']))
        h=[(math.cos(azimuths[0])-math.cos(a),math.sin(azimuths[0])-math.sin(a)) for a in azimuths[1:]]
        (a,b),(c,d)=h;g1,g2=math.hypot(a,b),math.hypot(c,d);det=a*d-b*c
        if not all(map(math.isfinite,(g1,g2,det))) or g1<1e-12 or g2<1e-12 or abs(det)/(g1*g2)<1e-12:return None
        result=math.hypot(g1,g2)/abs(det)
        return result if math.isfinite(result) else None
    except (KeyError,TypeError,ValueError,OverflowError):return None



def row_seconds(row):
    """Seconds of the measurement's own clock, or None when the row carries no time."""
    value=row.get('utc')
    if not value:return None
    try:return datetime.fromisoformat(str(value)).timestamp()
    except (TypeError,ValueError):return None

class Works:
    """Catalogue of scenarios. `work` in code and storage is `сценарий` for the user."""
    CENTRE={'lat':59.029,'lon':26.0544833333}
    def __init__(self, root):
        self.root=root
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS works(id TEXT PRIMARY KEY, body TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, body TEXT NOT NULL)')
            rows=[json.loads(r[0]) for r in db.execute('SELECT body FROM works ORDER BY rowid')]
            for index,work in enumerate(rows):
                if 'order' not in work:db.execute('UPDATE works SET body=? WHERE id=?',(dumps(work|{'order':index+1}),work['id']))
            # The scenario that used to be created automatically is moved to the deleted list once.
            if not db.execute("SELECT 1 FROM meta WHERE key='default_removed'").fetchone():
                row=db.execute("SELECT body FROM works WHERE id='legacy'").fetchone()
                if row and not json.loads(row[0]).get('archived'):
                    db.execute("UPDATE works SET body=? WHERE id='legacy'",(dumps(json.loads(row[0])|{'archived':True,'deleted':now()}),))
                db.execute('INSERT INTO meta VALUES (?,?)',('default_removed',dumps(now())))
    def db(self): return sqlite3.connect(self.root/'works.sqlite3')
    def list(self, include_archived=False):
        with self.db() as db: works=[json.loads(r[0]) for r in db.execute('SELECT body FROM works ORDER BY rowid')]
        works.sort(key=lambda w:w.get('order',0))
        return works if include_archived else [w for w in works if not w.get('archived')]
    def deleted(self):
        return sorted((w for w in self.list(True) if w.get('archived')),key=lambda w:w.get('deleted') or '',reverse=True)
    def overview(self, current=None):
        works=self.list()
        others=[w for w in works if w.get('opened') and not (current and w['id']==current['id'])]
        return {'works':works,'deleted':self.deleted(),'current':current,'recent':max(others,key=lambda w:w['opened'])['id'] if others else None}
    def get(self, key):
        work=next((w for w in self.list(True) if w['id']==key),None)
        if work is None: raise ValueError('Сценарий не найден.')
        return work
    def save(self, work):
        with self.db() as db:db.execute('UPDATE works SET body=? WHERE id=?',(dumps(work),work['id']))
        return work
    def next_order(self): return max((w.get('order',0) for w in self.list()),default=0)+1
    def free_name(self, name, exclude=None):
        taken={w['name'].casefold() for w in self.list() if w['id']!=exclude};candidate,n=name,2
        while candidate.casefold() in taken:candidate,n=f'{name[:79-len(str(n))].rstrip()} {n}',n+1
        return candidate
    def insert(self, body):
        with self.db() as db: db.execute('INSERT INTO works VALUES (?,?)',(body['id'],dumps(body)))
        return body
    def create(self, data):
        name=str(data.get('name','')).strip()
        lat,lon=number(data.get('lat',self.CENTRE['lat'])),number(data.get('lon',self.CENTRE['lon']))
        if not name: raise ValueError('Введите название сценария.')
        if len(name)>80 or not -80<=lat<=80 or not -180<=lon<=180: raise ValueError('Укажите название до 80 символов и корректные координаты центра района.')
        if self.free_name(name)!=name: raise ValueError(f'Сценарий «{name}» уже существует.')
        return self.insert({'crs':'EPSG:4284','id':uuid.uuid4().hex,'name':name,'description':str(data.get('description',''))[:2000],'area':str(data.get('area',''))[:150],'lat':lat,'lon':lon,'radius':DEFAULT_RADIUS,'lat_step':Grid.LAT_STEP,'lon_step':Grid.LON_STEP,'created':now(),'order':self.next_order()})
    def duplicate(self, key):
        source=self.get(key)
        if source.get('archived'):raise ValueError('Сценарий удалён. Восстановите его в списке удалённых.')
        new=uuid.uuid4().hex;target=self.root/'works'/new
        try:
            scenarios.copy(self.directory(key),target)
            body={k:v for k,v in source.items() if k not in ('opened','deleted','archived')}
            return self.insert(body|{'id':new,'name':self.free_name(source['name'][:74].rstrip()+' копия'),'created':now(),'order':self.next_order()})
        except BaseException:
            shutil.rmtree(target,ignore_errors=True);raise
    def export(self, key):
        work=self.get(key)
        return work,scenarios.export(work,self.directory(key))
    def client_settings(self, key, values=None):
        path=self.directory(key)/scenarios.CLIENT_SETTINGS
        if values is not None:
            if not isinstance(values, dict) or len(values)>200 or any(not isinstance(k,str) or not isinstance(v,str) or len(k)>100 for k,v in values.items()) or len(dumps(values).encode('utf-8'))>scenarios.MAX_CLIENT_SETTINGS:
                raise ValueError('Некорректные настройки сценария.')
            path.write_text(dumps(values),encoding='utf-8')
        return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    def import_file(self, file, name=''):
        new=uuid.uuid4().hex;target=self.root/'works'/new
        try:
            manifest=scenarios.unpack(file,target)
            lat,lon,radius=(number(manifest.get(k,d)) for k,d in (('lat',self.CENTRE['lat']),('lon',self.CENTRE['lon']),('radius',50000)))
            if not -80<=lat<=80 or not -180<=lon<=180 or not RADIUS_LIMITS[0]<=radius<=RADIUS_LIMITS[1]:raise scenarios.ScenarioFileError(scenarios.BROKEN)
            try:steps,radius=grid_geometry(manifest,{'radius':radius})
            except ValueError:raise scenarios.ScenarioFileError(scenarios.BROKEN)
            title=str(manifest.get('name') or name).strip()[:80].strip() or 'Импортированный сценарий'
            body={'id':new,'name':self.free_name(title),'description':str(manifest.get('description',''))[:2000],'area':str(manifest.get('area',''))[:150],'lat':lat,'lon':lon,'radius':radius,'lat_step':steps[0],'lon_step':steps[1],'created':now(),'order':self.next_order()}
            if manifest.get('crs')=='EPSG:4284':body['crs']='EPSG:4284'
            if isinstance(manifest.get('centre_history'),list):body['centre_history']=manifest['centre_history']
            return self.insert(body)
        except BaseException:
            shutil.rmtree(target,ignore_errors=True);raise
    def reorder(self, ids):
        works={w['id']:w for w in self.list()}
        if not isinstance(ids,list) or len(ids)!=len(works) or {str(i) for i in ids}!=set(works):raise ValueError('Список сценариев изменился. Повторите перемещение.')
        with self.db() as db:
            for index,key in enumerate(ids):db.execute('UPDATE works SET body=? WHERE id=?',(dumps(works[key]|{'order':index+1}),key))
    def opened(self, key): return self.save(self.get(key)|{'opened':now()})
    def archive(self,key,archived=True):
        work=self.get(key)
        if bool(work.get('archived'))==archived:return work
        if archived:return self.save(work|{'archived':True,'deleted':now()})
        work={k:v for k,v in work.items() if k not in ('archived','deleted')}
        return self.save(work|{'name':self.free_name(work['name'],key),'order':self.next_order()})
    def set_centre(self, key, data):
        work=self.get(key);lat,lon=number(data['lat']),number(data['lon'])
        if not -80<=lat<=80 or not -180<=lon<=180:raise ValueError('Укажите корректный центр сетки в СК-42.')
        steps,radius=grid_geometry(data,work)
        history=list(work.get('centre_history',[]))
        history.append({k:work.get(k) for k in ('lat','lon','crs','lat_step','lon_step','radius')}|{'last_phase':data.get('_previous_phase')})
        return self.save(work|{'lat':lat,'lon':lon,'lat_step':steps[0],'lon_step':steps[1],'radius':radius,'crs':'EPSG:4284','centre_history':history})
    def directory(self, key):
        self.get(key)
        path=self.root if key=='legacy' else self.root/'works'/key
        path.mkdir(parents=True,exist_ok=True)
        return path


# A station's delay dial takes tenths of a microsecond and nothing finer, so every
# value meant to be entered there is kept to a tenth. What the dial cannot take is not
# lost: it stays inside the squares, which the receiver does take to a hundredth.
STATION_STEP=.1
def tenths(value):
    return round(round(number(value)/STATION_STEP)*STATION_STEP,1)

# Cell steps a scenario may ask for, in degrees. The upper bound follows from the
# measured spatial gradient of the correction (about 0.13-0.22 us per 100 km): a
# wider cell blurs more than the drift it removes. The lower bound is one minute,
# below which a cell name would need seconds and no voyage could fill the table.
STEP_LIMITS=(1/60,2.)
# A district wide enough to hold a sea, since it no longer names a cell.
DEFAULT_RADIUS=500000
RADIUS_LIMITS=(1000,1000000)


def grid_geometry(data,defaults=None):
    """Validated cell steps in degrees and district radius in metres."""
    defaults=defaults or {}
    steps=[]
    for name,fallback in (('lat_step',Grid.LAT_STEP),('lon_step',Grid.LON_STEP)):
        step=number(data.get(name,defaults.get(name,fallback)))
        if not STEP_LIMITS[0]-1e-9<=step<=STEP_LIMITS[1]:
            raise ValueError('Шаг квадрата — от 1 минуты до 2 градусов.')
        # A cell is named by whole minutes, so its step must be whole minutes too.
        if abs(step*60-round(step*60))>1e-6:
            raise ValueError('Шаг квадрата должен быть целым числом минут.')
        steps.append(round(step*60)/60)
    radius=number(data.get('radius',defaults.get('radius',DEFAULT_RADIUS)))
    if not RADIUS_LIMITS[0]<=radius<=RADIUS_LIMITS[1]:
        raise ValueError(f'Радиус района — от {RADIUS_LIMITS[0]//1000} до {RADIUS_LIMITS[1]//1000} км.')
    return (steps[0],steps[1]),int(radius)


class Grid:
    """A fixed lattice of geographic cells, the same one for every scenario.

    The grid of corrections is meant to end up on paper: at sea there is a
    receiver showing latitude and longitude and a printed table, and nothing
    else. So a cell is bounded by whole degrees and minutes and is named after
    its north-west corner — 5730N02000E reads straight off the receiver as
    57°30'N 20°00'E — instead of being counted in metres from the centre of a
    district. North-west because that is where reading a printed table starts:
    top to bottom, left to right. That also means a cell keeps its name when the
    district moves or grows: corrections already printed stay valid.

    The district is only a sanity bound now. It says which positions this
    scenario will accept at all; it no longer takes part in naming a cell.
    """
    LAT_STEP=.5
    LON_STEP=1.
    def __init__(self, work):
        self.work=work
        self.lat_step=float(work.get('lat_step') or self.LAT_STEP)
        self.lon_step=float(work.get('lon_step') or self.LON_STEP)
        self.radius=int(work.get('radius') or DEFAULT_RADIUS)
    def xy(self, lat, lon):
        if self.work.get('crs')!='EPSG:4284':raise ValueError('Центр сценария не имеет системы координат. Задайте центр сетки в СК-42 в настройках; прежняя сетка сохранена в архиве.')
        r=SK42_GEODESIC.Inverse(self.work['lat'],self.work['lon'],lat,lon)
        if r['s12']>self.radius: raise ValueError(f'Позиция вне района сетки: более {self.radius/1000:g} км от её центра.')
        a=math.radians(r['azi1']); return r['s12']*math.sin(a),r['s12']*math.cos(a)
    def position(self,x,y):
        r=SK42_GEODESIC.Direct(self.work['lat'],self.work['lon'],math.degrees(math.atan2(x,y)),math.hypot(x,y));return [r['lat2'],r['lon2']]
    @staticmethod
    def label(lat,lon):
        """The name of a cell: its north-west corner, degrees and minutes."""
        parts=[]
        for value,width,signs in ((lat,2,'NS'),(lon,3,'EW')):
            minutes=round(abs(value)*60)
            parts.append(f'{minutes//60:0{width}d}{minutes%60:02d}{signs[value<0]}')
        return ''.join(parts)
    @staticmethod
    def corner(key):
        """The north-west corner a cell name stands for."""
        try:
            lat=int(key[0:2])+int(key[2:4])/60
            lon=int(key[5:8])+int(key[8:10])/60
            if key[4] not in 'NS' or key[10] not in 'EW' or len(key)!=11:raise ValueError
        except (ValueError,IndexError):raise ValueError(f'Имя квадрата не читается: {key}.')
        return (-lat if key[4]=='S' else lat),(-lon if key[10]=='W' else lon)
    def indices(self,lat,lon):
        return math.floor(lat/self.lat_step),math.floor(lon/self.lon_step)
    def key(self, lat, lon):
        self.xy(lat,lon)
        i,j=self.indices(lat,lon)
        # The cell holding this position runs from i to i+1 steps of latitude, and it
        # is named after its northern edge.
        return self.label((i+1)*self.lat_step,j*self.lon_step)
    def check(self,key):
        """The corner a name stands for, refused when it is not a cell of this lattice.

        A name reads as degrees and minutes whatever the step is, so reading it
        is not enough: 5715N02000E is a legible name and not a cell of a lattice
        stepping half a degree. A file built on another step would draw squares
        that overlap the real ones and hand out corrections for places they do
        not cover, so it is refused by name rather than silently redrawn.
        """
        top,left=self.corner(key)
        for value,step,axis in ((top,self.lat_step,'широты'),(left,self.lon_step,'долготы')):
            if abs(value/step-round(value/step))>1e-6:
                raise ValueError(f'квадрат {key} не лежит на сетке: шаг {axis} {step*60:g} угл. мин.')
        return top,left
    def polygon(self,key):
        top,left=self.corner(key);lat,right=top-self.lat_step,left+self.lon_step
        return [[lat,left],[lat,right],[top,right],[top,left]]
    def centre(self,key):
        top,left=self.corner(key);return [top-self.lat_step/2,left+self.lon_step/2]
    def span(self,key):
        """The longer side of a cell in metres, for distance thresholds."""
        top,left=self.corner(key)
        return max(SK42_GEODESIC.Inverse(top,left,top-self.lat_step,left)['s12'],
                   SK42_GEODESIC.Inverse(top,left,top,left+self.lon_step)['s12'])
    def window(self,lat,lon,half):
        """Cell names around a position, half cells out in each direction."""
        i,j=self.indices(lat,lon)
        return [self.label((i+1+di)*self.lat_step,(j+dj)*self.lon_step)
                for di in range(-half,half+1) for dj in range(-half,half+1)]


class Workflow:
    def __init__(self, data, work, model, default_log_folder=None):
        self.data,self.work=data,work
        self.default_log_folder=Path(default_log_folder) if default_log_folder else data/'recordings'
        self.lock=threading.RLock()
        self.active=None;self.last_write=None;self.last_stamp=None;self.last_identity=None;self.approval_cache={};self.grid_capture=False;self.grid_cell=None;self.grid_status=''
        self.settings={'apply':False,'position_source':'gnss'}
        self.grid=Grid(work)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS recordings(id TEXT PRIMARY KEY, body TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS readings(id INTEGER PRIMARY KEY, recording TEXT NOT NULL, body TEXT NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS reading_record ON readings(recording,id)')
            db.execute('CREATE TABLE IF NOT EXISTS track_raw(reading INTEGER PRIMARY KEY, recording TEXT NOT NULL, body TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS track_messages(id INTEGER PRIMARY KEY, recording TEXT NOT NULL, body TEXT NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS track_messages_record ON track_messages(recording,id)')
            db.execute("CREATE INDEX IF NOT EXISTS track_messages_invalid ON track_messages(recording) WHERE json_extract(body, '$.fix_valid')=0")
            db.execute('CREATE TABLE IF NOT EXISTS phases(id INTEGER PRIMARY KEY, body TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS grid_cells(cell TEXT, phase INTEGER, body TEXT NOT NULL, PRIMARY KEY(cell,phase))')
            db.execute('CREATE TABLE IF NOT EXISTS work_options(key TEXT PRIMARY KEY, body TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS grid_tables(id TEXT PRIMARY KEY, body TEXT NOT NULL)')
            if not db.execute('SELECT 1 FROM phases').fetchone():
                body={'id':1,'name':'Калибровка','delay1':model['delay1'],'delay2':model['delay2'],'common1':0.,'common2':0.,'grid_origin':{k:work.get(k) for k in ('lat','lon','crs','lat_step','lon_step','radius')},'model_version':fingerprint(model),'created':now()}
                db.execute('INSERT INTO phases VALUES(1,?)',(dumps(body),))
            latest=db.execute('SELECT id,body FROM phases ORDER BY id DESC LIMIT 1').fetchone()
            phase=json.loads(latest[1])
            if phase.get('name')=='Новая расчётная модель' and phase['model_version']==fingerprint(model) and any(abs(phase['delay'+str(i)]-model['delay'+str(i)])>1e-9 for i in (1,2)):
                # A prior model edit copied station delays from the old phase.
                used=any(json.loads(body).get('phase')==phase['id'] for (body,) in db.execute('SELECT body FROM recordings'))
                if not used:
                    for i in (1,2):phase['delay'+str(i)]=model['delay'+str(i)]
                    db.execute('UPDATE phases SET body=? WHERE id=?',(dumps(phase),latest[0]))
                else:
                    phase|={'id':latest[0]+1,'name':'Задержки текущей модели','delay1':model['delay1'],'delay2':model['delay2'],'common1':0.,'common2':0.,'created':now()}
                    db.execute('INSERT INTO phases VALUES(?,?)',(phase['id'],dumps(phase)))
            # An interrupted file is retained and made available for analysis/download.
            for key,body in db.execute('SELECT id,body FROM recordings').fetchall():
                r=json.loads(body)
                if r['status'] in ('recording','paused'):
                    r['status']='interrupted';r['ended']=now();db.execute('UPDATE recordings SET body=? WHERE id=?',(dumps(r),key))
    def db(self): return sqlite3.connect(self.data/'project.sqlite3',timeout=10)
    def log_settings(self,data=None):
        with self.db() as db:
            if data is not None:
                folder=str(data.get('folder','')).strip()
                name=str(data.get('name','')).strip()
                if folder and (not Path(folder).is_absolute() or not Path(folder).is_dir()):raise ValueError('Выберите существующую папку для логов.')
                if name and (len(name)>80 or name in ('.','..') or any(c in name for c in '<>:"/\\|?*') or name.endswith((' ','.'))):raise ValueError('Недопустимое название папки записи.')
                value={'folder':folder,'name':name}
                db.execute('INSERT INTO work_options VALUES(?,?) ON CONFLICT(key) DO UPDATE SET body=excluded.body',('logs',dumps(value)))
            row=db.execute('SELECT body FROM work_options WHERE key=?',('logs',)).fetchone()
        return json.loads(row[0]) if row else {'folder':'','name':''}
    def file_path(self,recording):
        return Path(recording['path']) if recording.get('path') else self.data/'recordings'/recording['filename']
    def phases(self):
        with self.db() as db:return [json.loads(r[0]) for r in db.execute('SELECT body FROM phases ORDER BY id')]
    def phase(self): return self.phases()[-1]
    def phase_create(self,data,model):
        with self.lock:
            if self.active:raise ValueError('Остановите запись перед фиксацией задержек.')
            body={k:number(data[k]) for k in ('delay1','delay2','common1','common2')}
            body|={'grid_origin':{k:self.work.get(k) for k in ('lat','lon','crs','lat_step','lon_step','radius')},'name':str(data.get('name','Задержки введены')).strip()[:100] or 'Задержки введены','model_version':fingerprint(model),'created':now()}
            with self.db() as db:
                key=db.execute('SELECT COALESCE(MAX(id),0)+1 FROM phases').fetchone()[0];body['id']=key
                db.execute('INSERT INTO phases VALUES(?,?)',(key,dumps(body)))
            self.settings['apply']=False;self.approval_cache.clear()
            return body
    def recordings(self):
        with self.db() as db:return [json.loads(r[0]) for r in db.execute('SELECT body FROM recordings ORDER BY rowid DESC')]
    def status(self):
        with self.lock:return dict(self.active) if self.active else {'status':'stopped','count':0}
    def store_record(self):
        with self.db() as db:db.execute('INSERT INTO recordings VALUES(?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',(self.active['id'],dumps(self.active)))
    def start(self,data,model,demo=False):
        with self.lock:
            if self.active:raise ValueError('Сначала остановите текущую запись.')
            datum=data.get('coordinate_datum','sk42')
            if datum not in ('sk42','wgs84'):raise ValueError('Проверьте систему координат трека.')
            interval=int(data.get('interval',1))
            if interval not in INTERVALS:raise ValueError('Выберите допустимую дискретность записи.')
            enabled=data.get('geometric_factor_enabled',False)
            if not isinstance(enabled,bool):raise ValueError('Проверьте настройку геометрического фактора.')
            key=uuid.uuid4().hex;options=self.log_settings();root=Path(options['folder']) if options['folder'] else self.default_log_folder
            directory=root/options['name'] if options['name'] else root
            directory.mkdir(parents=True,exist_ok=True)
            filename=f'{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{key[:8]}.csv'
            raw_only=bool(data.get('raw_only'))
            with (directory/filename).open('x',encoding='utf-8-sig',newline='') as f:csv.writer(f,delimiter=';',lineterminator='\n').writerow(RAW_CSV_HEADERS if raw_only else self.csv_headers(datum,enabled,True))
            self.active={'id':key,'name':str(data.get('name','Запись')).strip()[:100] or 'Запись','filename':filename,'path':str(directory/filename),'interval':interval,'phase':self.phase()['id'],'model':json.loads(dumps(model)),'model_version':fingerprint(model),'demo':bool(demo),'status':'recording','segment':1,'count':0,'created':now(),'point':str(data.get('point','')).strip()[:80],'connection':data.get('connection',{})}
            self.active['coordinate_datum']=datum
            self.active['geometric_factor_enabled']=enabled
            self.active['factor_column']=enabled
            self.active['track_delta_columns']=True
            self.active['raw_only']=raw_only
            self.last_write=None;self.last_stamp=None;self.last_identity=None;self.store_record();return self.status()
    def command(self,action):
        with self.lock:
            if not self.active:raise ValueError('Нет активной записи.')
            status=self.active['status']
            if action=='pause' and status=='recording':self.active['status']='paused'
            elif action=='resume' and status=='paused':
                with self.file_path(self.active).open('a',encoding='utf-8',newline='') as f:f.write('\n\n')
                self.active['segment']+=1;self.active['status']='recording';self.last_write=None;self.last_stamp=None
            elif action=='stop':
                self.active['status']='stopped';self.active['ended']=now();self.store_record();result=self.status();self.active=None;return result
            else:raise ValueError('Операция недоступна в текущем состоянии записи.')
            self.store_record();return self.status()
    def set_interval(self,value):
        with self.lock:
            if not self.active or self.grid_capture:raise ValueError('Нет активной записи.')
            if value not in INTERVALS:raise ValueError('Выберите допустимую дискретность записи.')
            self.active['interval']=value;self.store_record();return self.status()
    @staticmethod
    def csv_headers(datum,factor_column=False,delta_columns=False):
        return [header.replace('СК-42','WGS-84') if datum=='wgs84' else header for header in CSV_HEADERS]+(['Геометрический фактор'] if factor_column else [])+(list(TRACK_DELTA_HEADERS) if delta_columns else [])
    @staticmethod
    def track_coordinates(row,datum,model):
        result=dict(row)
        if datum=='wgs84':
            coords=Coordinates(model)
            for role in ('gnss','receiver','rns','rns2'):
                if row.get(role+'_lat') is not None and row.get(role+'_lon') is not None:
                    p=coords.convert(row[role+'_lat'],row[role+'_lon'])
                    result[role+'_lat']=p['lat'];result[role+'_lon']=p['lon']
        if all(result.get(k) is not None for k in ('gnss_lat','gnss_lon','receiver_lat','receiver_lon')):
            result['delta_lat']=result['gnss_lat']-result['receiver_lat'];result['delta_lon']=result['gnss_lon']-result['receiver_lon']
            geodesic=Geodesic.WGS84 if datum=='wgs84' else SK42_GEODESIC
            v=geodesic.Inverse(result['gnss_lat'],result['gnss_lon'],result['receiver_lat'],result['receiver_lon'])
            result['receiver_distance']=v['s12'];result['receiver_bearing']=v['azi1']%360 if v['s12']>1e-4 else None
        return result
    def csv_row(self,row,recording):
        body=self.track_coordinates(row,recording.get('coordinate_datum','sk42'),recording['model'])
        if recording.get('raw_only'):
            return [body.get(k,'') if body.get(k) is not None else '' for k in RAW_CSV_FIELDS]
        fields=CSV_FIELDS+(('geometric_factor',) if recording.get('factor_column') else ())+(TRACK_DELTA_FIELDS if recording.get('track_delta_columns') else ())
        return [round(body[k],7 if k in ('gnss_lat','gnss_lon','rns_lat','rns_lon','delta_lat','delta_lon') else 3) if isinstance(body.get(k),float) else body.get(k,'') if body.get(k) is not None else '' for k in fields]
    def track_settings(self,data):
        """Rebuild the selected CSV from immutable readings under the writer lock."""
        key=data.get('session');datum=data.get('coordinate_datum','sk42');interval=data.get('interval',1)
        if datum not in ('sk42','wgs84'):raise ValueError('Проверьте систему координат трека.')
        if interval not in INTERVALS:raise ValueError('Выберите допустимую дискретность записи.')
        name=str(data.get('name','')).strip()[:80]
        if not name:raise ValueError('Введите название трека.')
        with self.lock:
            with self.db() as db:
                found=db.execute('SELECT body FROM recordings WHERE id=?',(key,)).fetchone()
            if not found:raise ValueError('Запись трека не найдена.')
            recording=json.loads(found[0])
            if interval!=recording.get('interval',1):raise ValueError('Шаг записи уже записанного трека нельзя изменить.')
            enabled=data.get('geometric_factor_enabled',recording.get('geometric_factor_enabled',False))
            if not isinstance(enabled,bool):raise ValueError('Проверьте настройку геометрического фактора.')
            factor_column=recording.get('factor_column',False) or enabled
            updated=recording|{'name':name,'interval':interval,'coordinate_datum':datum,'geometric_factor_enabled':enabled,'factor_column':factor_column}
            if datum!=recording.get('coordinate_datum','sk42') or factor_column!=recording.get('factor_column',False):
                target=self.file_path(recording);temporary=target.with_name(target.name+'.'+uuid.uuid4().hex+'.tmp')
                try:
                    with temporary.open('x',encoding='utf-8-sig',newline='') as f, self.db() as db:
                        writer=csv.writer(f,delimiter=';',lineterminator='\n');writer.writerow(RAW_CSV_HEADERS if recording.get('raw_only') else self.csv_headers(datum,factor_column,recording.get('track_delta_columns',False)));segment=None
                        for (body,) in db.execute('SELECT body FROM readings WHERE recording=? ORDER BY id',(key,)):
                            row=json.loads(body)
                            if segment is not None and segment!=row.get('segment'):f.write('\n\n')
                            segment=row.get('segment');writer.writerow(self.csv_row(row,updated))
                    os.replace(temporary,target)
                finally:
                    temporary.unlink(missing_ok=True)
            with self.db() as db:db.execute('UPDATE recordings SET body=? WHERE id=?',(dumps(updated),key))
            if self.active and self.active['id']==key:self.active=updated
            return updated
    def track_rows(self,key,after=0,limit=5000,datum='sk42'):
        if datum not in ('sk42','wgs84'):raise ValueError('Проверьте систему координат трека.')
        fields=('utc','segment','gnss_lat','gnss_lon','ref1','ref2','lp1','lp2','receiver_lat','receiver_lon','rns2_lat','rns2_lon','rns2_lp1','rns2_lp2','rns2_quality','geometric_factor','gnss_quality','rns_quality')+TRACK_DELTA_FIELDS
        with self.db() as db:
            found=db.execute('SELECT id,body FROM readings WHERE recording=? AND id>? ORDER BY id LIMIT ?',(key,after,limit)).fetchall()
            recording=db.execute('SELECT body FROM recordings WHERE id=?',(key,)).fetchone()
        model=json.loads(recording[0])['model'] if recording else None
        rows=[]
        for reading,body in found:
            row=self.track_coordinates(json.loads(body),datum,model);rows.append({'id':reading}|{k:row.get(k) for k in fields})
        return {'rows':rows,'more':len(rows)==limit}
    def begin_grid_capture(self,model,demo=False):
        with self.lock:
            if self.active:raise ValueError('Остановите текущую запись перед расчётом квадратов.')
            self.settings['apply']=False
            result=self.start({'name':'Картографические поправки','point':'Сетка 10 км','interval':1},model,demo)
            self.grid_capture=True;self.grid_cell=None;self.grid_status='Ожидание пары ГНСС и РНС'
            return result
    def end_grid_capture(self):
        if self.grid_capture:
            with self.lock:
                self._finalize_grid_cell(self.grid_cell)
                result=self.command('stop')
                self.grid_cell=None;self.grid_capture=False;self.grid_status=''
                return result
        return self.status()
    def _finalize_grid_cell(self,key):
        if key is None:return
        with self.db() as db:
            record=db.execute('SELECT body FROM grid_cells WHERE cell=? AND phase=?',(key,self.phase()['id'])).fetchone()
            if not record:return
            cell=json.loads(record[0]);proposal=cell.get('proposal')
            if not proposal or not proposal.get('pending'):return
            proposal.pop('pending',None);proposal.pop('m2_1',None);proposal.pop('m2_2',None)
            cell['approved']=dict(proposal)|{'version':uuid.uuid4().hex,'approved_at':now(),'model_version':cell['model_version'],'demo':cell['demo']}
            db.execute('UPDATE grid_cells SET body=? WHERE cell=? AND phase=?',(dumps(cell),key,self.phase()['id']))
        self.approval_cache.clear()
    def observe_grid(self,row,model,reading_id=None):
        if not self.grid_capture or row.get('delta1') is None or row.get('delta2') is None or row.get('gnss_lat') is None:return
        with self.lock:
            try:key=self.grid.key(row['gnss_lat'],row['gnss_lon']);self.grid_status=''
            except ValueError as error:key=None;self.grid_status=str(error)
            if key!=self.grid_cell:self._finalize_grid_cell(self.grid_cell);self.grid_cell=key
            if key is None:return
            with self.db() as db:
                old=db.execute('SELECT body FROM grid_cells WHERE cell=? AND phase=?',(key,self.phase()['id'])).fetchone()
                cell=json.loads(old[0]) if old else {'cell':key,'phase':self.phase()['id'],'approved':None,'polygon':self.grid.polygon(key)}
                if cell.get('model_version') not in (None,fingerprint(model)) or cell.get('demo') not in (None,bool(row.get('demo'))):raise ValueError('В квадрате уже есть данные другой модели или деморежима.')
                proposal=cell.get('proposal') or {'lp1':0.,'lp2':0.,'count':0,'sigma1':0.,'sigma2':0.,'rows':[],'source_phase':self.phase()['id'],'baseline':'after','common':[0,0],'created':now()}
                n=proposal['count']+1
                for i in (1,2):
                    value=row['delta'+str(i)];mean=proposal['lp'+str(i)];m2=proposal.get('m2_'+str(i),proposal['sigma'+str(i)]**2*proposal['count'])
                    difference=value-mean;mean+=difference/n;m2+=difference*(value-mean)
                    proposal['lp'+str(i)]=mean;proposal['m2_'+str(i)]=m2;proposal['sigma'+str(i)]=math.sqrt(m2/n)
                proposal['count']=n;proposal['pending']=True
                cell|={'proposal':proposal,'model_version':fingerprint(model),'demo':bool(row.get('demo'))}
                db.execute('INSERT INTO grid_cells VALUES(?,?,?) ON CONFLICT(cell,phase) DO UPDATE SET body=excluded.body',(key,self.phase()['id'],dumps(cell)))
    def write(self,row,clock=None,model=None):
        with self.lock:
            if not self.active or self.active['status']!='recording':return False
            clock=time.monotonic() if clock is None else clock
            identity=(row.get('utc'),row.get('source_time'),row.get('gnss_lat'),row.get('gnss_lon'),row.get('lp1'),row.get('lp2'))
            if identity==self.last_identity:return False
            # The step is measured on the time of the measurement itself, so an accelerated
            # emulation is written with the same spacing as a real receiver.
            stamp=row_seconds(row)
            if stamp is not None and self.last_stamp is not None:
                if 0<=stamp-self.last_stamp<self.active['interval']-1e-6:return False
            elif self.last_write is not None and clock-self.last_write<self.active['interval']:return False
            body=self.track_coordinates(row,'sk42',self.active['model'])|{'segment':self.active['segment'],'point':self.active['point'],'phase':self.active['phase'],'demo':self.active['demo'],'model_version':self.active['model_version']}
            if not self.active.get('raw_only') and self.active.get('geometric_factor_enabled') and row.get('gnss_lat') is not None and row.get('gnss_lon') is not None:
                body['geometric_factor']=geometric_factor(row['gnss_lat'],row['gnss_lon'],model or self.active['model'])
            with self.file_path(self.active).open('a',encoding='utf-8',newline='') as f:
                csv.writer(f,delimiter=';',lineterminator='\n').writerow(self.csv_row(body,self.active))
            with self.db() as db:
                raw={k:body.get(k) for k in RAW_FIELDS if body.get(k) is not None}
                stored=(raw|{k:body[k] for k in ('point','phase','demo','model_version')}) if self.active.get('raw_only') else body
                cursor=db.execute('INSERT INTO readings(recording,body) VALUES(?,?)',(self.active['id'],dumps(stored)))
                db.execute('INSERT INTO track_raw(reading,recording,body) VALUES(?,?,?)',(cursor.lastrowid,self.active['id'],dumps(raw)))
                self.active['count']+=1
                db.execute('UPDATE recordings SET body=? WHERE id=?',(dumps(self.active),self.active['id']))
            self.last_write=clock;self.last_stamp=stamp;self.last_identity=identity;return True
    def write_raw_message(self,role,line,received,valid):
        with self.lock:
            if not self.active or self.active['status']!='recording':return
            body={'received_utc':received,'role':role,'message':line,'checksum_valid':valid}
            if valid and role in ('gnss','rns','rns2'):
                from .core import nmea_fields, nmea_fix, nmea_rma
                try:
                    fields=nmea_fields(line);kind=fields[0][-3:]
                    if kind in ('GGA','RMC'):
                        body['fix_valid']=nmea_fix(fields) is not None
                        body['source_time']=fields[1] if len(fields)>1 else None
                    elif kind=='RMA':
                        position=nmea_rma(fields)
                        if position is not None:body['fix_valid']=position['valid']
                except (ValueError,IndexError):body['fix_valid']=False
            with self.db() as db:db.execute('INSERT INTO track_messages(recording,body) VALUES(?,?)',(self.active['id'],dumps(body)))
    def import_point(self,point,historical=False):
        key='point-'+point['id']
        with self.db() as db:
            if db.execute('SELECT 1 FROM recordings WHERE id=?',(key,)).fetchone():return
        model=point['model'];reference=Reference(model);phase=(0 if point['stage']=='calibration' else -1) if historical else self.phase()['id']
        filename=key+'.csv';directory=self.data/'recordings';directory.mkdir(exist_ok=True)
        rows=[]
        for sample in point['samples']:
            a,b=reference.calculate(sample['lat'],sample['lon'])
            row={'utc':None,'source_time':sample['time'],'segment':1,'point':point['name'],'phase':phase,'demo':bool(point.get('demo')),'model_version':fingerprint(model),'gnss_lat':sample['lat'],'gnss_lon':sample['lon'],'lp1':sample['lp1'],'lp2':sample['lp2'],'ref1':a,'ref2':b,'delta1':a-sample['lp1'],'delta2':b-sample['lp2']}
            row['crs']=model.get('crs','legacy-unknown')
            try:
                p=reference.solve(sample['lp1'],sample['lp2'],sample['lat'],sample['lon']);row|={'rns_lat':p['lat'],'rns_lon':p['lon']}|vector(sample['lat'],sample['lon'],p['lat'],p['lon'])
            except ValueError:pass
            rows.append(row)
        with (directory/filename).open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.writer(f,delimiter=';',lineterminator='\n');writer.writerow(CSV_HEADERS)
            for row in rows:writer.writerow([row.get(k) if row.get(k) is not None else '' for k in CSV_FIELDS])
        recording={'id':key,'name':'Точка '+point['name']+' · '+('калибровка' if point['stage']=='calibration' else 'контроль'),'filename':filename,'interval':None,'phase':phase,'model':model,'model_version':fingerprint(model),'demo':bool(point.get('demo')),'status':'stopped','segment':1,'count':len(rows),'created':now(),'point':point['name'],'source':point.get('source'),'source_point':point['id']}
        with self.db() as db:
            db.execute('INSERT INTO recordings VALUES(?,?)',(key,dumps(recording)))
            db.executemany('INSERT INTO readings(recording,body) VALUES(?,?)',[(key,dumps(r)) for r in rows])

    def import_track(self,name,rows,model,model_missing=False):
        """Persist imported measurements as a completed recording."""
        with self.lock:
            if self.active:raise ValueError('Остановите текущую запись перед импортом трека.')
            key=uuid.uuid4().hex;filename=key+'.csv';directory=self.data/'recordings';directory.mkdir(exist_ok=True)
            phase=self.phase()['id'];created=now()
            record={'id':key,'name':name,'filename':filename,'interval':1,'phase':phase,'model':model,'model_version':fingerprint(model),'demo':False,'status':'stopped','segment':1,'count':len(rows),'created':created,'ended':created,'point':'','coordinate_datum':'sk42','raw_only':True,'import_model_missing':model_missing}
            path=directory/filename
            try:
                with path.open('x',encoding='utf-8-sig',newline='') as f:
                    fields=RAW_CSV_FIELDS+('rns2_lat','rns2_lon','rns2_lp1','rns2_lp2')
                    writer=csv.writer(f,delimiter=';',lineterminator='\n');writer.writerow(RAW_CSV_HEADERS+('РНС 2 широта, °','РНС 2 долгота, °','РНС 2 ЛП1, мкс','РНС 2 ЛП2, мкс'))
                    for row in rows:writer.writerow([row.get(k) if row.get(k) is not None else '' for k in fields])
                with self.db() as db:
                    db.execute('INSERT INTO recordings VALUES(?,?)',(key,dumps(record)))
                    for row in rows:
                        reading=db.execute('INSERT INTO readings(recording,body) VALUES(?,?)',(key,dumps(row))).lastrowid
                        db.execute('INSERT INTO track_raw(reading,recording,body) VALUES(?,?,?)',(reading,key,dumps(row)))
            except BaseException:
                path.unlink(missing_ok=True);raise
            return record

    def rows(self,data=None):
        data=data or {};selected=data.get('ids');recordings=data.get('recordings',[]);points=set(data.get('points',[]))
        if selected is not None and len(selected)>200000:raise ValueError('Выберите до 200 000 строк.')
        with self.db() as db:
            sql='SELECT id,recording,body FROM readings';args=[]
            if recordings:
                sql+=' WHERE recording IN ('+','.join('?' for _ in recordings)+')';args=list(recordings)
            rows=db.execute(sql+' ORDER BY id',args).fetchall()
        ids=set(int(i) for i in selected) if selected is not None else None
        def parsed(value):
            if not value:return None
            try:
                t=datetime.fromisoformat(value.replace('Z','+00:00'))
                return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
            except ValueError:raise ValueError('Укажите дату и время UTC в формате ГГГГ-ММ-ДДTЧЧ:ММ:СС.')
        start,end=parsed(data.get('start')),parsed(data.get('end'))
        if start and end and start>end:raise ValueError('Конец интервала должен быть не раньше начала.')
        result=[]
        for key,record,body in rows:
            if ids is not None and key not in ids:continue
            r=json.loads(body)|{'id':key,'recording':record}
            if points and r.get('point') not in points:continue
            if data.get('phase') and r['phase']!=int(data['phase']):continue
            moment=parsed(r.get('utc')) if start or end else None
            if start and (not moment or moment<start):continue
            if end and (not moment or moment>end):continue
            result.append(r)
        return result
    def summary(self,data):
        if number(data.get('threshold',50))<=0:raise ValueError('Порог ошибки должен быть положительным.')
        rows=self.rows(data);paired=[r for r in rows if r.get('delta1') is not None and r.get('delta2') is not None]
        metrics={}
        for key in COLUMNS:
            values=[r[key] for r in rows if isinstance(r.get(key),(int,float)) and not isinstance(r.get(key),bool)]
            if not values or key in ('bearing','cog','corrected_bearing'):continue
            metrics[key]={'count':len(values),'mean':statistics.fmean(values),'median':statistics.median(values),'sigma':statistics.pstdev(values),'min':min(values),'max':max(values)}
        for key in ('bearing','cog','corrected_bearing'):
            values=[r[key] for r in rows if r.get(key) is not None]
            if values:
                x=statistics.fmean(math.cos(math.radians(v)) for v in values);y=statistics.fmean(math.sin(math.radians(v)) for v in values);length=math.hypot(x,y)
                mean=math.degrees(math.atan2(y,x))%360 if length>1e-10 else None
                metrics[key]={'count':len(values),'mean':mean,'median':(statistics.median((v-mean+180)%360-180 for v in values)+mean)%360 if mean is not None else None,'sigma':math.degrees(math.sqrt(max(0,-2*math.log(min(1,length))))) if length>1e-10 else None,'min':min(values),'max':max(values)}
        compatible=len({(r['phase'],r['model_version'],r['demo'],r.get('crs','legacy-unknown')) for r in paired})<=1
        groups=defaultdict(list)
        for r in paired:groups[r.get('point') or r['recording']].append(r)
        mean1=statistics.fmean(statistics.fmean(r['delta1'] for r in group) for group in groups.values()) if groups and compatible else None
        mean2=statistics.fmean(statistics.fmean(r['delta2'] for r in group) for group in groups.values()) if groups and compatible else None
        positioned=[r for r in rows if r.get('north') is not None and r.get('east') is not None]
        distances=sorted(r['distance'] for r in positioned if r.get('distance') is not None)
        north=statistics.fmean(r['north'] for r in positioned) if positioned else None
        east=statistics.fmean(r['east'] for r in positioned) if positioned else None
        cloud=[]
        for r in positioned:cloud.append({'x':r['east'],'y':r['north'],'id':r['id']})
        spread=sorted(math.hypot(p['x']-(east or 0),p['y']-(north or 0)) for p in cloud)
        current=self.phase()
        # What to set on the station is the suggestion rounded to a tenth; the rest of
        # the mean stays in the squares rather than being dropped.
        suggested=[current['delay'+str(i+1)]+mean if mean is not None and paired and paired[0]['phase']==current['id'] else None
                   for i,mean in enumerate((mean1,mean2))]
        station=[None if value is None else tenths(value) for value in suggested]
        rest=[None if value is None else round(mean-(value-current['delay'+str(i+1)]),4)
              for i,(value,mean) in enumerate(zip(station,(mean1,mean2)))]
        return {'count':len(rows),'paired':len(paired),'metrics':metrics,'groups':len(groups),'mean1':mean1,'mean2':mean2,'phase':current,'compatible':compatible,'recommendation_phase':paired[0]['phase'] if paired and compatible else None,'warning':'' if compatible else 'Разные этапы, модели или демо/реальные данные: общая рекомендация недоступна.','north':north,'east':east,'bearing':math.degrees(math.atan2(east,north))%360 if north is not None and math.hypot(north,east)>1e-4 else None,'rms':math.sqrt(statistics.fmean(d*d for d in distances)) if distances else None,'error95':distances[math.ceil(len(distances)*.95)-1] if distances else None,'r95':spread[math.ceil(len(spread)*.95)-1] if spread else None,'cloud':cloud,'outliers':sum(d>number(data.get('threshold',50)) for d in distances),'threshold':number(data.get('threshold',50)),'suggested_delay1':suggested[0],'suggested_delay2':suggested[1],
                'station_delay1':station[0],'station_delay2':station[1],'grid_rest1':rest[0],'grid_rest2':rest[1]}
    def fit_area(self):
        """Centre and radius that cover every recorded GNSS position of the scenario.

        The district is a circle around its centre, so the centre is chosen to minimise
        the largest distance to a fix rather than to average the coordinates: a voyage
        track is a line, and its mean sits off the span it has to cover. Cells are not
        affected — they are named by geographic corners, not counted from the centre.
        """
        points=[]
        with self.db() as db:
            for (body,) in db.execute('SELECT body FROM readings'):
                row=json.loads(body)
                if row.get('gnss_lat') is not None and row.get('gnss_lon') is not None:
                    points.append((row['gnss_lat'],row['gnss_lon']))
        if not points:raise ValueError('В сценарии нет записей с координатами ГНСС.')
        lats=[p[0] for p in points];lons=[p[1] for p in points]
        sample=points[::max(1,len(points)//400)]
        def furthest(lat,lon):return max(SK42_GEODESIC.Inverse(lat,lon,*p)['s12'] for p in sample)
        lat,lon=(min(lats)+max(lats))/2,(min(lons)+max(lons))/2
        step=max(max(lats)-min(lats),max(lons)-min(lons))/2 or .01
        best=furthest(lat,lon)
        # Local descent on a shrinking cross: the furthest-point distance is convex enough
        # here, and a few dozen probes beat scanning a grid of candidates.
        while step>1e-4:
            moved=False
            for dlat,dlon in ((step,0),(-step,0),(0,step),(0,-step)):
                value=furthest(lat+dlat,lon+dlon)
                if value<best:best,lat,lon=value,lat+dlat,lon+dlon;moved=True;break
            if not moved:step/=2
        radius=max(SK42_GEODESIC.Inverse(lat,lon,*p)['s12'] for p in points)
        # Round up to a whole ten kilometres and leave a margin for work beyond the track.
        radius=min(RADIUS_LIMITS[1],int(math.ceil(radius/10000)*10000+20000))
        return {'lat':round(lat,6),'lon':round(lon,6),'radius':radius,'points':len(points),
                'span':round(max(SK42_GEODESIC.Inverse(lat,lon,*p)['s12'] for p in points))}
    def cells(self):
        """The squares of the layer: a chosen correction file, else what was measured here.

        A correction file is the normal case at sea: the squares were worked out
        ashore and arrive as one table, already final. The measured squares of
        this scenario remain for the work of producing such a file, and are what
        the layer shows while no file is chosen.
        """
        table=self.table()
        cells=self.table_cells(table) if table is not None else self.measured()
        layer='table:'+table['id'] if table else 'phase:'+str(self.phase()['id'])
        with self.db() as db:
            row=db.execute('SELECT body FROM work_options WHERE key=?',('grid_edits:'+layer,)).fetchone()
        edits=json.loads(row[0]) if row else {}
        by_key={cell['cell']:cell for cell in cells}
        for key,edit in edits.items():
            base=by_key.get(key,{})
            value={**edit['values'],'source':'table' if table else 'manual','table':table['id'] if table else None,'version':edit['revision'],'approved_at':edit['updated'],'model_version':self.phase()['model_version'],'demo':False}
            by_key[key]=base|{'cell':key,'polygon':self.grid.polygon(key),'approved':value if edit['reliable'] else None,'proposal':value,'provenance':edit['provenance'],'revision':edit['revision']}
        return sorted(by_key.values(),key=lambda cell:cell['cell'])
    def edit_layer(self):
        table=self.table()
        return 'table:'+table['id'] if table else 'phase:'+str(self.phase()['id'])

    def cell_preview(self,key,cells=None,layer=None):
        from .grid_editor import estimate
        import hashlib
        self.grid.check(key)
        cells=self.cells() if cells is None else cells
        layer=layer or self.edit_layer()
        source=next((cell for cell in cells if cell['cell']==key),{})
        stored=source.get('approved') or source.get('proposal') or {}
        values={field:stored.get(field) for field in ('lp1','lp2')}
        origins=dict(source.get('provenance',{}))
        if any(value is None for value in values.values()):
            guessed,provenance=estimate(self.grid,cells,key)
            for field in values:
                if values[field] is None:values[field]=guessed[field];origins[field]=provenance[field]
        for field in values:
            if field not in origins:
                origins[field]={'method':'table' if stored.get('source')=='table' else 'measured',
                                'text':('Исходный выбранный файл поправок' if stored.get('source')=='table' else 'Обработанные измерения сценария')+f"; квадрат {key}; наблюдений {stored.get('count',0)}.",
                                'sources':[{'cell':key,'value':values[field]}]}
        reliable=bool(source.get('approved') and all(source['approved'].get(field) is not None for field in values))
        revision=hashlib.sha256(dumps([layer,source,values,origins]).encode()).hexdigest()
        return {'cell':key,'layer':layer,'revision':revision,'values':values,'reliable':reliable,
                'provenance':origins,'bounds_sk42':self.grid.polygon(key),'approved':source.get('approved')}

    def cell_save(self,data):
        if self.grid_capture:raise ValueError('Остановите расчёт квадратов перед ручным редактированием.')
        key=str(data.get('cell',''))
        self.grid.check(key)
        if SK42_GEODESIC.Inverse(self.work['lat'],self.work['lon'],*self.grid.centre(key))['s12']>self.grid.radius+self.grid.span(key)/2:raise ValueError('Квадрат вне района сценария.')
        values={field:None if data.get(field) in (None,'') else number(data[field]) for field in ('lp1','lp2')}
        if any(value is not None and not math.isfinite(value) for value in values.values()):raise ValueError('Поправки должны быть конечными числами.')
        reliable=data.get('reliable')
        if not isinstance(reliable,bool):raise ValueError('Укажите достоверность поправок.')
        if reliable and any(value is None for value in values.values()):raise ValueError('Для достоверного квадрата нужны обе поправки.')
        with self.lock:
            preview=self.cell_preview(key)
            if data.get('layer')!=preview['layer'] or data.get('revision')!=preview['revision']:
                raise ValueError('Квадрат или выбранный файл изменился. Откройте квадрат заново.')
            origins={}
            for field,value in values.items():
                original=preview['provenance'][field]
                origins[field]=original if value==preview['values'][field] else {'method':'manual','text':'Поправка введена оператором вручную.','previous':original,'sources':[]}
                if reliable:origins[field]=origins[field]|{'confirmation':'Достоверность подтверждена оператором.'}
            with self.db() as db:
                option='grid_edits:'+preview['layer']
                row=db.execute('SELECT body FROM work_options WHERE key=?',(option,)).fetchone()
                edits=json.loads(row[0]) if row else {}
                history=edits.get(key,{}).get('history',[])
                history.append({'values':values,'reliable':reliable,'updated':now(),'provenance':origins})
                edits[key]={'values':values,'reliable':reliable,'updated':now(),'provenance':origins,'revision':uuid.uuid4().hex,'history':history}
                db.execute('INSERT INTO work_options VALUES(?,?) ON CONFLICT(key) DO UPDATE SET body=excluded.body',(option,dumps(edits)))
            self.approval_cache.clear()
        return self.cell_preview(key)

    def measured(self):
        """The squares measured in this scenario, whatever file is chosen."""
        with self.db() as db:return [json.loads(r[0]) for r in db.execute('SELECT body FROM grid_cells WHERE phase=? ORDER BY cell',(self.phase()['id'],))]
    def table_cells(self,table):
        """A correction file's rows in the shape the layer draws and applies.

        A file carries no model and no measurements: it is a decision already
        taken, so its squares are approved by definition and are marked as
        coming from a file, which is what lets them apply to any model.
        """
        result=[]
        for row in table['cells']:
            value={'lp1':row['lp1'],'lp2':row['lp2'],'count':row.get('count') or 0,
                   'source':'table','table':table['id'],'version':table['id'],
                   'approved_at':table['imported'],'model_version':None,'demo':None}
            result.append({'cell':row['cell'],'phase':self.phase()['id'],'polygon':self.grid.polygon(row['cell']),
                           'approved':value if row.get('reliable',True) else None,'proposal':value})
        return result
    def tables(self,active=None):
        """Every correction file held in this scenario, and which one is chosen.

        `active` chooses: a file's id, or an empty value to choose none, which
        shows the measured squares again instead of a file.
        """
        with self.lock,self.db() as db:
            if active is not None:
                chosen=str(active) or None
                if chosen and not db.execute('SELECT 1 FROM grid_tables WHERE id=?',(chosen,)).fetchone():
                    raise ValueError('Файл поправок не найден.')
                db.execute('INSERT INTO work_options VALUES(?,?) ON CONFLICT(key) DO UPDATE SET body=excluded.body',('grid_table',dumps(chosen)))
                self.approval_cache.clear()
            row=db.execute('SELECT body FROM work_options WHERE key=?',('grid_table',)).fetchone()
            chosen=json.loads(row[0]) if row else None
            items=[json.loads(body) for _,body in db.execute('SELECT id,body FROM grid_tables').fetchall()]
        items.sort(key=lambda item:item['imported'],reverse=True)
        return {'active':chosen,'tables':[{k:item[k] for k in ('id','name','file','delay1','delay2','imported')}|
                                          {'count':len(item['cells'])} for item in items]}
    def table(self):
        """The chosen correction file, whole, or nothing when none is chosen."""
        with self.db() as db:
            row=db.execute('SELECT body FROM work_options WHERE key=?',('grid_table',)).fetchone()
            chosen=json.loads(row[0]) if row else None
            if not chosen:return None
            found=db.execute('SELECT body FROM grid_tables WHERE id=?',(chosen,)).fetchone()
        return json.loads(found[0]) if found else None
    def table_import(self,data):
        """Take in a correction file and choose it.

        The file is kept whole in the scenario: it is the paper table the ship
        works by, and a layer that could be lost with the file it came from is
        no use at sea.
        """
        try:raw=base64.b64decode(data.get('content',''),validate=True)
        except Exception as exc:raise ValueError('Не удалось прочитать файл.') from exc
        if not raw:raise ValueError('Файл поправок пуст.')
        parsed=grid_table.read(raw,self.grid.check)
        name=str(data.get('name') or parsed['name'] or data.get('file') or '').strip()[:120]
        body={'id':uuid.uuid4().hex,'name':name or 'Поправки','file':str(data.get('file') or '')[:200],
              'delay1':parsed['delay1'],'delay2':parsed['delay2'],'cells':parsed['cells'],'imported':now()}
        with self.lock,self.db() as db:
            previous=next((json.loads(row[0]) for row in db.execute('SELECT body FROM grid_tables')
                           if body['file'] and json.loads(row[0]).get('file')==body['file']),None)
            if previous:
                body['id']=previous['id']
                db.execute('DELETE FROM work_options WHERE key=?',('grid_edits:table:'+body['id'],))
            db.execute('INSERT INTO grid_tables VALUES(?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',(body['id'],dumps(body)))
        result=self.tables(active=body['id'])
        return result|{'replaced':previous is not None}
    def table_remove(self,data):
        key=str(data.get('id',''))
        with self.lock,self.db() as db:
            if not db.execute('SELECT 1 FROM grid_tables WHERE id=?',(key,)).fetchone():
                raise ValueError('Файл поправок не найден.')
            selected=db.execute('SELECT body FROM work_options WHERE key=?',('grid_table',)).fetchone()
            db.execute('DELETE FROM grid_tables WHERE id=?',(key,))
            db.execute('DELETE FROM work_options WHERE key=?',('grid_edits:table:'+key,))
            if selected and json.loads(selected[0])==key:
                db.execute('UPDATE work_options SET body=? WHERE key=?',(dumps(None),'grid_table'))
            self.approval_cache.clear()
        return self.tables()
    def table_export(self,name=None,delays=None,effective=False):
        """The squares of this scenario as a correction file.

        This is the other end of the import: the squares measured here, written
        in the form the ship loads. Station delays go with them, because a
        correction is only valid against the delays it was left over from — and
        they are asked for rather than taken from the phase, because what stands
        on the station's dial is known to the operator and only becomes part of
        the phase when the phase is fixed. Without them the phase's delays are
        written, which is right only while nothing was removed at a station.
        """
        phase=self.phase()
        table=self.table() if effective else None
        delays=[number(value) for value in delays] if delays else [table['delay1'],table['delay2']] if table else [phase['delay1'],phase['delay2']]
        if any(abs(value-tenths(value))>1e-9 for value in delays):
            raise ValueError('Задержки станций — целые десятые микросекунды: станция мельче не принимает.')
        rows=[]
        for cell in (self.cells() if effective else self.measured()):
            # The file itself is the decision now: it is written ashore, read, and chosen
            # by hand. So a square goes out with the value it has, approved or merely
            # computed; what is still being measured this minute does not go out at all.
            value=cell.get('approved') or cell.get('proposal')
            if not value or value.get('pending'):continue
            rows.append({'cell':cell['cell'],'lp1':value['lp1'],'lp2':value['lp2'],'count':value.get('count'),'reliable':bool(cell.get('approved')) if effective else True})
        if not rows:raise ValueError('Нет рассчитанных квадратов для выгрузки.')
        title=name or (table['name'] if table else None) or f"{self.work.get('name') or 'Поправки'} — {phase['name']}"
        return title,grid_table.write(title,delays[0],delays[1],rows)
    def grid_rows(self,data,model):
        """Measurements ready for the grid: one combined residual per reading.

        Imported recordings keep raw lines of position only, so the reference is
        computed here instead of being read back. The phase, the model and the
        demo flag belong to the recording that holds the reading. Where a reading
        carries two receivers, their residuals are averaged, as the voyage report
        did instrument by instrument; where it carries one, that one is taken.

        A receiver reads its line of position a whole number of lanes away from
        the true one, and which lane it caught is its own business. The lane is
        chosen against the residual the district as a whole shows, not against
        zero: choosing needs an accuracy of half a lane, and across a district
        the residual varies by about a microsecond, so one district-wide norm is
        ample. A per-square norm was tried and is wrong — in a square where most
        rows are rubbish the norm lands on the rubbish and drags the rest to it.
        Shifting by whole lanes cannot bend a reading towards the norm: it only
        picks the lane, and what the correction is inside that lane still comes
        from the measurement. A reading that stays far from the norm under every
        lane is not a lane error but a bad reading, and the threshold drops it.
        """
        lanes=[model.get('lane1'),model.get('lane2')]
        limit=number(data.get('threshold',3)) if data.get('threshold') not in (None,'') else None
        if limit is not None and limit<=0:raise ValueError('Порог остатка должен быть положительным, в мкс.')
        for lane in lanes:
            if lane and limit is not None and limit>=number(lane)/2:
                raise ValueError('Порог остатка должен быть меньше половины дорожки.')
        with self.db() as db:
            recordings={key:json.loads(body) for key,body in db.execute('SELECT id,body FROM recordings').fetchall()}
        reference=Reference(model)
        def fold(residual,lane,expected):
            return residual if not lane else residual-round((residual-expected)/lane)*lane
        measured=[]
        for row in self.rows(data):
            record=recordings.get(row.get('recording'))
            if record is None or row.get('gnss_lat') is None or row.get('gnss_lon') is None:continue
            try:references=reference.calculate(row['gnss_lat'],row['gnss_lon'])
            except ValueError:continue
            measured.append((row,record,[[references[index]-row[field+str(index+1)]
                                          for field in ('lp','rns2_lp') if row.get(field+str(index+1)) is not None]
                                         for index in (0,1)]))
        norms=[]
        for index in (0,1):
            zeroed=[fold(value,lanes[index],0.) for _,_,residuals in measured for value in residuals[index]]
            norms.append(statistics.median(zeroed) if zeroed else 0.)
        result=[];folded=[0,0];dropped=[0,0]
        for row,record,residuals in measured:
            deltas=[]
            for index in (0,1):
                values=[]
                for value in residuals[index]:
                    kept=fold(value,lanes[index],norms[index])
                    if lanes[index] and abs(kept-value)>1e-9:folded[index]+=1
                    if limit is not None and abs(kept-norms[index])>limit:dropped[index]+=1;continue
                    values.append(kept)
                deltas.append(statistics.fmean(values) if values else None)
            if deltas[0] is None or deltas[1] is None:continue
            result.append(row|{'delta1':deltas[0],'delta2':deltas[1],'phase':record.get('phase'),
                               'model_version':record.get('model_version'),'demo':bool(record.get('demo')),
                               'crs':(record.get('model') or {}).get('crs')})
        return result,{'lane1':lanes[0],'lane2':lanes[1],'threshold':limit,
                       'norm1':round(norms[0],4),'norm2':round(norms[1],4),
                       'folded1':folded[0],'folded2':folded[1],
                       'dropped1':dropped[0],'dropped2':dropped[1]}
    def build(self,data,model):
        with self.db() as db:
            saved=db.execute('SELECT body FROM work_options WHERE key=?',('grid_source_policy',)).fetchone()
        if saved and json.loads(saved[0]).get('mode')=='accepted-manifest':
            raise ValueError('Для этого сценария сетка строится по утверждённому реестру приборов. Загрузите файл, рассчитанный по этому реестру.')
        rows,folding=self.grid_rows(data,model)
        if not rows:raise ValueError('Выберите измерения с эталонными и принятыми ЛП.')
        if len({(r['phase'],r['model_version'],r['demo'],r.get('crs','legacy-unknown')) for r in rows})!=1:raise ValueError('Для слоя выберите один этап, модель и тип данных.')
        if rows[0]['model_version']!=fingerprint(model):raise ValueError('Модель измерений отличается от текущей модели.')
        if data.get('baseline','after') not in ('before','after'):raise ValueError('Выберите способ вычисления остатка.')
        common=[number(data.get('common1',0)),number(data.get('common2',0))] if data.get('baseline')=='before' else [0,0]
        # Only a tenth can have been removed at a station, so only a tenth can be
        # declared here. A finer number would mean the squares were built against a
        # setting the station cannot hold.
        if any(abs(value-tenths(value))>1e-9 for value in common):
            raise ValueError('Снято на станциях — целые десятые микросекунды: станция мельче не принимает.')
        if data.get('baseline','after')=='after' and rows[0]['phase']!=self.phase()['id']:raise ValueError('Контрольные измерения должны относиться к текущему этапу задержек.')
        groups=defaultdict(list);outside=0
        for row in rows:
            try:groups[self.grid.key(row['gnss_lat'],row['gnss_lon'])].append(row)
            except ValueError:outside+=1
        if not groups:raise ValueError(f'Выбранные измерения вне {self.grid.radius/1000:g}-км района сетки этого сценария.')
        with self.lock,self.db() as db:
            for key,group in groups.items():
                proposal={'lp1':statistics.fmean(r['delta1'] for r in group)-common[0],'lp2':statistics.fmean(r['delta2'] for r in group)-common[1],'count':len(group),'sigma1':statistics.pstdev(r['delta1'] for r in group),'sigma2':statistics.pstdev(r['delta2'] for r in group),'rows':[r['id'] for r in group],'source_phase':group[0]['phase'],'baseline':data.get('baseline','after'),'common':common,'folding':folding,'created':now()}
                existing=db.execute('SELECT body FROM grid_cells WHERE cell=? AND phase=?',(key,self.phase()['id'])).fetchone()
                cell=json.loads(existing[0]) if existing else {'cell':key,'phase':self.phase()['id'],'approved':None,'polygon':self.grid.polygon(key)}
                cell|={'proposal':proposal,'model_version':fingerprint(model),'demo':group[0]['demo']}
                # Existing approvals are immutable snapshots until explicitly replaced.
                db.execute('INSERT INTO grid_cells VALUES(?,?,?) ON CONFLICT(cell,phase) DO UPDATE SET body=excluded.body',(key,self.phase()['id'],dumps(cell)))
        self.approval_cache.clear()
        return {'cells':self.measured(),'outside':outside,'folding':folding}
    def approve(self,data):
        with self.lock,self.db() as db:
            for key in data.get('cells',[]):
                row=db.execute('SELECT body FROM grid_cells WHERE cell=? AND phase=?',(key,self.phase()['id'])).fetchone()
                if not row:raise ValueError('Измеренный квадрат не найден.')
                cell=json.loads(row[0]);cell['approved']=dict(cell['proposal'])|{'version':uuid.uuid4().hex,'approved_at':now(),'model_version':cell['model_version'],'demo':cell['demo']} if data.get('approve',True) else None
                db.execute('UPDATE grid_cells SET body=? WHERE cell=? AND phase=?',(dumps(cell),key,self.phase()['id']))
        self.approval_cache.clear()
        return self.measured()
    def options(self,data=None):
        if data is not None:
            if data.get('position_source') not in ('gnss','rns'):raise ValueError('Выберите источник позиции для сетки.')
            self.settings={'apply':bool(data.get('apply')),'position_source':data['position_source']}
        return self.settings|{'mode':'calculate' if self.grid_capture else 'apply' if self.settings['apply'] else 'off','current_cell':self.grid_cell,'status':self.grid_status}
    def correct(self,row,model):
        with self.lock:return self._correct(row,model)

    def _correct(self,row,model):
        result={'correction_status':'Выключено','correction1':None,'correction2':None,'grid_version':None,'cell':None}
        if not self.settings['apply'] or row.get('lp1') is None:return result
        table=self.table()
        if table and any(abs(number(table['delay'+str(i)])-number(model['delay'+str(i)]))>1e-8 for i in (1,2)):
            return result|{'correction_status':'Задержки выбранного файла не совпадают с текущей РНС'}
        cache_key=(self.phase()['id'],fingerprint(model),bool(row.get('demo')))
        ref=Reference(model);matches=[]
        if cache_key not in self.approval_cache:
            compiled=[]
            for cell in self.cells():
                approval=cell.get('approved')
                # A square measured here applies only to the model and the kind of data it
                # came from. A square read from a correction file carries neither: the file
                # is a decision taken ashore, and it applies as it stands.
                if approval and all(approval.get(k) is not None for k in ('lp1','lp2')) and (approval.get('source')=='table' or
                                 (approval['model_version']==cache_key[1] and approval['demo']==cache_key[2])):
                    centre=self.grid.centre(cell['cell'])
                    compiled.append((cell,centre,ref.calculate(*centre)))
            self.approval_cache[cache_key]=compiled
        approved=self.approval_cache[cache_key]
        if self.settings['position_source']=='gnss':
            if row.get('gnss_lat') is None:return result|{'correction_status':'Нет ГНСС для выбора квадрата'}
            try:key=self.grid.key(row['gnss_lat'],row['gnss_lon'])
            except ValueError as exc:return result|{'correction_status':str(exc)}
            for c,centre,expected in approved:
                if c['cell']!=key:continue
                a=c['approved']
                try:matches.append((c,ref.solve(row['lp1']+a['lp1'],row['lp2']+a['lp2'],row['gnss_lat'],row['gnss_lon'])))
                except ValueError:continue
        else:
            precise=(row['dr_lat'],row['dr_lon']) if row.get('dr_lat') is not None else None
            if precise is None and row.get('rns_lat') is None:
                return result|{'correction_status':'Нет однозначной позиции РНС'}
            row_expected=ref.calculate(*precise) if precise is not None else None
            # Blind: every approved cell tried from its own centre, gate loose enough to
            # cover the whole cell (centre can be up to CELL*sqrt(2)/2 from any point in
            # it). Precise (DR/GNSS-derived): a single candidate cell by grid key, tight
            # ~80 m self-consistency gate (real measurement/model noise, not cell size).
            def scan(items,blind):
                found=[]
                for c,centre,cell_expected in items:
                    a=c['approved']
                    reference_point=centre if blind else precise
                    expected=cell_expected if blind else row_expected
                    threshold=(self.grid.span(c['cell'])*1.6 if blind else 80)/number(model['speed'])
                    if any(abs(expected[i]-(row['lp1' if i==0 else 'lp2']+a['lp1' if i==0 else 'lp2']))>threshold for i in (0,1)):continue
                    try:
                        position=ref.solve(row['lp1']+a['lp1'],row['lp2']+a['lp2'],*reference_point)
                        if self.grid.key(position['lat'],position['lon'])!=c['cell']:continue
                        found.append((c,position))
                    except ValueError:continue
                return found
            if precise is not None:
                try:key=self.grid.key(*precise)
                except ValueError as exc:return result|{'correction_status':str(exc)}
                matches=scan([item for item in approved if item[0]['cell']==key],blind=False)
                # A DR estimate can drift beyond the tight gate; fall back to the blind
                # scan rather than refusing a correction DR-less operation would still find.
                if not matches:matches=scan(approved,blind=True)
            else:
                matches=scan(approved,blind=True)
        if len(matches)!=1:return result|{'correction_status':'Неоднозначный квадрат' if matches else 'Нет утверждённой поправки'}
        c,p=matches[0];a=c['approved']
        result|={'correction_status':'Применена','cell':c['cell'],'correction1':a['lp1'],'correction2':a['lp2'],'grid_version':a['version'],'corrected_lp1':row['lp1']+a['lp1'],'corrected_lp2':row['lp2']+a['lp2'],'corrected_lat':p['lat'],'corrected_lon':p['lon']}
        if row.get('gnss_lat') is not None:result|={'corrected_'+k:v for k,v in vector(row['gnss_lat'],row['gnss_lon'],p['lat'],p['lon']).items()}
        return result
    # How much closer to the known place one crossing must be than the other before it
    # is accepted. The crossings of these two hyperbolas lie tens of kilometres apart,
    # so a margin of this size is cleared easily when the known place is real and is
    # not cleared when the two are genuinely indistinguishable.
    SEPARATION=10000
    def autonomous(self,lp1,lp2,model,near=None):
        """A position from the two lines of position alone.

        Two hyperbolas cross twice, and the district can no longer tell the
        crossings apart: it spans a sea now, so both fall inside it. What tells
        them apart is the place already known — a dead-reckoning estimate, the
        previous solution, otherwise the centre of the district, which is where
        the scenario says the work happens. The crossing nearest that place wins,
        and only if it is nearer by a clear margin; the district still says which
        crossings are worth considering at all.
        """
        ref=Reference(model);solutions=[]
        known=tuple(near) if near else self.grid.position(0,0)
        for seed in [known]+[self.grid.position(x,y) for x,y in ((-30000,-30000),(30000,-30000),(-30000,30000),(30000,30000))]:
            try:
                p=ref.solve(lp1,lp2,*seed);self.grid.xy(p['lat'],p['lon'])
                if not any(SK42_GEODESIC.Inverse(p['lat'],p['lon'],q['lat'],q['lon'])['s12']<1 for q in solutions):solutions.append(p)
            except ValueError:continue
        if not solutions:raise ValueError('Автономное решение вне района сценария. Проверьте центр района и ЛП.')
        solutions.sort(key=lambda p:SK42_GEODESIC.Inverse(*known,p['lat'],p['lon'])['s12'])
        if len(solutions)>1:
            gap=[SK42_GEODESIC.Inverse(*known,p['lat'],p['lon'])['s12'] for p in solutions[:2]]
            if gap[1]-gap[0]<self.SEPARATION:
                raise ValueError('Автономное решение неоднозначно: линии положения пересекаются дважды, и оба места равно близки. Укажите счислимое место.')
        return solutions[0]
