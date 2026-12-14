"""Reproducible, explicitly synthetic Kattegat scenario for exploring the UI."""
import copy
import base64
import json
import statistics
from collections import defaultdict
import gc
from datetime import datetime, timedelta, timezone
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil

from .coordinates import Coordinates
from .geometry import DEFAULT_MODEL, Reference, SK42_GEODESIC
from .navworkspace import MapWorkspace
from . import scenarios, grid_table

TAG = 'kattegat-demo-v3'
DESCRIPTION = 'Synthetic demonstration only. Fictional RNS stations and measurements; not for navigation.'
ROUTE = [(57.65, 11.10), (57.35, 11.45), (57.05, 11.60), (56.75, 11.70), (56.45, 11.70)]


def station_model():
    """Coastal demo triangle; route geometry is checked independently in tests."""
    model = copy.deepcopy(DEFAULT_MODEL)
    model.update(system_name='Kattegat Demo RNS', description=DESCRIPTION,
                 station_datum='wgs84', rns_datum='wgs84', rns2_datum='wgs84',
                 station_names={'master':'Demo Varberg', 'slave1':'Demo Skagen', 'slave2':'Demo Sjaellands Odde'})
    coords = Coordinates(model)
    for key, position in zip(('master','slave1','slave2'), [(57.10,12.25),(57.72,10.60),(55.97,11.38)]):
        model[key] = coords.convert(*position, inverse=True)
    for n in (1,2):
        a,b=model['master'],model['slave'+str(n)]
        model['base'+str(n)]=SK42_GEODESIC.Inverse(a['lat'],a['lon'],b['lat'],b['lon'])['s12']/model['speed']
    return model


def populate(app):
    model = station_model()
    app.api('/api/rns-systems/save', {'model':model})
    coords=Coordinates(model)
    points=[]
    for i, position in enumerate(ROUTE,1):
        points.append({'id':f'demo-waypoint-{i}', 'name':f'Kattegat {i:02d}',
                       **coords.convert(*position,inverse=True), 'route':'demo-route',
                       'symbol':'circle', 'order':i, 'visible':True, 'show_label':True,
                       'description':DESCRIPTION})
    record=app.workflow.start({'name':'Kattegat Demo Track', 'interval':60,
                              'geometric_factor_enabled':True, 'coordinate_datum':'wgs84'},model,demo=True)
    reference=Reference(model)
    start=datetime(2026,1,1,9,tzinfo=timezone.utc)
    legs=[SK42_GEODESIC.Inverse(a['lat'],a['lon'],b['lat'],b['lon']) for a,b in zip(points,points[1:])]
    total=sum(leg['s12'] for leg in legs)
    for i in range(361):
        remaining=total*i/360
        leg_index=0
        while leg_index<len(legs)-1 and remaining>legs[leg_index]['s12']:
            remaining-=legs[leg_index]['s12'];leg_index+=1
        a=points[leg_index];leg=legs[leg_index]
        pos=SK42_GEODESIC.Direct(a['lat'],a['lon'],leg['azi1'],remaining)
        lat,lon=pos['lat2'],pos['lon2']
        r1,r2=reference.calculate(lat,lon)
        d1=.12+.04*math.sin(i/17);d2=-.08+.03*math.cos(i/23)
        fix=reference.solve(r1-d1,r2-d2,lat,lon)
        raw=coords.convert(lat,lon);stamp=(start+timedelta(minutes=i)).isoformat()
        row={'utc':stamp,'source_time':stamp,'gnss_lat':lat,'gnss_lon':lon,
             'gnss_raw_lat':raw['lat'],'gnss_raw_lon':raw['lon'],'gnss_input_datum':'wgs84',
             'lp1':r1-d1,'lp2':r2-d2,'ref1':r1,'ref2':r2,'delta1':d1,'delta2':d2,
             'receiver_lat':fix['lat'],'receiver_lon':fix['lon'],
             'receiver_raw_lat':fix['lat'],'receiver_raw_lon':fix['lon'],'rns_input_datum':'sk42',
             'rns_lat':fix['lat'],'rns_lon':fix['lon'],'north':fix['north'],
             'east':fix['east'],'distance':fix['distance'],'demo':True,
             'cog':leg['azi1']%360,'sog':total/6/1852}
        row.update(rns2_lp1=row['lp1'],rns2_lp2=row['lp2'],rns2_lat=fix['lat'],rns2_lon=fix['lon'],rns2_delta1=d1,rns2_delta2=d2,rns2_distance=fix['distance'],rns2_north=fix['north'],rns2_east=fix['east'])
        app.workflow.write(row,clock=i*60)
    app.workflow.command('stop')
    add_correction_grid(app, record['id'])
    store=MapWorkspace(app.data);document=store.read()
    document.update(routes=[{'id':'demo-route','name':'Kattegat Demo Route','visible':True,'description':DESCRIPTION}],
                    points=points,paths=[{'id':'demo-track','name':'Kattegat Demo Track','session':record['id'],
                                          'visible':True,'show_label':True,'coordinate_datum':'wgs84','description':DESCRIPTION}])
    store.save(document)
    settings={'rns.instrument.gnss.name':'Demo GNSS','rns.instrument.rns.name':'Demo RNS',
              'rns.instrument.gnss.source':'emulator','rns.instrument.rns.source':'emulator',
              'rns.instrument.rns2.name':'Demo RNS 2','rns.instrument.rns2.source':'emulator','rns.emulator.selected-route':'demo-route',
              'rns.emulator.speed':'12','rns.emulator.time-scale':'50',
              'rns.emulator.gnss-datum':'wgs84','rns.emulator.rns.datum':'wgs84',
              'rns.emulator.rns.quantum':'0.04','rns.emulator.rns.bias1':'-0.12',
              'rns.emulator.rns.bias2':'0.08'}
    app.works.client_settings(app.work['id'],settings)


def add_correction_grid(app, recording=None):
    """Seed a synthetic table once; never replace the user's grid or choices."""
    marker = 'kattegat-demo-grid-v1'
    with app.workflow.db() as db:
        if db.execute('SELECT 1 FROM work_options WHERE key=?', (marker,)).fetchone():
            return
    if app.workflow.tables()['tables'] or app.workflow.measured():
        return
    if recording is None:
        if app.work.get('demo_template') != TAG:
            return
        paths = MapWorkspace(app.data).read()['paths']
        recording = next((p.get('session') for p in paths if p['id'] == 'demo-track'), None)
    if not recording:
        return
    rows = app.workflow.rows({'recordings': [recording]})
    if not rows or not all(row.get('demo') for row in rows):
        return
    groups = defaultdict(list)
    for row in rows:
        if any(row.get(field) is None for field in ('gnss_lat', 'gnss_lon', 'delta1', 'delta2')):
            continue
        try:
            key = app.workflow.grid.key(row['gnss_lat'], row['gnss_lon'])
        except ValueError:
            continue
        groups[key].append(row)
    if not groups:
        return
    cells = [{'cell': key, 'lp1': statistics.fmean(r['delta1'] for r in group),
              'lp2': statistics.fmean(r['delta2'] for r in group),
              'count': len(group), 'reliable': True} for key, group in sorted(groups.items())]
    name = 'Kattegat Demo Corrections (synthetic)'
    model = station_model()
    content = grid_table.write(name, model['delay1'], model['delay2'], cells).encode()
    app.workflow.table_import({'name': name, 'file': 'kattegat-demo-corrections.xml',
                               'content': base64.b64encode(content).decode()})
    with app.workflow.db() as db:
        db.execute('INSERT INTO work_options VALUES (?, ?)', (marker, json.dumps(True)))


def create(app):
    """Publish a complete demo without opening or modifying another scenario."""
    from .server import Application
    for work in app.works.list():
        if work.get('demo_template')==TAG:
            return work['id']
    with TemporaryDirectory(prefix='rns-kattegat-') as directory:
        draft=Application(Path(directory))
        try:
            centre=Coordinates(DEFAULT_MODEL).convert(57.05,11.60,inverse=True)
            work=draft.works.create({'name':'Kattegat Demo','description':DESCRIPTION,'area':'Kattegat',**centre})
            draft.open_work(work['id']);populate(draft);draft.close()
            target=app.storage/'works'/work['id']
            try:
                scenarios.copy(draft.data,target,portable=True)
                app.works.insert(work|{'name':app.works.free_name('Kattegat Demo'),
                                      'demo_template':TAG,'order':app.works.next_order()})
            except BaseException:
                shutil.rmtree(target,ignore_errors=True)
                raise
            return work['id']
        finally:
            draft.close()
            gc.collect()
