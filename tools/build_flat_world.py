"""Render the existing offline land data for fast overview zooms.

Usage: python3 tools/build_flat_world.py
"""
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SIZE = 4096
LAND = (169, 173, 80, 255)
COAST = (119, 123, 55, 255)


def pixel(point):
    lon, lat = point
    lat = max(-85.05112878, min(85.05112878, lat))
    mercator = math.asinh(math.tan(math.radians(lat)))
    return ((lon + 180) / 360 * SIZE, (1 - mercator / math.pi) / 2 * SIZE)


def main():
    data = json.loads((ROOT / 'web/world-land.geojson').read_text())
    image = Image.new('RGBA', (SIZE, SIZE))
    draw = ImageDraw.Draw(image)
    for feature in data['features']:
        geometry = feature['geometry']
        polygons = geometry['coordinates'] if geometry['type'] == 'MultiPolygon' else [geometry['coordinates']]
        for rings in polygons:
            for index, ring in enumerate(rings):
                points = [pixel(point) for point in ring]
                if len(points) < 3:
                    continue
                draw.polygon(points, fill=LAND if index == 0 else (0, 0, 0, 0))
                draw.line(points, fill=COAST, width=1, joint='curve')
    image.save(ROOT / 'web/world-land-flat.png', optimize=True)


if __name__ == '__main__':
    main()
