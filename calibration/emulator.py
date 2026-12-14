"""Route driven GNSS/RNS emulator with optional serial NMEA output."""
from datetime import datetime, timedelta, timezone
import json
import math
import random
import threading
import time

from geographiclib.geodesic import Geodesic

from .coordinates import Coordinates, CRS
from .geometry import Reference, number
from .live import sentence


def _coord(value, latitude):
    value = float(value)
    hemisphere = ('S' if value < 0 else 'N') if latitude else ('W' if value < 0 else 'E')
    value = abs(value); degree = int(value); minute = (value-degree)*60
    return f'{degree:02d}{minute:08.5f}' if latitude else f'{degree:03d}{minute:08.5f}', hemisphere


def _validate(config):
    route = config.get('route') or []
    physical_gnss=config.get('physical_gnss')
    if not (physical_gnss and len(route)==0) and not 1 <= len(route) <= 10000:
        raise ValueError('Маршрут должен содержать от 1 до 10 000 точек.')
    clean = []
    for index, point in enumerate(route, 1):
        lat, lon = number(point.get('lat')), number(point.get('lon'))
        if not -85 <= lat <= 85 or not -180 <= lon <= 180:
            raise ValueError(f'Точка {index}: координаты вне диапазона.')
        clean.append({'name': str(point.get('name') or f'Точка {index}')[:80], 'lat': lat, 'lon': lon,
                      **({'id': str(point['id'])} if point.get('id') else {})})
    speed = number(config.get('speed_knots', 8))
    multiplier = number(config.get('time_scale', 1))
    gnss_sigma = number(config.get('gnss_sigma', 5))
    quantum = number(config.get('rns_quantum', .34))
    if not .1 <= speed <= 80: raise ValueError('Скорость судна: 0,1…80 узлов.')
    if not .1 <= multiplier <= 100: raise ValueError('Ускорение времени: 0,1×…100×.')
    if not 0 <= gnss_sigma <= 100: raise ValueError('СКО ГНСС: 0…100 м.')
    if not 0 <= quantum <= 10: raise ValueError('Ошибка измерителя РНС: 0…10 мкс.')
    gnss_datum=str(config.get('gnss_datum','wgs84'));rns_datum=str(config.get('rns_datum','sk42'))
    if gnss_datum not in ('wgs84','sk42') or rns_datum not in ('wgs84','sk42'):
        raise ValueError('Выберите WGS-84 или СК-42 для каждого эмулятора.')
    start_time=config.get('start_time')
    if start_time:
        try:
            start_time=datetime.fromisoformat(str(start_time).replace('Z','+00:00'))
        except ValueError as exc:
            raise ValueError('Проверьте дату и время начала симуляции.') from exc
        if start_time.tzinfo is None:start_time=start_time.replace(tzinfo=timezone.utc)
        start_time=start_time.astimezone(timezone.utc)
    else:start_time=datetime.now(timezone.utc)
    return config | {'route': clean, 'speed_knots': speed, 'time_scale': multiplier,
                     'gnss_sigma': gnss_sigma, 'rns_quantum': quantum,
                     'bias1': number(config.get('bias1', 0)), 'bias2': number(config.get('bias2', 0)),
                     'gnss_datum':gnss_datum,'rns_datum':rns_datum,'start_time':start_time.isoformat()}


class Emulator:
    def __init__(self, capture, model_getter):
        self.capture, self.model_getter = capture, model_getter
        self.lock = threading.RLock(); self.stop_event = threading.Event(); self.thread = None
        self.state = {'status': 'stopped', 'route': [], 'position': None, 'target_index': -1, 'progress': 0, 'elapsed': 0,
                      'gnss_sent': 0, 'rns_sent': 0, 'rns2_sent': 0, 'error': None}
        self.route_version = 0
        self.writers = []

    def snapshot(self):
        with self.lock: return json.loads(json.dumps(self.state))

    def _capture_config(self, config):
        base_model=self.model_getter();model = base_model | {'gnss_datum':base_model.get('gnss_datum','wgs84') if config.get('physical_gnss') else config['gnss_datum'],'rns_datum':config['rns_datum'],'rns2_datum':config['rns_datum']}
        Reference(model); Coordinates(model)
        capture_config = {'emulator': True, 'physical_gnss':bool(config.get('physical_gnss')), 'rns2_emulated':bool(config.get('rns2_emulated')), 'model': model, 'tolerance': number(config.get('tolerance',2)),
                          'mapping': {'sentence':'MRRMA','time':0,'lp1':6,'lp2':7},
                          'gnss': (config['physical_gnss'] if config.get('physical_gnss') else {'port':'Эмулятор ГНСС'})}
        if config.get('rns_emulated', True): capture_config['rns'] = {'port':config.get('rns_receive_port') or 'Эмулятор РНС','baud':4800,'bits':8,'parity':'N','stop':1}
        if config.get('rns2_emulated', False): capture_config['rns2'] = {'port':'Эмулятор РНС 2','baud':4800,'bits':8,'parity':'N','stop':1}
        return capture_config

    def _ready_state(self, config, status='ready'):
        return {'status':status,'route':config['route'],'position':(config['route'][0] | {'cog':0}) if config['route'] else None,
                'target_index':1 if len(config['route']) > 1 else 0,
                'progress':0,'elapsed':0,'gnss_sent':0,'rns_sent':0,'rns2_sent':0,'error':None,
                'speed_knots':config['speed_knots'],'time_scale':config['time_scale'],
                'gnss_datum':config['gnss_datum'],'rns_datum':config['rns_datum'],
                'bias1':config['bias1'],'bias2':config['bias2'],'rns_quantum':config['rns_quantum'],'rns_emulated':bool(config.get('rns_emulated',True)),'gnss_emulated':not bool(config.get('physical_gnss')),
                'start_time':config['start_time'],'simulation_time':config['start_time']}

    def prepare(self, config):
        config = _validate(config)
        with self.lock:
            if self.state['status'] in ('running', 'paused'): raise ValueError('Эмуляция уже запущена.')
        if self.capture.state.get('running'):
            if not self.capture.state.get('emulator'): raise ValueError('Отключите текущие приборы перед подключением эмулятора.')
            self.stop()
        self.capture.start(self._capture_config(config))
        writers=[]
        try:
            writers=self._open_writers(config)
            receive=str(config.get('rns_receive_port','')).strip()
            if config.get('rns_emulated',True) and receive:
                if any(str(getattr(writer,'port','')).casefold()==receive.casefold() for writer in writers):raise ValueError('Порты передачи и приёма должны быть разными.')
                from .serial_transport import open_port
                port=open_port(receive,baudrate=4800,bytesize=8,parity='N',stopbits=1,timeout=.2)
                index=len(self.capture.ports);self.capture.ports.append(port)
                thread=threading.Thread(target=self.capture._read,args=('rns',port,index),daemon=True);self.capture.threads.append(thread);thread.start()
        except Exception:
            for writer in writers:writer.close()
            self.capture.stop(); raise
        with self.lock:
            self.writers = writers; self.config = config; self.route_version += 1; self.stop_event.clear(); self.thread = None
            self.state = self._ready_state(config)
        if config.get('physical_gnss'):
            with self.lock:
                self.state['status']='running';self.thread=threading.Thread(target=self._run_live,daemon=True);self.thread.start()
        else:self._emit_initial_position()
        return self.snapshot()

    def start(self, config):
        config = _validate(config)
        with self.lock:
            status = self.state['status']
            if status in ('running', 'paused'): raise ValueError('Эмуляция уже запущена.')
        if status not in ('ready','finished','error') or not self.capture.state.get('running'):
            self.prepare(config)
        with self.lock:
            self.config = config; self.stop_event.clear()
            self.state = self._ready_state(config, 'running')
            self.thread = threading.Thread(target=self._run, daemon=True); self.thread.start()
        return self.snapshot()

    def update(self, values):
        with self.lock:
            if self.state['status'] not in ('ready','running','paused'):raise ValueError('Эмулятор не подключён.')
            current_speed=self.config.get('speed_knots',8);current_multiplier=self.config.get('time_scale',1)
        speed=number(values.get('speed_knots',current_speed))
        multiplier=number(values.get('time_scale',current_multiplier))
        if not .1 <= speed <= 80:raise ValueError('Скорость судна: 0,1…80 узлов.')
        if not .1 <= multiplier <= 100:raise ValueError('Ускорение времени: 0,1×…100×.')
        bias1=number(values.get('bias1',self.config.get('bias1',0)));bias2=number(values.get('bias2',self.config.get('bias2',0)));quantum=number(values.get('rns_quantum',self.config.get('rns_quantum',.34)))
        if not 0 <= quantum <= 10:raise ValueError('Ошибка измерителя РНС: 0…10 мкс.')
        with self.lock:
            self.config.update(bias1=bias1,bias2=bias2,rns_quantum=quantum)
            self.state.update(bias1=bias1,bias2=bias2,rns_quantum=quantum)
            ready=self.state['status']=='ready'
            self.config['speed_knots']=speed;self.config['time_scale']=multiplier
            self.state['speed_knots']=speed;self.state['time_scale']=multiplier
        if ready and (self.config.get('rns_emulated',True) or self.config.get('rns2_emulated',False)) and not self.config.get('physical_gnss'):self._emit_initial_position()
        return self.snapshot()

    def update_route(self, route):
        with self.lock:
            status = self.state['status']
            if status not in ('running', 'paused'):
                raise ValueError('Эмулятор не запущен.')
            old_route = self.config['route']; target = self.state.get('target_index', 0)
            config = _validate(self.config | {'route': route})
            new_route = config['route']
            if len(old_route) != len(new_route):
                raise ValueError('Во время движения нельзя добавлять или удалять точки маршрута.')
            # Only the geometry of the passed legs is fixed: names and identifiers may
            # differ between the saved route and the one the map sends back.
            for index in range(min(target+1, len(old_route))):
                if (old_route[index]['lat'],old_route[index]['lon']) != (new_route[index]['lat'],new_route[index]['lon']):
                    raise ValueError('Текущую и пройденные точки маршрута нельзя изменять.')
            self.config = config; self.state['route'] = new_route; self.route_version += 1
        return self.snapshot()

    def command(self, action):
        with self.lock:
            if action == 'pause' and self.state['status']=='running': self.state['status']='paused'
            elif action == 'resume' and self.state['status']=='paused': self.state['status']='running'
            elif action == 'stop' and self.state['status'] in ('running','paused','finished','error'): pass
            else: raise ValueError('Команда не соответствует состоянию эмулятора.')
        if action == 'stop': self.reset()
        return self.snapshot()

    def reset(self):
        self.stop_event.set()
        if self.thread and self.thread is not threading.current_thread(): self.thread.join(timeout=3)
        with self.lock:
            if not hasattr(self, 'config') or not self.capture.state.get('running'):
                self.state['status']='stopped'
            else:
                self.state=self._ready_state(self.config)
            self.thread=None;self.stop_event.clear()
        if self.state['status']=='ready': self._emit_initial_position()
        return self.snapshot()

    def stop(self):
        self.stop_event.set()
        if self.thread and self.thread is not threading.current_thread(): self.thread.join(timeout=3)
        for writer in self.writers:
            try: writer.close()
            except OSError: pass
        self.writers=[]
        if self.capture.state.get('running'): self.capture.stop()
        with self.lock:
            self.state['status']='stopped';self.thread=None

    def _open_writers(self, config):
        from .serial_transport import open_output
        result=[]
        for role, baud in (('gnss',9600),('rns',4800)):
            port=str(config.get(role+'_port','')).strip()
            if port:
                if any(getattr(w,'port', '').casefold()==port.casefold() for w in result):
                    raise ValueError('Для ГНСС и РНС выберите разные выходные порты.')
                result.append(open_output(port, baudrate=int(config.get(role+'_baud',baud)), timeout=.2, role=role))
        return result

    def _emit(self, role, line):
        if role!='rns' or not self.config.get('rns_receive_port'):self.capture.consume(role, line)
        payload=(line+'\r\n').encode('ascii')
        for writer in self.writers:
            if getattr(writer,'role',None)==role: writer.write(payload)
        with self.lock: self.state[role+'_sent'] += 1

    def _emit_initial_position(self):
        truth=self.config['route'][0];model=self.capture.config['model'];coords=Coordinates(model)
        gnss=coords.convert(truth['lat'],truth['lon']) if self.config['gnss_datum']=='wgs84' else truth
        utc=datetime.fromisoformat(self.config['start_time']);stamp=utc.strftime('%H%M%S.%f')[:9];date=utc.strftime('%d%m%y')
        lat,ns=_coord(gnss['lat'],True);lon,ew=_coord(gnss['lon'],False)
        self._emit('gnss',sentence(f'GNGGA,{stamp},{lat},{ns},{lon},{ew},1,10,0.9,5.0,M,0.0,M,,') )
        self._emit('gnss',sentence(f'GNRMC,{stamp},A,{lat},{ns},{lon},{ew},0.000,0.000,{date},,,A'))
        if self.config.get('rns_emulated',True) or self.config.get('rns2_emulated',False):
            reference=Reference(model);lp1,lp2=reference.calculate(truth['lat'],truth['lon'])
            self._emit_rns(reference,coords,truth,lp1-self.config['bias1'],lp2-self.config['bias2'],0,0)

    def _emit_rns(self,reference,coords,truth,lp1,lp2,speed,cog):
        try:
            calculated=reference.solve(lp1,lp2,truth['lat'],truth['lon'])
            position=coords.convert(calculated['lat'],calculated['lon']) if self.config['rns_datum']=='wgs84' else calculated
            lat,ns=_coord(position['lat'],True);lon,ew=_coord(position['lon'],False)
            body=f'MRRMA,A,{lat},{ns},{lon},{ew},{lp1:.6f},{lp2:.6f},{speed:.3f},{cog:.3f},,A'
        except ValueError:
            body=f'MRRMA,V,,,,,{lp1:.6f},{lp2:.6f},{speed:.3f},{cog:.3f},,N'
        if self.config.get('rns_emulated',True): self._emit('rns',sentence(body))
        if self.config.get('rns2_emulated',False): self._emit('rns2',sentence(body))

    def _run_live(self):
        try:
            model=self.capture.config['model'];coords=Coordinates(model);reference=Reference(model);rnd=random.Random();previous=None
            while not self.stop_event.wait(.05):
                with self.capture.lock:
                    fix=dict(self.capture.latest) if self.capture.latest else None
                with self.lock:
                    bias1,bias2,quantum=(self.config[key] for key in ('bias1','bias2','rns_quantum'))
                if not fix or time.monotonic()-fix['received']>number(self.capture.config.get('tolerance',2)):continue
                signature=(fix['received'],bias1,bias2,quantum)
                if signature==previous:continue
                previous=signature;lp1,lp2=reference.calculate(fix['lat'],fix['lon'])
                lp1=lp1-bias1+(rnd.gauss(0,quantum) if quantum else 0);lp2=lp2-bias2+(rnd.gauss(0,quantum) if quantum else 0)
                self._emit_rns(reference,coords,fix,lp1,lp2,fix.get('sog') or 0,fix.get('cog') or 0)
                with self.lock:self.state['position']={'lat':fix['lat'],'lon':fix['lon'],'cog':fix.get('cog') or 0}
        except Exception as exc:
            with self.lock:self.state['status']='error';self.state['error']=str(exc)

    def _run(self):
        try:
            model=self.capture.config['model']; coords=Coordinates(model); reference=Reference(model)
            geod=Geodesic(6378245,1/298.3); route=self.config['route']; route_version=self.route_version; target_offset=0
            def route_legs(values):
                result=[]; length=0
                for a,b in zip(values,values[1:]):
                    inv=geod.Inverse(a['lat'],a['lon'],b['lat'],b['lon']); length+=inv['s12']; result.append((length,inv,a))
                return result,length
            legs,total=route_legs(route)
            distance=0.; simulation_elapsed=0.;last=time.monotonic();rnd=random.Random(self.config.get('seed',20261113));simulation_start=datetime.fromisoformat(self.config['start_time'])
            # The track is sampled once per simulated second, so acceleration changes how
            # fast the simulation runs, never the spacing of the recorded measurements.
            step=1.0; budget=0.; finished=False
            while not self.stop_event.is_set() and not finished:
                with self.lock:
                    status=self.state['status'];speed=self.config['speed_knots'];time_scale=self.config['time_scale'];current_version=self.route_version
                if status=='paused': self.stop_event.wait(.1); last=time.monotonic(); budget=0.; continue
                if current_version != route_version:
                    with self.lock:
                        route=self.config['route'];target=max(0,min(self.state.get('target_index',0),len(route)-1));current=self.state['position']
                    route=[{'name':'Текущее положение','lat':current['lat'],'lon':current['lon']},*route[target:]]
                    target_offset=target-1;legs,total=route_legs(route);distance=0.;route_version=current_version
                now=time.monotonic();delta=now-last;last=now
                budget+=delta*time_scale
                if budget<step:
                    self.stop_event.wait(max(.005,min(.05,(step-budget)/time_scale)))
                    continue
                while budget>=step and not self.stop_event.is_set():
                    budget-=step
                    simulation_elapsed+=step
                    distance+=step*speed*.514444
                    if distance>=total: distance=total
                    if not legs:
                        truth={'lat':route[0]['lat'],'lon':route[0]['lon']}; cog=0.
                    else:
                        previous=0.; leg=legs[-1];leg_index=len(legs)-1
                        for index,item in enumerate(legs):
                            if distance<=item[0]: leg=item;leg_index=index;break
                            previous=item[0]
                        _,inv,start_point=leg; pos=geod.Direct(start_point['lat'],start_point['lon'],inv['azi1'],distance-previous)
                        truth={'lat':pos['lat2'],'lon':pos['lon2']}; cog=inv['azi1']%360
                    sigma=self.config['gnss_sigma']; radial=rnd.gauss(0,sigma); az=rnd.random()*360
                    noisy=geod.Direct(truth['lat'],truth['lon'],az,abs(radial)); gnss_sk={'lat':noisy['lat2'],'lon':noisy['lon2']}
                    gnss=coords.convert(gnss_sk['lat'],gnss_sk['lon']) if self.config['gnss_datum']=='wgs84' else gnss_sk
                    utc=simulation_start+timedelta(seconds=simulation_elapsed);stamp=utc.strftime('%H%M%S.%f')[:9];date=utc.strftime('%d%m%y')
                    lat,ns=_coord(gnss['lat'],True); lon,ew=_coord(gnss['lon'],False)
                    self._emit('gnss',sentence(f'GNGGA,{stamp},{lat},{ns},{lon},{ew},1,10,0.9,5.0,M,0.0,M,,'))
                    self._emit('gnss',sentence(f'GNRMC,{stamp},A,{lat},{ns},{lon},{ew},{speed:.3f},{cog:.3f},{date},,,A'))
                    if self.config.get('rns_emulated', True) or self.config.get('rns2_emulated',False):
                        lp1,lp2=reference.calculate(truth['lat'],truth['lon']); q=self.config['rns_quantum']
                        e1=rnd.gauss(0,q) if q else 0.; e2=rnd.gauss(0,q) if q else 0.
                        lp1=lp1-self.config['bias1']+e1; lp2=lp2-self.config['bias2']+e2
                        self._emit_rns(reference,coords,truth,lp1,lp2,speed,cog)
                    with self.lock:
                        self.state['position']=truth|{'cog':cog};self.state['target_index']=min(len(self.state['route'])-1,target_offset+(leg_index+1 if legs else 0));self.state['progress']=distance/total if total else 0;self.state['elapsed']=simulation_elapsed;self.state['simulation_time']=utc.isoformat()
                        if self.route_version!=route_version: break
                    if total and distance>=total:
                        with self.lock:self.state['status']='finished'
                        finished=True; break
        except Exception as exc:
            with self.lock:self.state['status']='error';self.state['error']=str(exc)
