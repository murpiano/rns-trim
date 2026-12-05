"""Correction previews and a coast mask. Predictions never approve themselves."""
from collections import defaultdict
from functools import lru_cache
import json
import copy
import math
from pathlib import Path
from .geometry import SK42_GEODESIC


def estimate(grid,cells,key):
    sources=tuple((cell['cell'],*grid.centre(cell['cell']),cell['approved'].get('lp1'),cell['approved'].get('lp2'))
                  for cell in cells if cell.get('approved'))
    return copy.deepcopy(_estimate(tuple(grid.centre(key)),sources))


@lru_cache(maxsize=2048)
def _estimate(centre,known):
    neighbours=sorted((SK42_GEODESIC.Inverse(*centre,lat,lon)['s12'],key,lp1,lp2) for key,lat,lon,lp1,lp2 in known)
    result,provenance={},{}
    for index,field in enumerate(('lp1','lp2'),2):
        sources=[(p[0],p[1],p[index]) for p in neighbours if p[index] is not None][:8]
        if sources:
            exact=next((v for v in sources if v[0]<.001),None)
            if exact:prediction=exact[2]
            else:
                weights=[1/max(distance,1)**2 for distance,_,_ in sources]
                prediction=sum(w*item[2] for w,item in zip(weights,sources))/sum(weights)
            result[field]=prediction
            provenance[field]={'method':'idw','text':'Оценка по ближайшим достоверным клеткам, веса 1/расстояние². Не подтверждена измерениями в этом квадрате.',
                               'sources':[{'cell':name,'distance_km':round(distance/1000,3),'value':value} for distance,name,value in sources]}
        else:
            result[field]=None
            provenance[field]={'method':'missing','text':'Нет достоверных исходных значений этой ЛП для оценки.','sources':[]}
    return result,provenance


class SeaMask:
    """Keep sea and coast rectangles; fill inland holes (lakes) as land.

    Latitude bands and one-degree buckets avoid scanning the full coast for every cell.
    Geometry is WGS84, as is the application's full world coast.
    """
    def __init__(self, geometry):
        self.rows=defaultdict(list);self.tiles=defaultdict(list)
        polygons=[]
        for feature in geometry['features']:
            shape=feature['geometry']
            polygons.extend(shape['coordinates'] if shape['type']=='MultiPolygon' else [shape['coordinates']] if shape['type']=='Polygon' else [])
        for index,polygon in enumerate(polygons):
            ring=polygon[0]
            for a,b in zip(ring,ring[1:]+ring[:1]):
                x,y=a[:2];u,v=b[:2]
                if abs(x-u)>180:continue
                segment=(index,x,y,u,v)
                for row in range(math.floor(min(y,v)*2),math.floor(max(y,v)*2)+1):self.rows[row].append(segment)
                for i in range(math.floor(min(x,u)),math.floor(max(x,u))+1):
                    for j in range(math.floor(min(y,v)),math.floor(max(y,v))+1):self.tiles[i,j].append(segment)

    def land(self,x,y,ignore=None):
        parity={}
        for index,a,b,c,d in self.rows[math.floor(y*2)]:
            if index!=ignore and (b>y)!=(d>y) and x<(c-a)*(y-b)/(d-b)+a:
                parity[index]=not parity.get(index,False)
        return any(parity.values())

    @lru_cache(maxsize=16384)
    def has_water(self,west,south,east,north):
        if not self.land((west+east)/2,(south+north)/2):return True
        segments=set()
        for i in range(math.floor(west),math.floor(east)+1):
            for j in range(math.floor(south),math.floor(north)+1):segments.update(self.tiles[i,j])
        for index,x,y,u,v in segments:
            lo,hi=0.,1.
            for a,d,start,end in ((x,u-x,west+1e-9,east-1e-9),(y,v-y,south+1e-9,north-1e-9)):
                if abs(d)<1e-15:
                    if not start<a<end:hi=-1;break
                else:
                    p,q=sorted(((start-a)/d,(end-a)/d));lo=max(lo,p);hi=min(hi,q)
            if lo<hi:
                t=(lo+hi)/2
                # Islands inside filled inland lakes are not a sea coast.
                if not self.land(x+(u-x)*t,y+(v-y)*t,ignore=index):return True
        return False


@lru_cache(maxsize=2)
def sea_mask(path):
    return SeaMask(json.loads(Path(path).read_text(encoding='utf-8')))
