"""Offline raster charts, waypoints and independent GNSS and RNS tracks."""
import json
import math
from pathlib import Path
import re
import sqlite3
import uuid


class Navigation:
    def __init__(self, data, chart_storage=None):
        self.data = data
        self.chart_storage=chart_storage or data
        self.charts = self.chart_storage/'charts'
        self.charts.mkdir(exist_ok=True)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS waypoints (id TEXT PRIMARY KEY, body TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS track (id INTEGER PRIMARY KEY, session TEXT, body TEXT NOT NULL)')
        with self.catalog_db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS charts (id TEXT PRIMARY KEY, body TEXT NOT NULL)')

    def catalog_db(self):
        return sqlite3.connect(self.chart_storage/'project.sqlite3',timeout=10)

    def db(self):
        return sqlite3.connect(self.data/'project.sqlite3', timeout=10)

    def fix(self, fix, session, demo, role='gnss', segment=1):
        body = {k: fix[k] for k in ('lat', 'lon', 'time')}
        if role not in ('gnss','rns'):raise ValueError('Неизвестный источник трека.')
        body['role'] = role
        body['demo'] = bool(demo)
        body['segment'] = segment
        body['crs']='EPSG:4284'
        with self.db() as db:
            db.execute('INSERT INTO track(session,body) VALUES (?,?)', (session, json.dumps(body)))

    def snapshot(self, after=0):
        with self.db() as db:
            points = [json.loads(r[0]) for r in db.execute('SELECT body FROM waypoints ORDER BY rowid')]
            rows = list(db.execute('SELECT id,session,body FROM track WHERE id>? ORDER BY id DESC LIMIT 10000', (after,)))
        with self.catalog_db() as db:
            charts = [json.loads(r[0]) for r in db.execute('SELECT body FROM charts ORDER BY rowid')]
        return {'waypoints': points, 'track': [json.loads(body)|{'id': i, 'session': session} for i, session, body in reversed(rows)], 'charts': charts}

    def waypoint(self, data):
        action = data.get('action', 'save')
        with self.db() as db:
            old = db.execute('SELECT body FROM waypoints WHERE id=?', (str(data.get('id', '')),)).fetchone()
            if action in ('remove', 'undo'):
                if not old:
                    raise ValueError('Точка не найдена.')
                body = json.loads(old[0]); body['deleted'] = action == 'remove'
            else:
                name = str(data.get('name', '')).strip()
                lat, lon = float(str(data['lat']).replace(',', '.')), float(str(data['lon']).replace(',', '.'))
                if not name or len(name)>80 or not math.isfinite(lat+lon) or not -85<=lat<=85 or not -180<=lon<=180:
                    raise ValueError('Введите название до 80 символов, широту −85…85 и долготу −180…180°.')
                color=str(data.get('color','#125c78'));line_color=str(data.get('line_color',color));symbol=data.get('symbol','circle');line=data.get('line','none');order=int(data.get('order',1))
                if not re.fullmatch(r'#[0-9a-fA-F]{6}',color) or not re.fullmatch(r'#[0-9a-fA-F]{6}',line_color) or symbol not in ('circle','square','diamond','flag') or line not in ('none','solid','dashed') or not 1<=order<=100000:
                    raise ValueError('Проверьте цвет, вид метки, линию и порядок маршрута.')
                if data.get('id') and not old:
                    raise ValueError('Точка не найдена.')
                body = {'crs':'EPSG:4284','id': data.get('id') or uuid.uuid4().hex, 'name': name, 'lat': lat, 'lon': lon, 'deleted': False,'color':color,'line_color':line_color,'symbol':symbol,'line':line,'order':order}
            db.execute('INSERT INTO waypoints VALUES (?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body', (body['id'], json.dumps(body, ensure_ascii=False)))
        return body

    def chart_db(self, chart_id):
        if not re.fullmatch('[a-f0-9]{32}', chart_id):
            raise ValueError('Карта не найдена.')
        path = self.charts/(chart_id+'.mbtiles')
        if not path.is_file():
            raise ValueError('Карта не найдена.')
        return sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)

    def import_chart(self, source, length, name):
        if not 0 < length <= 2*1024**3:
            raise ValueError('Размер MBTiles должен быть от 1 байта до 2 ГБ.')
        chart_id = uuid.uuid4().hex
        path = self.charts/(chart_id+'.mbtiles')
        try:
            with path.open('wb') as out:
                left = length
                while left:
                    chunk = source.read(min(left, 1024**2))
                    if not chunk:
                        raise ValueError('Загрузка прервана. Выберите файл заново.')
                    out.write(chunk); left -= len(chunk)
            with self.chart_db(chart_id) as db:
                metadata = dict(db.execute('SELECT name,value FROM metadata'))
                row = db.execute('SELECT tile_data FROM tiles LIMIT 1').fetchone()
                if not row:
                    raise ValueError('В карте нет тайлов.')
                self.image_type(row[0])
                levels = db.execute('SELECT MIN(zoom_level),MAX(zoom_level) FROM tiles').fetchone()
                if not 0 <= levels[0] <= levels[1] <= 24:
                    raise ValueError('Недопустимый масштаб карты.')
                bounds = [float(v) for v in metadata.get('bounds', '-180,-85,180,85').split(',')]
                if len(bounds)!=4 or not all(math.isfinite(v) for v in bounds) or not (-180<=bounds[0]<bounds[2]<=180 and -85.1<=bounds[1]<bounds[3]<=85.1):
                    raise ValueError('Некорректные границы MBTiles.')
                if metadata.get('scheme', 'tms').lower() != 'tms':
                    raise ValueError('Нужен MBTiles с нумерацией TMS.')
            chart = {'id': chart_id, 'name': str(metadata.get('name') or name)[:150], 'minzoom': levels[0], 'maxzoom': levels[1], 'bounds': bounds, 'attribution': str(metadata.get('attribution', 'Локальная карта'))[:1000]}
            with self.catalog_db() as db:
                db.execute('INSERT INTO charts VALUES (?,?)', (chart_id, json.dumps(chart, ensure_ascii=False)))
            return chart
        except (sqlite3.Error, ValueError, OSError) as exc:
            path.unlink(missing_ok=True)
            raise ValueError('Не удалось открыть растровую MBTiles: '+str(exc)) from exc

    @staticmethod
    def image_type(data):
        if data.startswith(b'\x89PNG\r\n\x1a\n'): return 'image/png'
        if data.startswith(b'\xff\xd8\xff'): return 'image/jpeg'
        if data.startswith(b'RIFF') and data[8:12] == b'WEBP': return 'image/webp'
        raise ValueError('Поддерживаются растровые MBTiles: PNG, JPEG, WebP. Векторные PBF пока не поддерживаются.')

    def tile(self, chart_id, z, x, y):
        if not 0<=z<=24 or not 0<=x<2**z or not 0<=y<2**z:
            raise ValueError('Некорректный адрес тайла.')
        with self.chart_db(chart_id) as db:
            row = db.execute('SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? AND tile_row=? LIMIT 1', (z, x, 2**z-1-y)).fetchone()
        return (row[0], self.image_type(row[0])) if row else (b'', 'image/png')
