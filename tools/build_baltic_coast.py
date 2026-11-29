"""Extract Baltic land polygons from GSHHG 2.3.7 full resolution L1 shapefile.

Usage: python3 tools/build_baltic_coast.py GSHHS_f_L1.shp web/baltic-coast-full.geojson
"""
import json
from pathlib import Path
import struct
import sys

WEST,SOUTH,EAST,NORTH=7.0,52.0,33.0,67.0


def clip(points):
    for axis,edge,keep in [(0,WEST,1),(0,EAST,-1),(1,SOUTH,1),(1,NORTH,-1)]:
        if not points:break
        result=[]
        for a,b in zip(points,points[1:]+points[:1]):
            av=(a[axis]-edge)*keep>=0;bv=(b[axis]-edge)*keep>=0
            if av!=bv:
                t=(edge-a[axis])/(b[axis]-a[axis]);p=[a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])];p[axis]=edge;result.append(p)
            if bv:result.append(b)
        points=result
    if len(points)<3:return None
    result=[[round(x,5),round(y,5)] for x,y in points]
    if result[0]!=result[-1]:result.append(result[0])
    return result if len(result)>=4 else None


def extract(path):
    with Path(path).open('rb') as source:
        source.seek(100)
        while header:=source.read(8):
            _,words=struct.unpack('>II',header);body=source.read(words*2)
            if len(body)!=words*2:raise ValueError('Incomplete shapefile record')
            if struct.unpack_from('<I',body)[0]!=5:continue
            xmin,ymin,xmax,ymax=struct.unpack_from('<4d',body,4)
            if xmax<WEST or xmin>EAST or ymax<SOUTH or ymin>NORTH:continue
            count,npoints=struct.unpack_from('<II',body,36)
            indices=struct.unpack_from('<'+'I'*count,body,44)+(npoints,)
            start=44+count*4;polygons=[]
            for left,right in zip(indices,indices[1:]):
                points=[[x,y] for x,y in struct.iter_unpack('<dd',body[start+left*16:start+right*16])]
                ring=clip(points)
                if ring:polygons.append([ring])
            if polygons:yield {'type':'Feature','properties':{},'geometry':{'type':'MultiPolygon','coordinates':polygons}}


if __name__=='__main__':
    features=list(extract(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps({'type':'FeatureCollection','features':features},separators=(',',':')),encoding='utf-8')
    print(len(features),sum(len(p[0]) for f in features for p in f['geometry']['coordinates']))
