"""Read-only dual serial capture, explicit demo, and bounded time pairing."""
import base64
from collections import deque
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import threading
import time
import uuid
import math
from .core import Sample, nmea_fields, nmea_fix, nmea_rma, nmea_coord, seconds
from .deadreckoning import advance
from .geometry import Reference, number
from .coordinates import Coordinates, CRS
from .workflow import vector, now


def sentence(body):
    checksum = 0
    for b in body.encode('ascii'):
        checksum ^= b
    return f'${body}*{checksum:02X}'


def reported_fix(fields):
    """Extract coordinates even when the receiver marks the fix invalid."""
    kind=fields[0][-3:]
    if kind not in ('GGA','RMC'):return None
    values=list(fields)
    try:
        if kind=='GGA':values[6]='1'
        else:
            values[2]='A'
            if len(values)>12:values[12]='A'
        if not values[1]:values[1]=datetime.now(timezone.utc).strftime('%H%M%S')
        return nmea_fix(values)
    except (ValueError,IndexError,TypeError):return None


def reported_rma(fields):
    """Extract the position supplied in an RMA message, regardless of validity."""
    try:
        if not all(fields[i] for i in (2,3,4,5)):return None
        return {'lat':nmea_coord(fields[2],fields[3]),'lon':nmea_coord(fields[4],fields[5])}
    except (ValueError,IndexError,TypeError):return None


class Capture:
    def __init__(self, directory: Path, on_fix=None):
        self.on_sample = None
        self.on_raw = None
        self.corrector = None
        self.autonomous = None
        self.raw_active = lambda: False
        self.motion = {}
        self.dr = None
        self.satellite_systems = {}
        self.directory = directory
        self.on_fix = on_fix
        self.session = ""
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.threads, self.ports = [], []
        self.events = deque(maxlen=30)
        self.positions = deque(maxlen=300)
        self.rns2_positions = deque(maxlen=300)
        self.rnp_positions = {role: deque(maxlen=300) for role in ('rns', 'rns2')}
        self.gnss_positions = deque(maxlen=300)
        self.state = {'running': False, 'demo': False, 'gnss': {}, 'rns': {}, 'rns2': {}, 'recording': False, 'count': 0}
        self.samples, self.latest = [], None
        self.config = {}

    def start(self, config):
        from .serial_transport import open_port
        with self.lock:
            if self.state['running']:
                raise ValueError('Приём уже запущен.')
            self.config = config
            self.session = uuid.uuid4().hex
            Reference(config['model'])
            Coordinates(config['model'])
            opened, roles = [], []
            try:
                if not config.get('demo') and (not config.get('emulator') or config.get('physical_gnss')):
                    source_roles = (('gnss',) if config.get('rns2_emulated') else ('gnss', 'rns2')) if config.get('physical_gnss') else ('gnss', 'rns', 'rns2')
                    names = [config.get(k, {}).get('port', '').strip() for k in source_roles]
                    active_names = [name.casefold() for name in names if name]
                    if not active_names:
                        raise ValueError('Выберите хотя бы один приёмник.')
                    if len(set(active_names)) != len(active_names):
                        raise ValueError('Для приёмников нужны разные порты.')
                    for role in source_roles:
                        c = config.get(role, {})
                        if not c.get('port', '').strip():
                            continue
                        roles.append(role)
                        opened.append(open_port(c['port'], baudrate=int(c['baud']), bytesize=int(c.get('bits', 8)),
                                                    parity=c.get('parity', 'N'), stopbits=float(c.get('stop', 1)), timeout=0.2))
                mapping = config.get('mapping', {})
                if mapping.get('sentence'):
                    for key in ('lp1', 'lp2'):
                        if not 1 <= int(mapping[key]) <= 50:
                            raise ValueError('Номера полей ЛП должны быть от 1 до 50.')
                tolerance = number(config.get('tolerance', 2))
                if not 0.1 <= tolerance <= 10:
                    raise ValueError('Допуск времени должен быть от 0,1 до 10 с.')
                self.directory.mkdir(parents=True, exist_ok=True)
                path = self.directory / f'{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:8]}.jsonl'
                # Live reception alone must not create a permanent log.
                self.motion = {}
                self.dr = None
            except Exception:
                for port in opened:
                    port.close()
                raise
            physical_roles=list(roles)
            if config.get('emulator'): roles=[role for role in ('gnss','rns','rns2') if config.get(role,{}).get('port')]
            self.path, self.ports = path, opened
            self.stop_event.clear(); [items.clear() for items in self.rnp_positions.values()]; self.events.clear(); self.positions.clear(); self.rns2_positions.clear(); self.gnss_positions.clear()
            self.latest, self.samples = None, []
            self.satellite_systems = {}
            self.state = {'running': True, 'demo': bool(config.get('demo')), 'emulator': bool(config.get('emulator')), 'gnss': {'count': 0},
                          'rns': {'count': 0}, 'rns2': {'count': 0}, 'gnss_emulated': bool(config.get('emulator') and not config.get('physical_gnss')), 'ports': {role: config.get(role, {}).get('port', '') for role in roles}, 'recording': False, 'count': 0, 'file': str(path), 'last_pair': None}
            targets = [(self._demo, ())] if config.get('demo') else [(self._read, (role, port, index)) for index, (role, port) in enumerate(zip(physical_roles, opened))]
            self.threads = [threading.Thread(target=fn, args=args, daemon=True) for fn, args in targets]
            for thread in self.threads:
                thread.start()

    def _read(self, role, port, index):
        from .serial_transport import open_port
        buffer = b''
        while not self.stop_event.is_set():
            try:
                chunk = port.read(max(1, min(port.in_waiting, 4096)))
                if not chunk:
                    continue
                self._log({'role': role, 'bytes_base64': base64.b64encode(chunk).decode()})
                buffer += chunk
                while b'\n' in buffer:
                    line, buffer = buffer.split(b'\n', 1)
                    self.consume(role, line.decode('ascii', errors='replace').strip())
                if len(buffer) > 65536:
                    raise ValueError('Нет окончания строки. Проверьте параметры порта.')
            except Exception as exc:
                with self.lock:
                    self.state[role]['error'] = f'Связь с {self.config[role]["port"]} потеряна: {exc}. Повтор подключения…'
                port.close();buffer=b''
                while not self.stop_event.wait(2):
                    config=self.config[role]
                    try:
                        candidate=open_port(config['port'],baudrate=int(config['baud']),bytesize=int(config.get('bits',8)),parity=config.get('parity','N'),stopbits=float(config.get('stop',1)),timeout=.2)
                    except Exception as retry_error:
                        with self.lock:self.state[role]['error']=f'{config["port"]}: {retry_error}. Повтор подключения…'
                        continue
                    if self.stop_event.is_set():candidate.close();break
                    with self.lock:
                        self.ports[index]=candidate
                        self.state[role]['error']=None
                    port=candidate;break
                else:break
        try:port.close()
        except OSError:pass
        if self.stop_event.is_set():
            with self.lock:
                self.state['running'] = False

    def _log(self, event):
        if not self.state.get('recording') and not self.raw_active():
            return
        event |= {'received_utc': datetime.now(timezone.utc).isoformat(), 'monotonic': time.monotonic()}
        with self.lock, self.path.open('a', encoding='utf-8') as f:
            if f.tell()==0:f.write(json.dumps({'type':'config','config':self.config},ensure_ascii=False)+'\n')
            f.write(json.dumps(event, ensure_ascii=False)+'\n')

    def _dr_tick(self):
        tolerance = number(self.config.get('tolerance', 2))
        reported = self.state['rns'].get('reported_fix')
        reported_fresh = reported is not None and time.monotonic()-self.state['rns'].get('reported_received', -1e20) <= tolerance
        if reported_fresh and reported.get('cog') is not None and reported.get('sog') is not None:
            cog, sog, source = reported['cog'], reported['sog'], 'rns_receiver'
        else:
            cog, sog, source = self.dr['frozen_cog'], self.dr['frozen_sog'], 'frozen_gnss'
        now = time.monotonic()
        lat, lon = advance(self.dr['lat'], self.dr['lon'], cog, sog, now-self.dr['updated'])
        self.dr |= {'lat': lat, 'lon': lon, 'updated': now, 'cog': cog, 'sog': sog, 'source': source}

    def consume(self, role, line):
        with self.lock:
            state = self.state[role]
            state['count'] = state.get('count', 0)+1
            state['received'] = time.monotonic()
            self.events.append({'role': role, 'line': line[:400]})
            try:
                if role == 'rns2':
                    self._consume_secondary(state, line)
                    return
                try:fields = nmea_fields(line)
                except (ValueError,UnicodeError):
                    if self.on_raw:self.on_raw(role,line,datetime.now(timezone.utc).isoformat(),False)
                    if role=='rns':state.pop('lp_received',None);state['sample_reported']=None;state['sample_valid']=None
                    raise
                if self.on_raw:self.on_raw(role,line,datetime.now(timezone.utc).isoformat(),True)
                if role == 'gnss':
                    previous_fix = self.latest
                    if fields[0][-3:] == 'GSV':
                        system = {'GP': 'GPS', 'GL': 'ГЛОНАСС', 'GA': 'Galileo', 'GB': 'BeiDou', 'BD': 'BeiDou', 'GQ': 'QZSS', 'QZ': 'QZSS', 'GI': 'NavIC'}.get(fields[0][:2])
                        if system and len(fields)>3:
                            try:
                                total, part, count = int(fields[1]), int(fields[2]), int(fields[3])
                                if 1 <= part <= total <= 20 and 0 <= count <= 999:
                                    self.satellite_systems[system] = {'count': count, 'received': time.monotonic()}
                            except ValueError:
                                pass
                        return
                    if fields[0][-3:] not in ('GGA', 'RMC'):
                        return
                    if fields[0][-3:]=='GGA':
                        state['satellites']=int(fields[7] or 0);state['satellites_received']=time.monotonic();state['quality']=int(fields[6] or 0)
                    raw_reported=reported_fix(fields)
                    state['sample_reported']=Coordinates(self.config['model']).receiver(raw_reported,'gnss',self.state.get('demo',False))
                    state['sample_received']=time.monotonic()
                    fix = nmea_fix(fields)
                    state['sample_valid']=fix is not None
                    fix = Coordinates(self.config['model']).receiver(fix,'gnss',self.state.get('demo',False))
                    self.latest = None if fix is None else fix | {'received': time.monotonic()}
                    if fix is not None:
                        self.dr = None
                        if 'cog' in fix:self.motion = {k:fix[k] for k in ('cog','sog','date')} | {'received':time.monotonic()}
                        if self.motion and time.monotonic()-self.motion['received']<=number(self.config.get('tolerance',2)):
                            fix = fix | {k:v for k,v in self.motion.items() if k!='received'}
                        ref1, ref2 = Reference(self.config['model']).calculate(fix['lat'], fix['lon'])
                        fix = fix | {'ref1': ref1, 'ref2': ref2}
                        self.latest = fix | {'received':time.monotonic()}
                        self.gnss_positions.append({'sample': fix, 'sequence': state['count']})
                        if self.on_fix:
                            self.on_fix(fix, self.session, self.state['demo'])
                    if fix is None:
                        self.state['last_pair']=None
                        if (self.state.get('measurement') or {}).get('gnss_lat') is not None:self.state['measurement']=None
                        if previous_fix is not None and self.dr is None:
                            now=time.monotonic()
                            self.dr={'lat':previous_fix['lat'],'lon':previous_fix['lon'],'since':now,'updated':now,
                                      'cog':previous_fix.get('cog'),'sog':previous_fix.get('sog'),'source':'frozen_gnss',
                                      'frozen_cog':previous_fix.get('cog'),'frozen_sog':previous_fix.get('sog')}
                    state['fix'] = fix
                    state['fix_received'] = time.monotonic()
                    state['error'] = None if fix else 'ГНСС: координаты недостоверны'+(f" (спутников: {state['satellites']})" if 'satellites' in state else '')+'.'
                    if fix and not self.state.get('ports',{}).get('rns') and not self.state.get('demo'):
                        self.emit_gnss(fix)
                    elif fix and self.state.get('gnss_emulated') and self.state.get('ports',{}).get('rns'):
                        rns=self.state['rns'];fresh=time.monotonic()-rns.get('lp_received',-1e20)<=number(self.config.get('tolerance',2))
                        if (not fresh or rns.get('sample_valid') is False) and self.on_sample:
                            self.on_sample(self.recording_fallback(fix))
                    return
                if fields[0][-3:] in ('GGA', 'RMC'):
                    raw_reported=reported_fix(fields)
                    state['sample_reported']=Coordinates(self.config['model']).receiver(raw_reported,'rns',self.state.get('demo',False))
                    state['sample_received']=time.monotonic()
                    state['position_valid']=nmea_fix(fields) is not None
                    state['fix'] = Coordinates(self.config['model']).receiver(nmea_fix(fields),'rns',self.state.get('demo',False))
                    state['fix_received'] = time.monotonic()
                    state['reported_fix']=state['fix'];state['reported_received']=time.monotonic()
                    return
                mapping = self.config.get('mapping', {})
                rma=nmea_rma(fields)
                if rma is not None:
                    state['reported_fix']=None;state['datum_warning']=None
                    try:state['reported_fix']=Coordinates(self.config['model']).receiver(rma['position'],'rns',self.state.get('demo',False))
                    except ValueError as exc:state['datum_warning']=str(exc)
                    state['reported_received']=time.monotonic()
                    if not mapping.get('sentence'):
                        mapping={'sentence':fields[0],'lp1':6,'lp2':7,'time':0}
                        self.config['mapping']=mapping;state['format']='RMA · ЛП1: 6, ЛП2: 7'
                if self.dr is not None:
                    self._dr_tick()
                if fields[0] != mapping.get('sentence'):
                    state['error'] = 'Задайте предложение и номера полей ЛП.' if not mapping.get('sentence') else None
                    return
                lp1, lp2 = number(fields[int(mapping['lp1'])]), number(fields[int(mapping['lp2'])])
                state['lp1'], state['lp2'] = lp1, lp2
                state['lp_received'] = time.monotonic()
                if rma is None or rma['valid']:self.rnp_positions['rns'].append({'lp1': lp1, 'lp2': lp2, 'time': datetime.now(timezone.utc).isoformat(), 'sequence': state['count']})
                state['sample_valid']=rma['valid'] if rma is not None else None
                state['sample_reported']=state.get('reported_fix')
                state['sample_received']=time.monotonic()
                state['position_valid']=rma['valid'] if rma is not None else state.get('position_valid',True)
                if rma is not None and not rma['valid'] and all(fields[i] for i in (2,3,4,5)):
                    try:
                        raw={'lat':nmea_coord(fields[2],fields[3]),'lon':nmea_coord(fields[4],fields[5])}
                        state['sample_reported']=Coordinates(self.config['model']).receiver(raw,'rns',self.state.get('demo',False))
                    except (ValueError,IndexError):state['sample_reported']=None
                if rma is not None and not rma['valid']:raise ValueError('РНС RMA: приёмник пометил решение недостоверным. ЛП показаны как исходные данные.')
                fix = self.latest
                tolerance = number(self.config.get('tolerance', 2))
                if fix is None or time.monotonic()-fix['received'] > tolerance:
                    if self.autonomous or state.get('reported_fix'):
                        self.emit_autonomous(lp1,lp2,fields,state)
                        return
                    raise ValueError('Нет свежих достоверных координат ГНСС.')
                if mapping.get('time') not in (None, '', 0, '0'):
                    utc = fields[int(mapping['time'])]
                    rns_time = seconds(f'{utc[:2]}:{utc[2:4]}:{utc[4:]}')
                    dt = abs(rns_time-seconds(fix['time']))
                    if min(dt, 86400-dt)>tolerance:
                        raise ValueError('Время ГНСС и РНС не совпадает в пределах допуска.')
                sample = Sample(fix['time'], fix['lat'], fix['lon'], lp1, lp2)
                ref1, ref2 = Reference(self.config['model']).calculate(sample.lat, sample.lon)
                self.state['last_pair'] = {'sample': sample.__dict__, 'ref1': ref1, 'ref2': ref2,
                                           'delta1': ref1-lp1, 'delta2': ref2-lp2, 'received': time.monotonic(), 'sequence': state['count']}
                pair = self.state['last_pair']
                try:
                    pair['position'] = Reference(self.config['model']).solve(lp1, lp2, sample.lat, sample.lon)
                    pair['position_error'] = None
                except ValueError as exc:
                    pair['position'], pair['position_error'] = None, str(exc)
                self.emit_pair(pair, fix)
                self.positions.append({k: v for k, v in pair.items() if k != 'received'})
                if self.state['recording']:
                    if len(self.samples)>=200000:
                        raise ValueError('Достигнут предел записи точки: 200 000 измерений. Завершите точку.')
                    self.samples.append(sample)
                    self.state['count'] = len(self.samples)
                    self.sum1 += ref1-lp1; self.sum2 += ref2-lp2
                    self.state['average1'] = self.sum1/len(self.samples)
                    self.state['average2'] = self.sum2/len(self.samples)
                state['error'] = None
            except (ValueError, IndexError, UnicodeError) as exc:
                state['error'] = str(exc)
                if role == 'gnss':
                    self.latest = None
                    state['fix'] = None
                self.state['last_pair'] = None
                if role=='rns' or (self.state.get('measurement') or {}).get('gnss_lat') is not None:self.state['measurement'] = None
                if role=='rns':state.pop('position',None)

    def _consume_secondary(self, state, line):
        """Receive the second instrument independently, retaining its actual data."""
        try:
            try:
                fields = nmea_fields(line)
            except (ValueError, UnicodeError):
                if self.on_raw:self.on_raw('rns2', line, datetime.now(timezone.utc).isoformat(), False)
                state.pop('lp_received', None)
                raise
            if self.on_raw:self.on_raw('rns2', line, datetime.now(timezone.utc).isoformat(), True)
            model = self.config['model']
            if fields[0][-3:] in ('GGA', 'RMC'):
                state['sample_reported'] = Coordinates(model).receiver(reported_fix(fields), 'rns2', self.state.get('demo', False))
                state['sample_received']=time.monotonic()
                state['position_valid']=nmea_fix(fields) is not None
                state['reported_fix'] = Coordinates(model).receiver(nmea_fix(fields), 'rns2', self.state.get('demo', False))
                state['reported_received'] = time.monotonic()
                return
            rma = nmea_rma(fields)
            mapping = self.config.get('mapping', {})
            if rma is not None:
                state['reported_fix'] = Coordinates(model).receiver(rma['position'], 'rns2', self.state.get('demo', False))
                state['reported_received'] = time.monotonic()
                state['sample_reported']=Coordinates(model).receiver(reported_rma(fields),'rns2',self.state.get('demo',False))
                state['sample_received']=time.monotonic()
                state['position_valid']=rma['valid']
                lp1, lp2 = rma['lp1'], rma['lp2']
                valid = rma['valid']
            elif fields[0] == mapping.get('sentence'):
                lp1, lp2 = number(fields[int(mapping['lp1'])]), number(fields[int(mapping['lp2'])])
                valid = True
            else:
                return
            state.update(lp1=lp1, lp2=lp2, lp_received=time.monotonic(), sample_valid=valid, error=None if valid else 'РНС 2: приёмник пометил решение недостоверным.')
            if valid:self.rnp_positions['rns2'].append({'lp1': lp1, 'lp2': lp2, 'time': datetime.now(timezone.utc).isoformat(), 'sequence': state['count']})
            state.pop('position', None)
            state.pop('delta1', None); state.pop('delta2', None)
            fix = self.latest
            if valid and fix and time.monotonic()-fix['received'] <= number(self.config.get('tolerance', 2)):
                ref1,ref2=Reference(model).calculate(fix['lat'],fix['lon'])
                state['delta1'],state['delta2']=ref1-lp1,ref2-lp2
                try:state['position']=Reference(model).solve(lp1,lp2,fix['lat'],fix['lon'])
                except ValueError:pass
                if state.get('position') is not None:
                    self.rns2_positions.append({'sample':dict(fix),'position':state['position'],'sequence':state['count']})
        except (ValueError,IndexError,UnicodeError) as exc:
            state['error']=str(exc)

    def _attach_secondary(self, row):
        rns=self.state.get('rns2',{});t=time.monotonic();tolerance=number(self.config.get('tolerance',2))
        if not self.config.get('rns2',{}).get('port'):return row
        lp_fresh=t-rns.get('lp_received',-1e20)<=tolerance
        position_fresh=t-rns.get('sample_received',-1e20)<=tolerance
        if lp_fresh:row.update(rns2_lp1=rns.get('lp1'),rns2_lp2=rns.get('lp2'))
        p=rns.get('sample_reported') if position_fresh else None
        if p:row.update(rns2_lat=p['lat'],rns2_lon=p['lon'],rns2_raw_lat=p.get('raw_lat'),rns2_raw_lon=p.get('raw_lon'),rns2_input_datum=p.get('input_datum'))
        invalid=(lp_fresh and rns.get('sample_valid') is False) or (position_fresh and rns.get('position_valid') is False)
        row['rns2_quality']='invalid' if invalid else 'valid' if lp_fresh or p else 'missing'
        return row

    def base_row(self, source_time):
        received=datetime.now(timezone.utc)
        try:
            date=self.motion.get('date') if time.monotonic()-self.motion.get('received',-1e20)<=number(self.config.get('tolerance',2)) else None
            day=datetime.strptime(date,'%d%m%y').date() if date else received.date()
            stamp=datetime.fromisoformat(day.isoformat()+'T'+source_time).replace(tzinfo=timezone.utc)
            if not date:stamp=min((stamp+timedelta(days=d) for d in (-1,0,1)),key=lambda v:abs((v-received).total_seconds()))
            utc=stamp.isoformat()
        except (ValueError,TypeError):utc=received.isoformat()
        return {'utc':utc, 'source_time':source_time, 'demo':bool(self.state.get('demo')), 'crs':CRS,'datum_operation':Coordinates(self.config['model']).operation}


    def emit_gnss(self, fix):
        row=self.base_row(fix['time'])|{'gnss_lat':fix['lat'],'gnss_lon':fix['lon'],'ref1':fix['ref1'],'ref2':fix['ref2'],'cog':fix.get('cog'),'sog':fix.get('sog')}
        row|=Coordinates(self.config['model']).provenance(fix)
        self.state['measurement']=row
        if self.on_sample:self.on_sample(self._attach_secondary(row))

    def recording_fallback(self, simulated_fix=None):
        """Sample available receiver data without presenting it as a valid live fix."""
        with self.lock:
            stamp=datetime.now(timezone.utc);t=time.monotonic();tolerance=number(self.config.get('tolerance',2))
            fix=simulated_fix or self.latest
            if not simulated_fix and (not fix or t-fix.get('received',-1e20)>tolerance):fix=None
            if simulated_fix:
                row=self.base_row(fix['time'])
            else:
                row={'utc':stamp.isoformat(),'source_time':stamp.strftime('%H:%M:%S.%f'),'time_source':'Время записи'}
            gnss=self.state.get('gnss',{});gnss_fresh=t-gnss.get('sample_received',-1e20)<=tolerance
            if not fix and gnss_fresh and gnss.get('sample_valid') is False:fix=gnss.get('sample_reported')
            row['gnss_quality']='invalid' if gnss_fresh and gnss.get('sample_valid') is False else 'valid' if fix else 'missing'
            if fix:
                row|={'gnss_lat':fix['lat'],'gnss_lon':fix['lon'],'gnss_source_time':fix.get('time'),'cog':fix.get('cog'),'sog':fix.get('sog')}
                row|=Coordinates(self.config['model']).provenance(fix)
            rns=self.state.get('rns',{});configured=bool(self.state.get('ports',{}).get('rns'))
            fresh=configured and t-rns.get('lp_received',-1e20)<=tolerance
            position_fresh=configured and t-rns.get('sample_received',-1e20)<=tolerance
            if fresh:row|={'lp1':rns.get('lp1'),'lp2':rns.get('lp2')}
            reported=rns.get('sample_reported') if position_fresh else None
            if reported:row|={'receiver_lat':reported['lat'],'receiver_lon':reported['lon'],'receiver_raw_lat':reported.get('raw_lat'),'receiver_raw_lon':reported.get('raw_lon'),'rns_input_datum':reported.get('input_datum')}
            if configured:
                invalid=(fresh and rns.get('sample_valid') is False) or (position_fresh and rns.get('position_valid') is False)
                row['rns_quality']='invalid' if invalid else 'valid' if reported or (fresh and rns.get('sample_valid') is True) else 'unknown' if fresh else 'missing'
            return self._attach_secondary(row)

    def emit_pair(self, pair, fix):
        s=pair['sample'];p=pair.get('position')
        row=self.base_row(s['time'])|{'gnss_lat':s['lat'],'gnss_lon':s['lon'],'lp1':s['lp1'],'lp2':s['lp2'],'ref1':pair['ref1'],'ref2':pair['ref2'],'delta1':pair['delta1'],'delta2':pair['delta2'],'cog':fix.get('cog'),'sog':fix.get('sog')}
        row|=Coordinates(self.config['model']).provenance(fix)
        rns=self.state['rns'];reported=rns.get('reported_fix') if time.monotonic()-rns.get('reported_received',-1e20)<=number(self.config.get('tolerance',2)) else None
        row['gnss_quality']='valid'
        if rns.get('sample_valid') is True:row['rns_quality']='valid'
        if reported:row|={'receiver_raw_lat':reported['raw_lat'],'receiver_raw_lon':reported['raw_lon'],'rns_input_datum':reported['input_datum'],'receiver_lat':reported['lat'],'receiver_lon':reported['lon'],'receiver_cog':reported.get('cog'),'receiver_sog':reported.get('sog')}
        row|={'position_seed':'ГНСС','time_source':'ГНСС'}
        if p:
            row|={'rns_lat':p['lat'],'rns_lon':p['lon']}|vector(s['lat'],s['lon'],p['lat'],p['lon'])
            pair['position']|={k:row[k] for k in ('north','east','distance')}
        if self.dr is not None:
            row|={'dr_lat':self.dr['lat'],'dr_lon':self.dr['lon'],'dr_age':time.monotonic()-self.dr['since']}
        row=self._attach_secondary(row)
        if self.corrector:row|=self.corrector(row)
        pair['measurement']=row;self.state['measurement']=row
        if self.on_sample:self.on_sample(row)

    def emit_autonomous(self, lp1, lp2, fields, state):
        reported=state.get('reported_fix') if time.monotonic()-state.get('reported_received',-1e20)<=number(self.config.get('tolerance',2)) else None
        if reported:
            p=Reference(self.config['model']).solve(lp1,lp2,reported['lat'],reported['lon'])
            source='Координаты приёмника РНС'
            separation=vector(reported['lat'],reported['lon'],p['lat'],p['lon'])['distance']
            state['model_warning']=f'Расчёт по текущей модели отличается от координат приёмника на {separation:.0f} м. Проверьте параметры станций и задержки.' if separation>100 else None
        else:
            # The two crossings of the lines of position are told apart by the place
            # already known: the dead-reckoning estimate, else the previous solution.
            last=self.state['rns'].get('position')
            near=((self.dr['lat'],self.dr['lon']) if self.dr is not None else
                  (last['lat'],last['lon']) if last else None)
            p=self.autonomous(lp1,lp2,near)
            source='Счислимое место' if self.dr is not None else 'Прошлое место' if near else 'Район работы'
            state['model_warning']=None
        mapping=self.config.get('mapping',{});index=int(mapping.get('time',0) or 0)
        utc=fields[index] if index else datetime.now(timezone.utc).strftime('%H%M%S.%f')
        stamp=f'{utc[:2]}:{utc[2:4]}:{utc[4:]}';seconds(stamp)
        row=self.base_row(stamp)|{'lp1':lp1,'lp2':lp2,'rns_lat':p['lat'],'rns_lon':p['lon'],'position_seed':source,'time_source':'Сообщение РНС' if index else 'Приём РНС'}
        if reported:row|={'receiver_raw_lat':reported['raw_lat'],'receiver_raw_lon':reported['raw_lon'],'rns_input_datum':reported['input_datum'],'receiver_lat':reported['lat'],'receiver_lon':reported['lon'],'receiver_cog':reported.get('cog'),'receiver_sog':reported.get('sog'),'cog':reported.get('cog'),'sog':reported.get('sog')}
        if self.dr is not None:
            row|={'dr_lat':self.dr['lat'],'dr_lon':self.dr['lon'],'dr_age':time.monotonic()-self.dr['since']}
        if self.corrector:row|=self.corrector(row)
        self.state['measurement']=row;self.state['last_pair']=None
        self.positions.append({'sample':{'lat':p['lat'],'lon':p['lon'],'time':stamp},'position':p,'sequence':state['count'],'measurement':row})
        self.state['rns']['position_received']=time.monotonic()
        self.state['rns']['position']=p;state['error']=None
        if self.on_sample:self.on_sample(row)

    def begin(self, name, stage):
        with self.lock:
            if not self.state['running'] or self.stop_event.is_set():
                raise ValueError('Сначала подключите оба источника.')
            if self.state['recording']:
                raise ValueError('Точка уже записывается.')
            if not self.state.get('demo') and set(self.state.get('ports', {})) != {'gnss', 'rns'}:
                raise ValueError('Для записи поправок нужны оба приёмника. ГНСС отдельно работает на карте и в панели измерений.')
            if not str(name).strip():
                raise ValueError('Укажите название точки.')
            self.record = {'name': str(name).strip(), 'stage': stage}
            self.samples = []; self.sum1 = self.sum2 = 0; self.positions.clear(); self.rns2_positions.clear(); self.gnss_positions.clear()
            self.state['count'] = 0; self.state['recording'] = True
            self.state['average1'] = self.state['average2'] = None
            self._log({'type': 'point_start', **self.record})

    def finish(self):
        with self.lock:
            if not self.state['recording']:
                raise ValueError('Нет активной точки.')
            if not self.samples:
                raise ValueError('Нет совместных измерений. Проверьте ГНСС и формат ЛП.')
            self.state['recording'] = False
            self._log({'type': 'point_end', 'count': len(self.samples)})
            return self.record, list(self.samples), self.config['model']

    def stop(self):
        self.stop_event.set()
        for thread in self.threads:
            thread.join(timeout=2)
        for port in self.ports:
            if port.is_open:
                port.close()
        with self.lock:
            self.state['running'] = False

    def snapshot(self):
        with self.lock:
            snapshot = json.loads(json.dumps(self.state))
            satellites_received = snapshot['gnss'].pop('satellites_received', None)
            if satellites_received is None or time.monotonic()-satellites_received > 15:
                snapshot['gnss'].pop('satellites', None)
            snapshot['gnss']['satellite_systems'] = {name: item['count'] for name, item in self.satellite_systems.items() if time.monotonic()-item['received'] <= 15} if snapshot.get('running') else {}
            for role in ('gnss', 'rns', 'rns2'):
                received = snapshot[role].pop('received', None)
                snapshot[role]['age'] = None if received is None else time.monotonic()-received
            pair = snapshot.get('last_pair')
            if pair:
                pair['age'] = time.monotonic()-pair.pop('received')
                if pair['age']>number(self.config.get('tolerance', 2)):
                    snapshot['last_pair'] = None
            for role in ('rns','rns2'):
                lp_received = snapshot[role].pop('lp_received', None)
                snapshot[role]['lp_age'] = None if lp_received is None else time.monotonic()-lp_received
            snapshot['tolerance'] = number(self.config.get('tolerance', 2))
            snapshot['positions'] = json.loads(json.dumps(list(self.positions)))
            snapshot['rnp_positions'] = {role: list(items) for role, items in self.rnp_positions.items()}
            snapshot['rns2_positions'] = json.loads(json.dumps(list(self.rns2_positions)))
            snapshot['gnss_positions'] = json.loads(json.dumps(list(self.gnss_positions)))
            for role in ('gnss', 'rns', 'rns2'):
                fix_received = snapshot[role].pop('fix_received', None)
                snapshot[role]['fix_age'] = None if fix_received is None else time.monotonic()-fix_received
                if fix_received is not None and time.monotonic()-fix_received>number(self.config.get('tolerance', 2)):
                    snapshot[role]['fix'] = None
            measured=snapshot.get('measurement')
            fresh_rns=snapshot['rns']['lp_age'] is not None and snapshot['rns']['lp_age']<=number(self.config.get('tolerance',2))
            fresh_gnss=snapshot['gnss'].get('fix') is not None
            measurement_fresh=bool(measured) and (fresh_rns if measured.get('lp1') is not None else fresh_gnss) and (fresh_gnss if measured.get('gnss_lat') is not None else True)
            if not self.state['running'] or not measurement_fresh:snapshot['measurement']=None
            if not fresh_rns:snapshot['rns'].pop('position',None)
            if snapshot['rns2']['lp_age'] is None or snapshot['rns2']['lp_age']>number(self.config.get('tolerance',2)):snapshot['rns2'].pop('position',None)
            if time.monotonic()-snapshot['rns'].get('reported_received',-1e20)>number(self.config.get('tolerance',2)):snapshot['rns']['reported_fix']=None
            if time.monotonic()-snapshot['rns2'].get('reported_received',-1e20)>number(self.config.get('tolerance',2)):snapshot['rns2']['reported_fix']=None
            snapshot['mapping']=self.config.get('mapping',{})
            if self.dr is not None and self.state['running']:
                snapshot['dead_reckoning']={'lat':self.dr['lat'],'lon':self.dr['lon'],'age':time.monotonic()-self.dr['since'],'source':self.dr['source'],'cog':self.dr['cog'],'sog':self.dr['sog']}
            else:
                snapshot['dead_reckoning']=None
            model=self.config.get('model')
            snapshot['events'] = list(self.events)
        # Coordinate conversion of the display history must not hold the lock
        # that receives and records incoming serial data.
        if model:
            coords=Coordinates(model)
            if snapshot['dead_reckoning'] is not None:
                snapshot['dead_reckoning']['map_position']=coords.map_position(snapshot['dead_reckoning'])
            def mapped(p):
                if p:p['map_position']=coords.map_position(p)
            mapped(snapshot['gnss'].get('fix'))
            mapped(snapshot['rns'].get('reported_fix'))
            mapped(snapshot['rns2'].get('reported_fix'))
            m=snapshot.get('measurement')
            if m and m.get('rns_lat') is not None:
                m['map_position']=coords.convert(m.get('corrected_lat',m['rns_lat']),m.get('corrected_lon',m['rns_lon']))
                r=snapshot['rns'].get('reported_fix')
                if r:m['receiver_separation']=vector(r['lat'],r['lon'],m['rns_lat'],m['rns_lon'])['distance']
            for item in snapshot['gnss_positions']:mapped(item['sample'])
            snapshot['crs']=CRS
        return snapshot

    def _demo(self):
        self.config['mapping'] = {'sentence': 'PRNS', 'time': 1, 'lp1': 2, 'lp2': 3}
        reference = Reference(self.config['model'])
        i = 0
        while not self.stop_event.is_set():
            utc = datetime.now(timezone.utc).strftime('%H%M%S')
            minute = 1.740+math.sin(i/20)*0.003
            lat, lon = 59+minute/60, 26+3.269/60
            ref1, ref2 = reference.calculate(lat, lon)
            d1, d2 = 0.4+math.sin(i/8)*0.04, -0.7+math.cos(i/9)*0.03
            if i > 0 and i % 37 == 0:
                d1 += 1.4; d2 -= 1.1
            lines = [('gnss', sentence(f'GPGGA,{utc},59{minute:07.4f},N,02603.2690,E,1,10,0.9,5.0,M,0.0,M,,')),
                     ('rns', sentence(f'PRNS,{utc},{ref1-d1:.6f},{ref2-d2:.6f}'))]
            for role, line in lines:
                self._log({'role': role, 'demo': True, 'line': line})
                self.consume(role, line)
            i += 1
            self.stop_event.wait(0.5)
