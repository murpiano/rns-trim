"""Data of the "Обсчёт" tab: rows of several scenarios, exclusions, weather log, presets.

Measurements are only read. Everything the tab remembers lives in its own table
of the open scenario, so recordings, analysis and corrections are not affected.
"""
from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
import uuid
from .geometry import number, Reference
from .workflow import dumps, now, vector, geometric_factor
from .coordinates import Coordinates
import math
import statistics

COLUMNS = ('utc', 'source_time', 'segment', 'point', 'phase', 'demo', 'gnss_lat', 'gnss_lon', 'rns_lat', 'rns_lon', 'rns2_lat', 'rns2_lon',
           'ref1', 'ref2', 'lp1', 'lp2', 'delta1', 'delta2', 'rns2_lp1', 'rns2_lp2', 'rns2_delta1', 'rns2_delta2', 'rns2_north', 'rns2_east', 'rns2_bearing', 'rns2_distance', 'north', 'east', 'cog', 'sog',
           'receiver_lat', 'receiver_lon', 'model_version')
READABLE = {'/api/processing/sources', '/api/processing/state'}
LIMIT = 200000
WEATHER = {'temp': (-90, 60), 'pressure': (800, 1100), 'humidity': (0, 100), 'wind': (0, 100), 'wind_dir': (0, 360),
           'wave': (0, 30), 'visibility': (0, 100)}
RAIN = ('', 'нет', 'дождь', 'ливень', 'снег', 'туман', 'гроза')


def _measurement_time(value):
    """Match NMEA time of day only; do not confuse receipt time with simulation time."""
    if not value:return None
    value=str(value).strip()
    if 'T' in value:value=value.split('T',1)[1]
    value=value.replace(':','')
    if len(value)<6 or not value[:6].isdigit():return None
    return value[:6]


def _track_suspicions(rows, messages):
    """Annotate possible problems, without excluding or altering measurements."""
    def approximate_distance(a,b):
        # Local approximation is used only for the conservative jump warning.
        dy=math.radians(b[0]-a[0])*6371000
        dx=math.radians(b[1]-a[1])*6371000*math.cos(math.radians((a[0]+b[0])/2))
        return math.hypot(dx,dy)
    # missing-receiver-patch:start
    # Old tracks can lack quality flags even when individual receiver values are absent.
    for row in rows:
        for source, target, label in (('gnss_lat','gnss_view_lat','ГНСС: отсутствует широта.'),
                                      ('gnss_lon','gnss_view_lon','ГНСС: отсутствует долгота.'),
                                      ('receiver_lat','rns_view_lat','РНС: отсутствует широта.'),
                                      ('receiver_lon','rns_view_lon','РНС: отсутствует долгота.'),
                                      ('lp1','lp1','РНС: отсутствует ЛП1.'),
                                      ('lp2','lp2','РНС: отсутствует ЛП2.')):
            if source in row and row[source] is None:
                row.setdefault('suspicions',{}).setdefault(target,[]).append(label)
    # missing-receiver-patch:end
    by_time={}
    for index,row in enumerate(rows):
        if row.get('import_suspect'):
            row.setdefault('suspicions',{}).setdefault('import',[]).append('Строка была отмечена в импортированном файле.')
        if index and row.get('segment') != rows[index-1].get('segment'):
            row.setdefault('suspicions',{}).setdefault('segment',[]).append('Первая точка после возобновления записи.')
        for role,fields in (('gnss',('gnss_view_lat','gnss_view_lon','ref1','ref2','delta1','delta2','north','east','distance','bearing')),('rns',('rns_view_lat','rns_view_lon','lp1','lp2','delta1','delta2','north','east','distance','bearing')),('rns2',('rns2_view_lat','rns2_view_lon','rns2_lp1','rns2_lp2','rns2_delta1','rns2_delta2','rns2_north','rns2_east','rns2_distance','rns2_bearing'))):
            quality=row.get(role+'_quality')
            if quality in ('invalid','missing'):
                reason=('ГНСС' if role=='gnss' else 'РНС 2' if role=='rns2' else 'РНС 1')+(': приёмник пометил данные как недостоверные.' if quality=='invalid' else ': нет свежих данных на момент записи.')
                for field in fields:row.setdefault('suspicions',{}).setdefault(field,[]).append(reason)
        key=_measurement_time(row.get('source_time') or row.get('utc'))
        if key:by_time.setdefault(key,[]).append(row)
    for message in messages:
        if message.get('checksum_valid') is not True or message.get('fix_valid') is not False:continue
        key=_measurement_time(message.get('source_time'))
        matches=by_time.get(key,[])
        if len(matches)!=1:continue
        role=message.get('role')
        if role not in ('gnss','rns'):continue
        target=matches[0]
        for field in (('gnss_view_lat','gnss_view_lon') if role=='gnss' else ('rns_view_lat','rns_view_lon')):
            target.setdefault('suspicions',{}).setdefault(field,[]).append(f'{role.upper()}: сообщение с тем же временем помечено приёмником как недостоверное.')
    # Compare a sample with a small, symmetric local window; do not cross pauses.
    # A robust median and median absolute deviation tolerate a few noisy readings.
    for i,row in enumerate(rows):
        neighbors=[rows[j] for j in range(max(0,i-3),min(len(rows),i+4)) if j!=i and rows[j].get('segment')==row.get('segment')]
        if len(neighbors)<4 or i==0 or i==len(rows)-1:continue
        if rows[i-1].get('segment')!=row.get('segment') or rows[i+1].get('segment')!=row.get('segment'):continue
        for field,label,floor in (('delta1','Δ ЛП1',0.1),('delta2','Δ ЛП2',0.1)):
            value=row.get(field)
            samples=[r[field] for r in neighbors if isinstance(r.get(field),(int,float)) and math.isfinite(r[field])]
            if not isinstance(value,(int,float)) or not math.isfinite(value) or len(samples)<4:continue
            center=statistics.median(samples)
            mad=statistics.median(abs(x-center) for x in samples)
            threshold=max(floor,6*1.4826*mad)
            if abs(value-center)>threshold:
                reason=f'{label}: отклонение от медианы соседних измерений {abs(value-center):.3f} мкс (порог {threshold:.3f} мкс).'
                for target in (field,'lp'+field[-1]):row.setdefault('suspicions',{}).setdefault(target,[]).append(reason)
        prev,nxt=rows[i-1],rows[i+1]
        points=[(r.get('gnss_lat'),r.get('gnss_lon')) for r in (prev,row,nxt)]
        if all(isinstance(v,(int,float)) and math.isfinite(v) for point in points for v in point):
            a,b,c=points
            if all(-90<=p[0]<=90 and -180<=p[1]<=180 for p in points):
                span=approximate_distance(a,c);jump=min(approximate_distance(a,b),approximate_distance(b,c))
                if jump>max(100,6*span):
                    reason=f'ГНСС: одиночный скачок координат относительно соседних точек ({jump:.1f} м).'
                    for target in ('gnss_view_lat','gnss_view_lon'):row.setdefault('suspicions',{}).setdefault(target,[]).append(reason)


def _read(path):
    return closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=10))


def _database(app, work):
    key = work or app.work['id']
    if key not in {w['id'] for w in app.works.list()}:
        raise ValueError('Сценарий не найден.')
    return (app.works.root if key == 'legacy' else app.works.root/'works'/key)/'project.sqlite3'


def _store(app):
    db = sqlite3.connect(app.data/'project.sqlite3', timeout=10)
    db.execute('CREATE TABLE IF NOT EXISTS processing(key TEXT PRIMARY KEY, body TEXT NOT NULL)')
    return closing(db)


def sources(app):
    result = []
    for work in app.works.list():
        path = _database(app, work['id'])
        if not path.exists():
            continue
        try:
            with _read(path) as db:
                recordings = [json.loads(b) for (b,) in db.execute('SELECT body FROM recordings ORDER BY rowid')]
                phases = [json.loads(b) for (b,) in db.execute('SELECT body FROM phases ORDER BY id')]
        except sqlite3.Error:
            continue
        fields = ('id', 'name', 'count', 'demo', 'status', 'interval', 'phase', 'point', 'created', 'ended', 'model', 'model_version')
        current = work['id'] == app.work['id']
        rows = [{k: r.get(k) for k in fields} for r in recordings if r.get('count')]
        if rows or current:
            result.append({'id': '' if current else work['id'], 'name': work['name'], 'current': current, 'recordings': rows, 'phases': phases})
    result.sort(key=lambda w: not w['current'])
    return {'works': result, 'model': app.model(), 'phase': app.workflow.phase(), 'logger': app.workflow.status()}


def rows(app, data):
    result, left = [], LIMIT
    for item in data.get('items', []):
        work, recording, after = str(item.get('work', '')), str(item['recording']), int(item.get('after', 0))
        with _read(_database(app, work)) as db:
            found = db.execute('SELECT id,body FROM readings WHERE recording=? AND id>? ORDER BY id LIMIT ?', (recording, after, left+1)).fetchall()
        if len(found) > left:
            raise ValueError('Выбрано больше 200 000 измерений. Уменьшите число записей.')
        left -= len(found)
        parsed = [json.loads(body) for _, body in found]
        result.append({'work': work, 'recording': recording, 'id': [key for key, _ in found],
                       'columns': {c: [r.get(c) for r in parsed] for c in COLUMNS}})
    return {'items': result}

def track_analysis(app, data):
    """Recompute from recorded instrument values; never write measurements."""
    key=str(data.get('recording') or '')
    recording=next((r for r in app.workflow.recordings() if r['id']==key),None)
    if not recording:raise ValueError('Трек не найден.')
    choice=data.get('model','recorded')
    if choice!='recorded':raise ValueError('Доступна только модель РНС на момент записи.')
    model=recording.get('model');model_missing=bool(recording.get('import_model_missing'))
    if not model:raise ValueError('Для трека не сохранена модель РНС.')
    sigma=number(data.get('sigma',0.1))
    if sigma<0 or sigma>1e6:raise ValueError('Проверьте погрешность измерителя, мкс.')
    allowed={'ref1','ref2','delta1','delta2','north','east','bearing','distance','factor','estimated_rms','calculated_lat','calculated_lon','rns2_delta1','rns2_delta2','rns2_north','rns2_east','rns2_bearing','rns2_distance'}
    requested=data.get('fields',list(allowed))
    if not isinstance(requested,list) or any(k not in allowed for k in requested):raise ValueError('Проверьте выбранные показатели.')
    selected=set(requested)
    datums={role:data.get(role+'_datum','sk42') for role in ('gnss','rns')}
    if any(datum not in ('sk42','wgs84') for datum in datums.values()):raise ValueError('Выберите систему координат ГНСС и РНС.')
    saved_model=recording.get('model')
    if not saved_model:raise ValueError('Для трека не сохранены параметры преобразования координат.')
    converter=Coordinates(saved_model)
    reference=Reference(json.loads(dumps(model)))
    with app.workflow.db() as db:
        found=db.execute('SELECT id,body FROM readings WHERE recording=? ORDER BY id LIMIT ?', (key,LIMIT+1)).fetchall()
        raw={i:json.loads(body) for i,body in db.execute('SELECT reading,body FROM track_raw WHERE recording=?',(key,))}
        messages=[json.loads(body) for (body,) in db.execute("SELECT body FROM track_messages WHERE recording=? AND json_extract(body,'$.fix_valid')=0",(key,))]
    if len(found)>LIMIT:raise ValueError('В треке больше 200 000 измерений.')
    result=[]
    for ident,body in found:
        source=raw.get(ident) or json.loads(body)
        row={k:source.get(k) for k in ('utc','source_time','segment','gnss_lat','gnss_lon','gnss_raw_lat','gnss_raw_lon','gnss_input_datum','receiver_lat','receiver_lon','receiver_raw_lat','receiver_raw_lon','rns_input_datum','lp1','lp2','cog','sog','gnss_quality','rns_quality','rns2_lat','rns2_lon','rns2_raw_lat','rns2_raw_lon','rns2_input_datum','rns2_lp1','rns2_lp2','rns2_delta1','rns2_delta2','rns2_north','rns2_east','rns2_bearing','rns2_distance','rns2_quality','import_suspect')}
        for role,prefix in (('gnss','gnss'),('rns','receiver'),('rns2','rns2')):
            a,b=row[prefix+'_lat'],row[prefix+'_lon']
            if a is None or b is None:continue
            position=converter.convert(a,b) if datums['rns' if role=='rns2' else role]=='wgs84' else {'lat':a,'lon':b}
            row[role+'_view_lat'],row[role+'_view_lon']=position['lat'],position['lon']
        lat,lon=row['gnss_lat'],row['gnss_lon']
        if lat is not None and lon is not None:
            if not model_missing and (selected & {'ref1','ref2','delta1','delta2'} or row['lp1'] is not None or row['lp2'] is not None):
                row['ref1'],row['ref2']=reference.calculate(lat,lon)
                for i in (1,2):
                    if row['lp'+str(i)] is not None:row['delta'+str(i)]=row['ref'+str(i)]-row['lp'+str(i)]
            if not model_missing and selected & {'factor','estimated_rms'}:
                row['factor']=geometric_factor(lat,lon,model)
                if row['factor'] is not None:row['estimated_rms']=row['factor']*sigma*number(model['speed'])
            if not model_missing and selected & {'calculated_lat','calculated_lon'} and row['lp1'] is not None and row['lp2'] is not None:
                try:
                    position=reference.solve(row['lp1'],row['lp2'],lat,lon)
                    row['calculated_lat'],row['calculated_lon']=position['lat'],position['lon']
                except ValueError:pass
            if selected & {'north','east','bearing','distance'} and row['receiver_lat'] is not None and row['receiver_lon'] is not None:
                displacement=vector(lat,lon,row['receiver_lat'],row['receiver_lon'])
                row.update(north=displacement['north'],east=displacement['east'],bearing=displacement['bearing'],distance=displacement['distance'])
        if lat is not None and lon is not None:
            if not model_missing and (row.get('rns2_lp1') is not None or row.get('rns2_lp2') is not None):
                ref1,ref2=reference.calculate(lat,lon)
                for i,ref in ((1,ref1),(2,ref2)):
                    if row.get('rns2_lp'+str(i)) is not None:row['rns2_delta'+str(i)]=ref-row['rns2_lp'+str(i)]
            if row.get('rns2_lat') is not None and row.get('rns2_lon') is not None:
                displacement=vector(lat,lon,row['rns2_lat'],row['rns2_lon'])
                row.update({('rns2_'+key):value for key,value in displacement.items()})
        result.append({'id':ident}|row)
    _track_suspicions(result,messages)
    summary={}
    for field in ('delta1','delta2','north','east','distance','rns2_delta1','rns2_delta2','rns2_north','rns2_east','rns2_distance'):
        values=[r[field] for r in result if r.get(field) is not None]
        summary[field]={'count':len(values),'mean':sum(values)/len(values) if values else None,'rms':math.sqrt(sum(x*x for x in values)/len(values)) if values else None}
    for prefix in ('','rns2_'):
        north,east=summary[prefix+'north']['mean'],summary[prefix+'east']['mean']
        magnitude=math.hypot(north,east) if north is not None and east is not None else None
        summary[prefix+'mean_vector']={'count':summary[prefix+'north']['count'],'distance':magnitude,
                                'bearing':math.degrees(math.atan2(east,north))%360 if magnitude is not None and magnitude>1e-4 else None}
    return {'recording':{'id':key,'name':recording.get('name'),'created':recording.get('created'),'status':recording.get('status')},'emulator_parameters':recording.get('connection',{}).get('emulator_parameters'),'model':model,'model_missing':model_missing,'model_choice':choice,'datums':datums,'datum_operation':converter.operation,'sigma':sigma,'raw_recorded':bool(raw),'rows':result,'summary':summary}


def state(app):
    with _store(app) as db:
        found = db.execute('SELECT key,body FROM processing ORDER BY rowid').fetchall()
    weather, excluded, presets = [], [], []
    for key, body in found:
        kind, _, name = key.partition('|')
        body = json.loads(body)
        if kind == 'weather':
            weather.append(body | {'id': name})
        elif kind == 'x':
            work, _, row = name.rpartition('|')
            excluded.append({'work': work, 'id': int(row)} | body)
        elif kind == 'preset':
            presets.append(body | {'id': name})
    weather.sort(key=lambda w: w['utc'])
    return {'weather': weather, 'excluded': excluded, 'presets': presets}


def exclude(app, data):
    items = data.get('items', [])
    if len(items) > LIMIT:
        raise ValueError('Слишком много строк.')
    keys = [f'x|{str(i.get("work", ""))[:80]}|{int(i["id"])}' for i in items]
    with _store(app) as db, db:
        if data.get('all'):
            db.execute("DELETE FROM processing WHERE key LIKE 'x|%'")
        elif data.get('restore'):
            db.executemany('DELETE FROM processing WHERE key=?', [(k,) for k in keys])
        else:
            body = dumps({'reason': str(data.get('reason', '')).strip()[:100] or 'Вручную', 'created': now()})
            db.executemany('INSERT OR IGNORE INTO processing VALUES(?,?)', [(k, body) for k in keys])
    return {'excluded': state(app)['excluded']}


def observation(data):
    try:
        moment = datetime.fromisoformat(str(data.get('utc', '')).strip().replace('Z', '+00:00'))
    except ValueError:
        raise ValueError('Укажите дату и время UTC.')
    moment = moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    body = {'utc': moment.astimezone(timezone.utc).isoformat()}
    for key, (low, high) in WEATHER.items():
        value = data.get(key)
        if value is None or str(value).strip() == '':
            body[key] = None
            continue
        try:
            body[key] = number(value)
        except ValueError:
            raise ValueError(f'Не число: {value}')
        if not low <= body[key] <= high:
            raise ValueError(f'Значение {value} вне диапазона {low}…{high}.')
    rain = str(data.get('rain') or '').strip().lower()
    if rain not in RAIN:
        raise ValueError('Осадки: '+', '.join(RAIN[1:])+'.')
    return body | {'rain': rain, 'note': str(data.get('note') or '').strip()[:200]}


def weather(app, data):
    items = data.get('items', [])
    if len(items) > 20000:
        raise ValueError('Слишком много наблюдений.')
    prepared = []
    for index, item in enumerate(items, 1):
        try:
            prepared.append(('weather|'+(str(item.get('id') or '')[:40] or uuid.uuid4().hex), dumps(observation(item))))
        except ValueError as error:
            raise ValueError(f'Строка {index}: {error}' if len(items) > 1 else str(error))
    with _store(app) as db, db:
        db.executemany('DELETE FROM processing WHERE key=?', [('weather|'+str(i),) for i in data.get('delete', [])])
        db.executemany('INSERT INTO processing VALUES(?,?) ON CONFLICT(key) DO UPDATE SET body=excluded.body', prepared)
    return {'weather': state(app)['weather']}


def preset(app, data):
    with _store(app) as db, db:
        if data.get('delete'):
            db.execute('DELETE FROM processing WHERE key=?', ('preset|'+str(data['delete']),))
        else:
            name = str(data.get('name', '')).strip()[:60]
            if not name:
                raise ValueError('Введите название набора.')
            if not isinstance(data.get('settings'), dict):
                raise ValueError('Нет настроек.')
            for key, body in db.execute("SELECT key,body FROM processing WHERE key LIKE 'preset|%'").fetchall():
                if json.loads(body)['name'] == name:
                    db.execute('DELETE FROM processing WHERE key=?', (key,))
            db.execute('INSERT INTO processing VALUES(?,?)', ('preset|'+uuid.uuid4().hex, dumps({'name': name, 'settings': data['settings']})))
    return {'presets': state(app)['presets']}


def api(app, path, data):
    if path == '/api/processing/sources':
        return sources(app)
    if path == '/api/processing/state':
        return state(app)
    handler = {'rows': rows, 'track-analysis': track_analysis, 'exclude': exclude, 'weather': weather, 'preset': preset}.get(path.rsplit('/', 1)[-1])
    if not handler:
        raise ValueError('Неизвестная операция.')
    return handler(app, data)
