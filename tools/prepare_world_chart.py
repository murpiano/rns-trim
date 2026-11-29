"""Build matching offline WGS84/SK42 Mercator relief from public Natural Earth data.
Run once: .venv/bin/python tools/prepare_world_chart.py SR_50M.zip LAND.geojson
Normal application/build startup reads the prepared assets only.
"""
from pathlib import Path
import sys,json,zipfile,math
import numpy as np
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from calibration.coordinates import Coordinates
from calibration.geometry import DEFAULT_MODEL
ROOT=Path(__file__).resolve().parent.parent
coords=Coordinates(DEFAULT_MODEL);limit=85.0511287798066
merc=lambda lat:math.log(math.tan(math.pi/4+math.radians(max(-limit,min(limit,lat)))/2))
land=json.loads(Path(sys.argv[2]).read_text());land['source']='Natural Earth ne_50m_land; public domain; https://github.com/nvkelso/natural-earth-vector'
(ROOT/'web/world-land.geojson').write_text(json.dumps(land,separators=(',',':')))
world_sk=json.loads(json.dumps(land))
def convert(value):
 if value and isinstance(value[0],(int,float)):
  p=coords.convert(value[1],value[0],inverse=True);lon=p['lon'];lon+=360*round((value[0]-lon)/360)
  return [round(lon,7),round(p['lat'],7)]
 return [convert(v) for v in value]
for f in world_sk['features']:f['geometry']['coordinates']=convert(f['geometry']['coordinates'])
(ROOT/'geofactor/world-land-sk42.geojson').write_text(json.dumps(world_sk,separators=(',',':')))
z=zipfile.ZipFile(sys.argv[1]);source=Image.open(z.open('SR_50M.tif'));source.load()
def render(bounds,size,datum,geometry,out):
 west,south,east,north=bounds;width,height=size;y0,y1=merc(south),merc(north)
 def sample(x,y):
  lon=west+x/width*(east-west);lat=math.degrees(2*math.atan(math.exp(y1-y/height*(y1-y0)))-math.pi/2)
  if datum=='sk42':p=coords.convert(lat,lon);lon=p['lon'];lat=p['lat']
  return ((lon+180)/360*source.width-.5,(90-lat)/180*source.height-.5)
 mesh=[]
 for y in range(0,height,32):
  for x in range(0,width,32):
   right,bottom=min(width,x+32),min(height,y+32)
   corners=[sample(a,b) for a,b in [(x,y),(x,bottom),(right,bottom),(right,y)]]
   # Avoid sampling across the dateline after a tiny datum shift.
   if max(v[0] for v in corners)-min(v[0] for v in corners)>source.width/2:
    anchor=source.width*(west+x/width*(east-west)+180)/360
    corners=[(px+source.width*round((anchor-px)/source.width),py) for px,py in corners]
   mesh.append(((x,y,right,bottom),tuple(v for p in corners for v in p)))
 relief=source.transform(size,Image.Transform.MESH,mesh,Image.Resampling.BILINEAR)
 mask=Image.new('L',size);draw=ImageDraw.Draw(mask)
 def pixels(ring):return [((p[0]-west)/(east-west)*width,(y1-merc(p[1]))/(y1-y0)*height) for p in ring]
 for f in geometry['features']:
  g=f['geometry'];polys=[g['coordinates']] if g['type']=='Polygon' else g['coordinates']
  for polygon in polys:
   draw.polygon(pixels(polygon[0]),fill=255)
   for hole in polygon[1:]:draw.polygon(pixels(hole),fill=0)
 gray=np.asarray(relief,dtype=np.float32);shade=np.clip(1+(gray-200)/110,.5,1.13)
 rgba=np.zeros((height,width,4),dtype=np.uint8)
 for i,base in enumerate((219,216,177)):rgba[:,:,i]=np.clip(base*shade,0,255).astype('uint8')
 rgba[:,:,3]=np.asarray(mask);Image.fromarray(rgba).save(out,optimize=True)
 print(out.relative_to(ROOT),out.stat().st_size,flush=True)
render((-180,-limit,180,limit),(4096,4096),'wgs84',land,ROOT/'web/world-relief.png')
render((-180,-limit,180,limit),(4096,4096),'sk42',world_sk,ROOT/'geofactor/world-relief.png')
baltic=json.loads((ROOT/'web/baltic.geojson').read_text())
render((7,52,33,67),(1560,1800),'wgs84',baltic,ROOT/'web/baltic-relief.png')
(ROOT/'web/CHART-SOURCES.txt').write_text('Natural Earth ne_50m_land and SR_50M (SRTM Plus-derived shaded relief), public domain.\nhttps://github.com/nvkelso/natural-earth-vector\nhttps://www.naturalearthdata.com/downloads/50m-raster-data/50m-shaded-relief/\nWorld overview in WGS84 and SK42 display coordinates; inverse/forward EPSG:5044 used for datum boundaries. Baltic detail retained. No depth data.\n')
