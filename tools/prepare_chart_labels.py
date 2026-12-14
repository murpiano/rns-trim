"""Build compact offline RU/EN labels from Natural Earth GeoJSON exports.

Usage: python tools/prepare_chart_labels.py /path/to/natural-earth-geojson
Sources: https://github.com/nvkelso/natural-earth-vector/tree/master/geojson
Natural Earth data is public domain. No runtime network requests are needed.
"""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
SOURCES = {
    'ne_10m_populated_places': 'city',
    'ne_10m_geography_regions_points': 'land',
    'ne_10m_geography_regions_polys': 'land',
    'ne_10m_geography_marine_polys': 'sea',
}


def anchor(geometry):
    if geometry['type'] == 'Point':
        return geometry['coordinates'][:2]
    polygons = geometry['coordinates']
    if geometry['type'] == 'Polygon':
        polygons = [polygons]
    # Interior point on a horizontal cross-section of the largest polygon.
    ring = max(polygons, key=lambda p: abs(sum(a[0]*b[1]-b[0]*a[1]
               for a, b in zip(p[0], p[0][1:]))))[0]
    y = (min(p[1] for p in ring) + max(p[1] for p in ring)) / 2 + 1e-8
    xs = sorted(a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1])
                for a, b in zip(ring, ring[1:]) if (a[1] > y) != (b[1] > y))
    intervals = list(zip(xs[::2], xs[1::2]))
    if not intervals:
        return ring[0][:2]
    left, right = max(intervals, key=lambda pair: pair[1]-pair[0])
    return [(left+right)/2, y]


def main():
    directory = Path(sys.argv[1])
    labels, provenance = [], []
    for name, kind in SOURCES.items():
        raw = (directory / (name+'.geojson')).read_bytes()
        provenance.append(name+'.geojson sha256 '+hashlib.sha256(raw).hexdigest())
        for f in json.loads(raw)['features']:
            p = {k.lower(): v for k, v in f['properties'].items()}
            en = p.get('name_en') or p.get('name')
            if not en:
                continue
            ru = p.get('name_ru') or en
            lon, lat = anchor(f['geometry'])
            rank = float(p.get('min_zoom') or p.get('min_label') or 6)
            # Keep the world overview uncluttered; introduce detail sooner.
            zoom = max(6, min(10, rank-1))
            labels.append([round(lat, 5), round(lon, 5), ru, en, zoom, kind, rank])
    labels.sort(key=lambda row: (row[4], row[6], row[5], row[3]))
    (ROOT/'web/chart-labels.js').write_text(
        '/* Natural Earth, public domain. Build: tools/prepare_chart_labels.py. */\n'
        'window.ChartLabels='+json.dumps(labels, ensure_ascii=False, separators=(',', ':'))+';\n')
    (ROOT/'web/CHART-LABELS-SOURCES.txt').write_text(
        'Natural Earth, public domain. Offline world labels; coordinates WGS84.\n'
        'https://www.naturalearthdata.com/about/terms-of-use/\n'
        'https://github.com/nvkelso/natural-earth-vector/tree/master/geojson\n'
        + '\n'.join(provenance)+'\n')
    print(f'{len(labels)} world labels')


if __name__ == '__main__':
    main()
