"""Minimal calibration model: reference minus measured RNP, in microseconds."""
from dataclasses import dataclass, asdict
import math
import re
import statistics
from .geometry import Reference, number


def seconds(value):
    h, m, s = value.split(':')
    h, m, s = int(h), int(m), number(s)
    if not (0 <= h < 24 and 0 <= m < 60 and 0 <= s < 60):
        raise ValueError('Время должно быть ЧЧ:ММ:СС.')
    return h*3600+m*60+s


def coordinate(value):
    m = re.fullmatch(r"\s*(\d{1,3})°(\d+(?:[.,]\d+)?)['′]([NSEW])\s*", value)
    if not m:
        raise ValueError('Неверный формат координат.')
    degree, minute, hemisphere = int(m[1]), number(m[2]), m[3]
    limit = 90 if hemisphere in 'NS' else 180
    if minute >= 60 or degree > limit or degree == limit and minute > 0:
        raise ValueError('Координаты вне диапазона.')
    return (degree+minute/60)*(-1 if hemisphere in 'SW' else 1)


@dataclass
class Sample:
    time: str
    lat: float
    lon: float
    lp1: float
    lp2: float

    def __post_init__(self):
        seconds(self.time)
        for key in ('lat', 'lon', 'lp1', 'lp2'):
            setattr(self, key, number(getattr(self, key)))
        if not -90 <= self.lat <= 90 or not -180 <= self.lon <= 180:
            raise ValueError('Координаты вне диапазона.')


def nmea_fields(line):
    line = line.strip()
    if not line.startswith('$') or '*' not in line:
        raise ValueError('Отсутствует контрольная сумма NMEA.')
    body, checksum = line[1:].rsplit('*', 1)
    actual = 0
    for b in body.encode('ascii'):
        actual ^= b
    if len(checksum) != 2 or actual != int(checksum, 16):
        raise ValueError('Неверная контрольная сумма NMEA.')
    return body.split(',')


def nmea_coord(value, hemisphere):
    if hemisphere not in ('N', 'S', 'E', 'W'):
        raise ValueError('Не указано полушарие.')
    value = number(value)
    degree = int(value//100)
    return coordinate(f"{degree}°{value-degree*100:.10f}'{hemisphere}")


def nmea_fix(fields):
    kind = fields[0][-3:]
    if kind == 'GGA':
        if len(fields) < 10 or int(fields[6] or 0) == 0:
            return None
        utc, lat, lon = fields[1], nmea_coord(fields[2], fields[3]), nmea_coord(fields[4], fields[5])
    elif kind == 'RMC':
        if len(fields) < 10 or fields[2] != 'A' or len(fields) > 12 and fields[12] == 'N':
            return None
        utc, lat, lon = fields[1], nmea_coord(fields[3], fields[4]), nmea_coord(fields[5], fields[6])
    else:
        return None
    stamp = f'{utc[:2]}:{utc[2:4]}:{utc[4:]}'
    seconds(stamp)
    result = {'time': stamp, 'lat': lat, 'lon': lon}
    if kind == 'RMC':
        result.update(cog=number(fields[8])%360 if fields[8] else None, sog=number(fields[7]) if fields[7] else None, date=fields[9])
    return result


def parse_report(text):
    """Only paired GNSS/RNS observations; logged BRIZ LP values are not trusted."""
    samples, warnings, pending = [], [], None
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        f = [x.strip() for x in line.split(',')]
        try:
            if len(f) >= 6 and f[1].startswith('KVITOK'):
                pending = None
                seconds(f[0])
                pending = (f[0], number(f[4]), number(f[5]))
            elif len(f) >= 4 and f[1] == 'BRIZ' and pending:
                time, lp1, lp2 = pending
                samples.append(Sample(time, coordinate(f[2]), coordinate(f[3]), lp1, lp2))
                pending = None
        except (ValueError, IndexError):
            pending = None
            warnings.append(f'Строка {line_number}: неверная запись.')
    return samples, warnings


def metrics(values):
    if not values:
        return None
    return {'mean': statistics.mean(values), 'std': statistics.pstdev(values),
            'rms': math.sqrt(statistics.mean(v*v for v in values))}


def analyze(samples, model, start='', end=''):
    reference = Reference(model)
    lo, hi = seconds(start) if start else None, seconds(end) if end else None
    rows = []
    for sample in samples:
        t = seconds(sample.time)
        if lo is not None and hi is not None and lo > hi:
            within = t >= lo or t <= hi
        else:
            within = (lo is None or t >= lo) and (hi is None or t <= hi)
        if not within:
            continue
        ref1, ref2 = reference.calculate(sample.lat, sample.lon)
        rows.append(asdict(sample) | {'ref1': ref1, 'ref2': ref2,
                     'delta1': ref1-sample.lp1, 'delta2': ref2-sample.lp2})
    return {'count': len(rows), 'rows': rows, 'lp1': metrics([r['delta1'] for r in rows]),
            'lp2': metrics([r['delta2'] for r in rows])}


def route(points):
    """Each calibration point has one vote, regardless of sample count."""
    rows = []
    for p in points:
        if p['stage'] != 'calibration':
            continue
        result = p.get('stats') or analyze([Sample(**s) for s in p['samples']], p['model'])
        if result['count']:
            rows.append({'id': p['id'], 'name': p['name'], 'count': result['count'],
                         'delta1': result['lp1']['mean'], 'delta2': result['lp2']['mean']})
    if not rows:
        return {'mean1': None, 'mean2': None, 'points': [], 'models_differ': False}
    import json
    calibrated = [p for p in points if p['stage'] == 'calibration']
    models = {json.dumps(p['model'], sort_keys=True) for p in calibrated}
    mixed_demo = len({bool(p.get('demo')) for p in calibrated}) > 1
    warning = ('Не объединяйте демо-точки и реальные измерения. Уберите демо-точки из расчёта.' if mixed_demo else
               'Точки рассчитаны с разными параметрами. Нужны единые настройки пересчёта.' if len(models)>1 else '')
    if warning:
        for row in rows:
            row['residual1'] = row['residual2'] = None
        return {'mean1': None, 'mean2': None, 'points': rows, 'models_differ': len(models)>1, 'warning': warning}
    mean1, mean2 = [statistics.mean(r[f'delta{i}'] for r in rows) for i in (1, 2)]
    for r in rows:
        r['residual1'], r['residual2'] = r['delta1']-mean1, r['delta2']-mean2
    import json
    models = {json.dumps(p['model'], sort_keys=True) for p in points if p['stage'] == 'calibration'}
    return {'mean1': mean1, 'mean2': mean2, 'points': rows, 'models_differ': len(models)>1}


def nmea_rma(fields):
    """Standard RMA: TD A/B (microseconds), receiver position, SOG/COG.

    Layout: Simrad FX80 reference manual, RMA sentence, fields 6/7.
    Receiver coordinates select a local branch; they are not a GNSS reference.
    """
    if fields[0][-3:] != 'RMA':
        return None
    if len(fields) < 8:
        raise ValueError('Неполное сообщение RMA: нет полей ЛП1/ЛП2.')
    valid = fields[1] == 'A' and (len(fields) <= 12 or fields[12] != 'N')
    result = {'valid': valid, 'lp1': number(fields[6]), 'lp2': number(fields[7]), 'position': None}
    if valid and all(fields[i] for i in (2,3,4,5)):
        result['position'] = {'lat': nmea_coord(fields[2],fields[3]), 'lon': nmea_coord(fields[4],fields[5]), 'sog':number(fields[8]) if len(fields)>8 and fields[8] else None, 'cog':number(fields[9])%360 if len(fields)>9 and fields[9] else None}
    return result
