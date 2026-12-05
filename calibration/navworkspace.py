"""Work-owned route document, editable independently of the measurement process."""
import copy
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
import uuid

DEFAULT_DISPLAY = {role: {'visible': True, 'color': color, 'width': 5, 'line': 'solid', 'layer':'base'} for role, color in [('gnss', '#125c78'), ('rns', '#b35729'), ('rns2', '#ffffff')]}
RECORDING_INTERVALS = (1, 3, 5, 10, 30, 60, 180, 300, 600)


def validate_line_style(style, layer_ids):
    if not isinstance(style, dict) or style.get('layer', 'base') not in layer_ids:
        raise ValueError('Слой пути не найден.')
    if (not isinstance(style.get('visible', True), bool)
            or not re.fullmatch(r'#[0-9a-fA-F]{6}', str(style.get('color', '')))
            or style.get('width') not in (1, 2, 3, 4, 5)
            or style.get('line') not in ('solid', 'dashed', 'dotted')):
        raise ValueError('Проверьте отображение линий приборов.')


def text(value, limit, required=False):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError('Проверьте название или описание.')
    return value.strip()


def validate(document):
    routes, points = document.get('routes'), document.get('points')
    if not isinstance(routes, list) or not isinstance(points, list) or len(routes)>1000 or len(points)>10000:
        raise ValueError('Слишком много маршрутов или точек.')
    ids=set()
    route_names=set()
    for route_index, route in enumerate(routes):
        if not route.get('deleted'):
            name=text(route.get('name'),80,True).casefold()
            if name in route_names: raise ValueError('Маршруты с одинаковыми именами невозможны.')
            route_names.add(name)
        if not isinstance(route.get('visible',True),bool):raise ValueError('Проверьте видимость маршрута.')
        if not isinstance(route.get('manager_order',route_index+1),int) or not 1<=route.get('manager_order',route_index+1)<=100000:raise ValueError('Проверьте порядок маршрута.')
    point_names={}
    for item in routes+points:
        key=item.get('id')
        if not isinstance(key,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',key) or key in ids:
            raise ValueError('Некорректный идентификатор или дубликат.')
        ids.add(key)
        text(item.get('name'),80)
        text(item.get('description',''),2000)
        if not isinstance(item.get('deleted',False),bool):raise ValueError('Некорректное состояние объекта.')
    layers=document.get('layers',[])
    if not isinstance(layers,list) or len(layers)>1000:raise ValueError('Слишком много слоёв.')
    layer_ids={'base'}
    for layer in layers:
        key=layer.get('id')
        if not isinstance(key,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',key) or key in ids or key=='base':raise ValueError('Некорректный идентификатор слоя.')
        ids.add(key);layer_ids.add(key)
        text(layer.get('name'),80,True)
        text(layer.get('description',''),2000)
        if not isinstance(layer.get('visible',True),bool):raise ValueError('Проверьте видимость слоя.')
    for item in routes+points:
        if item.get('layer','base') not in layer_ids:raise ValueError('Слой объекта не найден.')
    route_ids={r['id'] for r in routes if not r.get('deleted')}
    for p in points:
        if not p.get('deleted') and p.get('route') is not None and p['route'] not in route_ids:
            raise ValueError('Маршрут точки не найден.')
        route=next((r for r in routes if r['id']==p.get('route')),None)
        if route and (route.get('layer','base')!=p.get('layer','base')):
            raise ValueError('Маршрут и точка должны быть на одном слое.')
        for key,limit in [('lat',85),('lon',180)]:
            n=p.get(key)
            if isinstance(n,bool) or not isinstance(n,(int,float)) or not math.isfinite(n) or abs(n)>limit:raise ValueError('Проверьте координаты СК-42: широта −85…85°, долгота −180…180°.')
        symbol=str(p.get('symbol',''))
        if not re.fullmatch(r'(circle|square|diamond|flag|triangle|star|pin|anchor|buoy)(?:#[0-9a-fA-F]{6})?',symbol.replace(':','')):
            raise ValueError('Проверьте значок точки.')
        if not p.get('deleted'):
            text(p.get('name'),80,p.get('route') is None)
            names=point_names.setdefault(p['route'],set())
            name=p['name'].casefold()
            if name and name in names: raise ValueError('Точки одного маршрута не могут иметь одинаковые имена.')
            if name:names.add(name)
        text(p.get('description',''),2000)
        text(p.get('created_at',''),40)
        if not isinstance(p.get('order'),int) or not 1<=p['order']<=100000:raise ValueError('Проверьте порядок точки.')
        if not isinstance(p.get('manager_order', p['order']), int) or not 1<=p.get('manager_order', p['order'])<=100000:raise ValueError('Проверьте порядок точки в диспетчере.')
        if not isinstance(p.get('visible', True), bool) or not isinstance(p.get('show_label', False), bool):raise ValueError('Проверьте отображение точки.')
    display=document.get('display',{})
    for role in ('gnss','rns'):
        style=display.get(role,{})
        validate_line_style(style, layer_ids)
    paths=document.get('paths',[])
    if not isinstance(paths,list) or len(paths)>1000:raise ValueError('Слишком много путей.')
    clean_paths=[]
    for path in paths:
        key=path.get('id')
        if not isinstance(key,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',key) or key in ids:raise ValueError('Некорректный идентификатор пути.')
        ids.add(key);name=text(path.get('name'),80,True);session=text(path.get('session'),100,True);description=text(path.get('description',''),2000)
        if path.get('layer','base') not in layer_ids:raise ValueError('Слой пути не найден.')
        if not isinstance(path.get('visible',True),bool) or not isinstance(path.get('deleted',False),bool):raise ValueError('Проверьте отображение пути.')
        styles=copy.deepcopy(path.get('styles') or DEFAULT_DISPLAY)
        for role in ('gnss','rns','rns2'):
            styles.setdefault(role,copy.deepcopy(DEFAULT_DISPLAY[role]));styles[role]['layer']=path.get('layer','base');validate_line_style(styles[role],layer_ids)
        interval=path.get('interval',1);position_source=path.get('position_source','auto')
        datum=path.get('coordinate_datum','sk42');coordinate_format=path.get('coordinate_format','dms')
        if datum not in ('sk42','wgs84'):raise ValueError('Проверьте систему координат трека.')
        if coordinate_format not in ('dd','dm','dms'):raise ValueError('Проверьте формат координат трека.')
        show_label=path.get('show_label',False)
        if not isinstance(show_label,bool):raise ValueError('Проверьте подпись трека.')
        geometric_factor_enabled=path.get('geometric_factor_enabled',False)
        if not isinstance(geometric_factor_enabled,bool):raise ValueError('Проверьте настройку геометрического фактора.')
        if interval not in RECORDING_INTERVALS:raise ValueError('Выберите допустимую дискретность записи трека.')
        if position_source not in ('auto','gnss','rns'):raise ValueError('Проверьте источник позиции трека.')
        clean_paths.append({'id':key,'name':name,'description':description,'show_label':show_label,'session':session,'layer':path.get('layer','base'),'visible':path.get('visible',True),'deleted':path.get('deleted',False),'interval':interval,'position_source':position_source,'coordinate_datum':datum,'coordinate_format':coordinate_format,'geometric_factor_enabled':geometric_factor_enabled,'styles':styles})
    active_path_ids={path['id'] for path in clean_paths if not path['deleted']}
    current_path=document.get('current_path')
    if current_path is not None and current_path not in active_path_ids:raise ValueError('Текущий трек не найден.')
    display=copy.deepcopy(display)
    for role in ('gnss','rns'):display[role].setdefault('layer','base')
    return {'routes':[{k:r.get(k,{'deleted':False,'layer':'base','visible':True,'manager_order':index+1}.get(k,'')) for k in ('id','name','description','deleted','layer','visible','manager_order')} for index,r in enumerate(routes)],
            'points':[{k:p.get(k,{'route':None,'description':'','created_at':'','deleted':False,'layer':'base','visible':True,'show_label':False,'manager_order':p.get('order',1)}.get(k)) for k in ('id','name','lat','lon','route','description','created_at','symbol','order','manager_order','deleted','layer','visible','show_label')} for p in points], 'layers':[{'id':l['id'],'name':l['name'].strip(),'description':text(l.get('description',''),2000),'visible':l.get('visible',True)} for l in layers], 'paths':clean_paths, 'current_path':current_path, 'display':display}


class MapWorkspace:
    def __init__(self,directory,initial_points=None):
        self.directory=Path(directory)
        if not self.directory.is_dir():raise ValueError('Каталог сценария не найден.')
        self.path=self.directory/'navigation.json'
        self.initial_points=initial_points

    def read(self):
        if self.path.exists():return json.loads(self.path.read_text(encoding='utf-8'))
        points=[]
        existing=self.initial_points
        dbpath=self.directory/'project.sqlite3'
        if existing is None:
            existing=[]
            if dbpath.exists():
                with sqlite3.connect(str(dbpath)) as db:
                    db.execute('PRAGMA query_only=ON')
                    if db.execute("SELECT 1 FROM sqlite_master WHERE name='waypoints'").fetchone():
                        existing=[json.loads(row[0]) for row in db.execute('SELECT body FROM waypoints ORDER BY rowid')]
        for p in existing:
            if p.get('crs')=='EPSG:4284':points.append({k:p[k] for k in ('id','name','lat','lon','symbol','order','deleted')}|{'route':None,'description':''})
        return {'revision':0,'routes':[],'points':points,'layers':[],'paths':[],'current_path':None,'display':copy.deepcopy(DEFAULT_DISPLAY)}

    def save(self,data):
        clean=validate(data)
        lock=self.directory/'navigation.lock'
        fd=None
        for _ in range(50):
            try:fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);break
            except FileExistsError:time.sleep(.02)
        if fd is None:raise ValueError('Карта занята другим окном. Повторите сохранение.')
        temporary=self.directory/('navigation-'+uuid.uuid4().hex+'.tmp')
        try:
            current=self.read()
            if data.get('revision')!=current['revision']:raise ValueError('Карта изменена в другом окне. Обновите карту; введённые поля сохранены.')
            clean['revision']=current['revision']+1
            with temporary.open('w',encoding='utf-8') as out:
                json.dump(clean,out,ensure_ascii=False,allow_nan=False);out.flush();os.fsync(out.fileno())
            os.replace(temporary,self.path)
            return clean
        finally:
            os.close(fd);lock.unlink(missing_ok=True);temporary.unlink(missing_ok=True)


if __name__=='__main__':
    try:
        request=json.load(sys.stdin);mode=sys.argv[2] if len(sys.argv)>2 else 'auto'
        store=MapWorkspace(sys.argv[1],request.get('legacy',[]) if mode=='read' else None)
        result=store.read() if mode=='read' or request is None else store.save(request)
        print(json.dumps(result,ensure_ascii=True,allow_nan=False))
    except (ValueError,OSError,KeyError,TypeError,sqlite3.Error) as error:
        print(json.dumps({'error':str(error)},ensure_ascii=True));sys.exit(1)
