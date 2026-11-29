"""SK-42 is the calculation/display datum; WGS84 is a map rendering boundary.

The explicit offline seven-parameter operation never uses PROJ's ballpark
selection. EPSG:5044 has 3 m stated accuracy on Russian land; it is not a
survey-grade calibration for the Baltic Sea. A local operation may be supplied.
"""
from functools import lru_cache
import math
from pyproj import Transformer, network
from .geometry import number

network.set_network_enabled(False)
CRS = 'EPSG:4284'
PARAMETERS = ('x','y','z','rx','ry','rz','s')
EPSG_5044 = dict(zip(PARAMETERS, (23.57,-140.95,-79.8,0.,-.35,-.79,-.22)))


def validate_coordinates(model):
    if model.get('crs') != CRS or model.get('ellipsoid') != 'krasovsky':
        raise ValueError('Рабочая система — СК-42 (EPSG:4284), эллипсоид Красовского.')
    for role in ('gnss','rns','rns2'):
        if model.get(role+'_datum', model.get('rns_datum','unknown') if role=='rns2' else 'unknown') not in ('unknown','sk42','wgs84'):
            raise ValueError('Укажите систему координат каждого приёмника.')
    if model.get('datum_operation','epsg5044') not in ('epsg5044','custom'):
        raise ValueError('Выберите преобразование координат.')
    if model.get('datum_operation') == 'custom':
        if not str(model.get('datum_name','')).strip():raise ValueError('Укажите название локального преобразования.')
        for key in PARAMETERS:
            v=number(model.get('datum_parameters',{}).get(key,''))
            if abs(v) > (10000 if key in ('x','y','z') else 100):raise ValueError('Параметры преобразования вне допустимого диапазона.')
    return model


@lru_cache(maxsize=32)
def transformer(parameters):
    # Geographic 2D datum transformation: input ellipsoidal height assumed zero,
    # output height discarded, matching EPSG's geog2D operation domain.
    helmert=' '.join(f'+{k}={v}' for k,v in zip(PARAMETERS,parameters))
    return Transformer.from_pipeline(
        '+proj=pipeline +step +proj=unitconvert +xy_in=deg +xy_out=rad '
        '+step +proj=push +v_3 +step +proj=cart +ellps=krass '
        '+step +proj=helmert +convention=coordinate_frame '+helmert+
        ' +step +inv +proj=cart +ellps=WGS84 +step +proj=pop +v_3 '
        '+step +proj=unitconvert +xy_in=rad +xy_out=deg')


class Coordinates:
    def __init__(self, model):
        self.model=validate_coordinates(model)
        params=model.get('datum_parameters') if model.get('datum_operation')=='custom' else EPSG_5044
        self.parameters=tuple(number(params[k]) for k in PARAMETERS)
        self.transformer=transformer(self.parameters)
        self.operation=model.get('datum_name','Локальное преобразование') if model.get('datum_operation')=='custom' else 'EPSG:5044'
    def convert(self, lat, lon, inverse=False):
        lat,lon=number(lat),number(lon)
        if not -90<=lat<=90 or not -180<=lon<=180:raise ValueError('Координаты вне диапазона.')
        x,y=self.transformer.transform(lon,lat,direction='INVERSE' if inverse else 'FORWARD',errcheck=True)
        if not math.isfinite(x+y):raise ValueError('Не удалось преобразовать координаты.')
        return {'lat':y,'lon':x}
    def map_position(self, position):return self.convert(position['lat'],position['lon'])
    def receiver(self, fix, role, demo=False):
        if fix is None:return None
        datum='sk42' if demo else self.model.get(role+'_datum',self.model.get('rns_datum','unknown') if role=='rns2' else 'unknown')
        if datum=='unknown':raise ValueError(f'Выберите систему координат {"ГНСС" if role=="gnss" else "РНС"} в настройках. NMEA не определяет её автоматически.')
        position=self.convert(fix['lat'],fix['lon'],inverse=True) if datum=='wgs84' else {'lat':fix['lat'],'lon':fix['lon']}
        return fix|position|{'raw_lat':fix['lat'],'raw_lon':fix['lon'],'input_datum':datum,'crs':CRS,'datum_operation':self.operation if datum=='wgs84' else 'identity'}
    def provenance(self, fix):
        if not fix:return {}
        return {'gnss_raw_lat':fix['raw_lat'],'gnss_raw_lon':fix['raw_lon'],'gnss_input_datum':fix['input_datum']}
