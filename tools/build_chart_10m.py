"""Convert Natural Earth ne_10m_land.shp to a compact offline GeoJSON land layer.

Usage: python3 tools/build_chart_10m.py ne_10m_land.shp web/world-land-10m.geojson
"""
import json
from pathlib import Path
import struct
import sys


def polygons(path):
    with Path(path).open('rb') as source:
        source.seek(100)
        while header := source.read(8):
            if len(header) != 8:
                raise ValueError('Incomplete shapefile record header')
            _, words = struct.unpack('>II', header)
            body = source.read(words * 2)
            if len(body) != words * 2:
                raise ValueError('Incomplete shapefile record')
            shape = struct.unpack_from('<I', body)[0]
            if shape == 0:
                continue
            if shape != 5:
                raise ValueError(f'Expected Polygon shape, got {shape}')
            parts_count, points_count = struct.unpack_from('<II', body, 36)
            indices = struct.unpack_from('<' + 'I' * parts_count, body, 44) + (points_count,)
            start = 44 + parts_count * 4
            polygons = []
            for left, right in zip(indices, indices[1:]):
                ring = [[round(x, 5), round(y, 5)] for x, y in struct.iter_unpack('<dd', body[start + left * 16:start + right * 16])]
                if len(ring) >= 4:
                    clockwise = sum((b[0] - a[0]) * (b[1] + a[1]) for a, b in zip(ring, ring[1:])) > 0
                    if clockwise or not polygons:
                        polygons.append([ring])
                    else:
                        polygons[-1].append(ring)
            yield {'type': 'Feature', 'properties': {}, 'geometry': {'type': 'MultiPolygon', 'coordinates': polygons}}


if __name__ == '__main__':
    data = {'type': 'FeatureCollection', 'features': list(polygons(sys.argv[1]))}
    Path(sys.argv[2]).write_text(json.dumps(data, separators=(',', ':')), encoding='utf-8')
    print(len(data['features']), sum(len(f['geometry']['coordinates']) for f in data['features']))
