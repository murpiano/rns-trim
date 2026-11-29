"""Prepare offline Baltic relief from Natural Earth SR_50M.zip (public domain).
One-time asset preparation: python tools/prepare_geofactor_relief.py ZIP
Requires Pillow, numpy and the project's pyproj; normal HTML build needs none of these image libraries.
"""
from pathlib import Path
import sys,json,zipfile,math
import numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from calibration.coordinates import Coordinates
from calibration.geometry import DEFAULT_MODEL
ROOT=Path(__file__).resolve().parent.parent
coords=Coordinates(DEFAULT_MODEL)
west,south,east,north=7,52,33,67
width,height=1560,1800
merc=lambda lat:math.log(math.tan(math.pi/4+math.radians(lat)/2))
y0,y1=merc(south),merc(north)
z=zipfile.ZipFile(sys.argv[1]);source=Image.open(z.open('SR_50M.tif'));source.load()
# Output is in the same Mercator display coordinates as the SK-42 Leaflet view.
def source_pixel(x,y):
    lat=math.degrees(2*math.atan(math.exp(y1-y/height*(y1-y0)))-math.pi/2)
    p=coords.convert(lat,west+x/width*(east-west))
    return ((p['lon']+180)/360*source.width-.5,(90-p['lat'])/180*source.height-.5)
mesh=[]
for y in range(0,height,30):
    for x in range(0,width,30):
        right,bottom=min(x+30,width),min(y+30,height)
        corners=[source_pixel(a,b) for a,b in [(x,y),(x,bottom),(right,bottom),(right,y)]]
        mesh.append(((x,y,right,bottom),tuple(v for p in corners for v in p)))
relief=source.transform((width,height),Image.Transform.MESH,mesh,Image.Resampling.BILINEAR)
mask=Image.new('L',(width,height));draw=ImageDraw.Draw(mask)
coast=json.loads((ROOT/'geofactor/coast.js').read_text().removeprefix('window.GeoFactorCoast=').rstrip(';\n'))
def pixels(ring):return [((p[0]-west)/(east-west)*width,(y1-merc(p[1]))/(y1-y0)*height) for p in ring]
for feature in coast['features']:
    geom=feature['geometry'];polys=[geom['coordinates']] if geom['type']=='Polygon' else geom['coordinates']
    for poly in polys:
        draw.polygon(pixels(poly[0]),fill=255)
        for hole in poly[1:]:draw.polygon(pixels(hole),fill=0)
gray=np.array(relief,dtype=float)
# Neutral shaded relief modulates a warm land tint; sea stays transparent.
shade=np.clip(1+(gray-200)/110,.5,1.13)
rgba=np.zeros((height,width,4),dtype=np.uint8)
for i,base in enumerate((219,216,177)):rgba[:,:,i]=np.clip(base*shade,0,255).astype('uint8')
rgba[:,:,3]=np.array(mask)
out=ROOT/'geofactor/relief.png';Image.fromarray(rgba).save(out,optimize=True)
(ROOT/'geofactor/RELIEF-SOURCE.txt').write_text('Natural Earth SR_50M, version '+z.read('SR_50M.VERSION.txt').decode().strip()+'\nPublic domain. Grayscale shaded relief derived from SRTM Plus; overview scale 1:50 million.\nhttps://www.naturalearthdata.com/downloads/50m-raster-data/50m-shaded-relief/\nhttps://naturalearth.s3.amazonaws.com/50m_raster/SR_50M.zip\nBaltic crop reprojected to SK-42 Mercator display via EPSG:5044; warm land tint, transparent sea. No depth data.\n')
print('Prepared',out.name,out.stat().st_size,'bytes; bounds SK-42:',west,south,east,north)
