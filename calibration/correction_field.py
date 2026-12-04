"""Spatial corrections from explicitly accepted, lane-normalized observations.

Receiver and sample acceptance belongs to the supplied survey manifest. This
module does not infer a receiver, fold lanes, reject residuals or change weights
by track. Receivers share one vote at a common observation time; observation
times share equal votes within a cell, separately for each line of position.
"""
from collections import defaultdict
from datetime import datetime, timezone
import math
import statistics


def build_field(samples, cell_key, station_change=(-2.6, 0.0)):
    if len(station_change) != 2 or not all(math.isfinite(v) for v in station_change):
        raise ValueError('Укажите два изменения задержек станций.')
    moments = defaultdict(lambda: defaultdict(set))
    input_count = 0
    for sample in samples:
        lp, device = sample['lp'], sample['device']
        if lp not in (1, 2) or device not in (1, 2):
            raise ValueError('Неизвестный прибор или линия положения.')
        lat, lon, delta = (float(sample[k]) for k in ('lat', 'lon', 'delta'))
        if not all(math.isfinite(v) for v in (lat, lon, delta)) or not -90 <= lat <= 90 or not -180 <= lon <= 180:
            raise ValueError('Некорректное принятое измерение.')
        stamp = datetime.fromisoformat(sample['utc'])
        if stamp.tzinfo is None:
            raise ValueError('Для принятого измерения нужно время с часовым поясом.')
        # Some exports repeat a clock stamp while the GNSS fix changes. Pair
        # only matching fixes; never interpolate or match a nearby clock time.
        key = (sample['segment'], stamp.astimezone(timezone.utc).isoformat(), round(lat, 6), round(lon, 6), lp)
        moments[key][device].add((lat, lon, delta))
        input_count += 1
    values = defaultdict(list)
    detail = defaultdict(lambda: {'moments': 0, 'paired': 0, 'device1_only': 0, 'device2_only': 0, 'segments': defaultdict(int)})
    unique_count = 0
    for (segment, utc, fix_lat, fix_lon, lp), receivers in moments.items():
        entries = [v for group in receivers.values() for v in group]
        unique_count += len(entries)
        lat = statistics.median(v[0] for v in entries)
        lon = statistics.median(v[1] for v in entries)
        key = cell_key(lat, lon)
        receiver_values = [statistics.fmean(v[2] for v in group) for group in receivers.values()]
        values[key, lp].append(statistics.fmean(receiver_values))
        item = detail[key, lp]
        item['moments'] += 1
        item['paired' if len(receivers) == 2 else ('device1_only' if 1 in receivers else 'device2_only')] += 1
        item['segments'][str(segment)] += 1
    cells, provenance = [], {}
    for key in sorted({k[0] for k in values}):
        cell = {'cell': key}
        provenance[key] = {}
        for lp in (1, 2):
            observations = values.get((key, lp), [])
            cell['lp' + str(lp)] = statistics.fmean(observations) - station_change[lp - 1] if observations else None
            cell['count' + str(lp)] = len(observations)
            item = detail.get((key, lp))
            provenance[key]['lp' + str(lp)] = dict(item) | {'sigma': statistics.pstdev(observations)} if item else None
        cell['count'] = cell['count1'] + cell['count2']
        cells.append(cell)
    return {'cells': cells, 'provenance': provenance, 'input_values': input_count,
            'unique_values': unique_count, 'duplicate_values': input_count - unique_count,
            'moments': len(moments), 'paired_moments': sum(v['paired'] for v in detail.values())}
